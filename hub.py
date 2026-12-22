"""MnemeDock. Personal loopback workspace, Python 3.11+."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import contextmanager, closing


def pack(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


@contextmanager
def ledger():
    home = Path(os.getenv('DOCK_HOME', '~/.mneme-dock')).expanduser()
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(home/'orders.sqlite')) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS jobs(
        id TEXT PRIMARY KEY, payload TEXT, state TEXT, receipt TEXT)""")
        yield db


def recall(q):
    q = q.strip()
    if not 1 <= len(q) <= 160:
        raise ValueError
    result = dict(hits=[], errors=[])
    sources = {
        'RECALL_DB': """SELECT source,conv_id,step_index,content FROM messages
          WHERE instr(lower(content),lower(?)) ORDER BY id DESC LIMIT 12""",
        'MNEME_DB': """SELECT 'file',path,chunk_index,text_content FROM chunks
          JOIN files USING(file_id) WHERE instr(lower(text_content),lower(?)) LIMIT 12"""
    }
    for name, sql in sources.items():
        if not os.getenv(name):
            result['errors'].append(name+' disabled')
            continue
        try:
            uri = Path(os.environ[name]).expanduser().resolve().as_uri()+'?mode=ro'
            with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
                db.execute('PRAGMA query_only=ON')
                db.execute('PRAGMA trusted_schema=OFF')
                for src, ref, idx, body in db.execute(sql, (q,)):
                    start = max(0, body.lower().find(q.lower())-90)
                    result['hits'].append(dict(origin=name, source=src,
                        ref=Path(ref.replace(chr(92),'/')).name, step=idx,
                        excerpt=body[start:start+360]))
        except (sqlite3.Error, OSError, TypeError, AttributeError):
            result['errors'].append(name+' unavailable or incompatible')
    return result


def validate(repo):
    if not re.fullmatch(r'[\w-]+/[\w-][\w.-]*',repo,re.ASCII):
        raise ValueError


def prepare(repo, sha, goal):
    validate(repo)
    if not re.fullmatch('[0-9a-f]{40}',sha) or not 0 < len(goal.strip()) <= 4000:
        raise ValueError
    payload = pack(dict(repo=repo, base=sha, goal=goal.strip(),
                        worker='opencode', mode='local patch only', revision=1))
    key = hashlib.sha256(payload.encode()).hexdigest()
    with ledger() as db:
        db.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,'DRAFT',NULL)",(key,payload))
        return dict(db.execute('SELECT * FROM jobs WHERE id=?',(key,)).fetchone())


def reserve(key):
    with ledger() as db:
        return db.execute("""UPDATE jobs SET state='UNKNOWN_EXTERNAL_STATE'
            WHERE id=? AND state='DRAFT'""",(key,)).rowcount == 1


def run(*args):
    return subprocess.check_output(args, text=True, timeout=45, stderr=subprocess.PIPE).strip()


def launch(key):
    with ledger() as db:
        row = db.execute('SELECT payload FROM jobs WHERE id=?',(key,)).fetchone()
    if not row:
        raise ValueError('Unknown job')
    job = json.loads(row[0])
    url = run('git','remote','get-url','origin').removesuffix('.git')
    if url not in ['https://github.com/'+job['repo'],'git@github.com:'+job['repo']]:
        raise ValueError('Wrong origin')
    if run('git','rev-parse','HEAD') != job['base'] or run('git','status','--porcelain'):
        raise ValueError('Wrong SHA or dirty tree')
    branch = run('git','branch','--show-current')
    if not branch.startswith('dock/'):
        raise ValueError('Use an isolated dock/ branch')
    print(ascii(job), ascii(branch), flush=True)
    if input('Confirm isolated sandbox, budget and permissions. Type job ID: ') != key:
        return
    if not reserve(key):
        raise ValueError('Already attempted. Inspect Orca before doing anything else.')
    reply = json.loads(run('orca','agent','launch','--agent','opencode',
                           '--prompt','Local patch only. No push, merge or deploy. '+row[0],'--json'))
    if not isinstance(reply,dict) or not reply.get('outcome',{}).get('kind'):
        raise ValueError('Unrecognized receipt. Inspect Orca.')
    with ledger() as db:
        db.execute("UPDATE jobs SET state='LAUNCH_REPORTED', receipt=? WHERE id=?",
                   (pack({'kind':reply['outcome']['kind'],'operationId':reply.get('operationId')}),key))


def review(repo, number):
    validate(repo)
    if type(number) is not int or number < 1:
        raise ValueError
    root = 'repos/'+repo
    def get(path):
        return json.loads(run('gh','api','--hostname','github.com',root+path))
    endpoint = '/pulls/'+str(number)
    pr = get(endpoint)
    sha = pr['head']['sha']
    files = get(endpoint+'/files?per_page=100')
    try:
        ci = get('/commits/'+sha+'/check-runs?per_page=100')
        checks = [(x['name'],x['conclusion'],x['html_url']) for x in ci['check_runs']]
    except (subprocess.SubprocessError, KeyError):
        checks = []
    new = get(endpoint)
    if any(pr[k]['sha'] != new[k]['sha'] for k in ('base','head')):
        return dict(status='STALE')
    return dict(status='EVIDENCE_ONLY',base=pr['base']['sha'],head=sha,
                checks=checks or 'UNKNOWN',total=pr['changed_files'],
                files=[dict(path=x['filename'],patch=x.get('patch','')[:3000] or 'UNAVAILABLE')
                       for x in files],limit='100 files/checks, 3000 chars per patch. No verdict.')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def chat(messages):
    model = os.getenv('MAGPIE_MODEL')
    if not model:
        return dict(status='DISABLED')
    if not isinstance(messages,list) or not 1 <= len(messages) <= 21:
        raise ValueError
    for i,m in enumerate(messages):
        if m['role'] != ('assistant' if i%2 else 'user') or not isinstance(m['content'],str):
            raise ValueError
    clean = [dict(role=m['role'],content=m['content']) for m in messages]
    headers = {'Content-Type':'application/json'}
    if os.getenv('MAGPIE_KEY'):
        headers['Authorization']='Bearer '+os.environ['MAGPIE_KEY']
    request = urllib.request.Request('http://127.0.0.1:3425/v1/chat/completions',
        pack(dict(model=model,messages=clean,stream=False)).encode(), headers)
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect)
    with client.open(request,timeout=100) as response:
        data = json.load(response)
    return dict(answer=data['choices'][0]['message']['content'],model=data.get('model'),
                usage=data.get('usage'))


class UI(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self,data,kind='application/json'):
        self.send_response(200)
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.send_header('Content-Type',kind+'; charset=utf-8')
        self.end_headers()
        self.wfile.write(data.encode())

    def do_GET(self):
        if self.path != '/':
            return self.send_error(404)
        self.send(Path(__file__).with_name('index.html').read_text(encoding='utf8'),'text/html')

    def do_POST(self):
        if (self.path != '/api' or self.headers.get('Host') != '127.0.0.1:8435'
            or self.headers.get('Origin') != 'http://127.0.0.1:8435'
            or not secrets.compare_digest(self.headers.get('Authorization','').encode(),self.server.key)):
            return self.send_error(403)
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<=131072:
                raise ValueError
            obj=json.loads(self.rfile.read(size))
            op=obj['op']
            if op=='jobs':
                with ledger() as db:
                    result=[dict(r) for r in db.execute('SELECT * FROM jobs ORDER BY rowid DESC LIMIT 30')]
            elif op=='review' and os.getenv('DOCK_REPO')==obj.get('repo') and obj.get('repo'):
                result=review(obj['repo'],obj['number'])
            elif op=='memory':
                result=recall(obj['q'])
            elif op=='draft':
                result=prepare(obj['repo'],obj['sha'],obj['goal'])
            elif op=='chat':
                result=chat(obj['messages'])
            else:
                raise ValueError
        except Exception:
            result={'status':'ERROR','detail':'請核對輸入、主機設定及上游連線。'}
        self.send(pack(result))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--launch',metavar='DRAFT_ID')
    args=parser.parse_args()
    if args.launch:
        launch(args.launch)
    else:
        server=ThreadingHTTPServer(('127.0.0.1',8435),UI)
        key=secrets.token_urlsafe(24)
        server.key=key.encode()
        print('http://127.0.0.1:8435/  Login:',key,flush=True)
        server.serve_forever()

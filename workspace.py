"""Local retrieval, project notes and supervised agent context."""
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request
from capabilities import NoRedirect
import http.client
import json
import math
import os
import re

ROOT=Path(__file__).resolve().parent
SKILLS=ROOT/'.opencode'/'skills'


def choices():
    default=os.getenv('MAGPIE_MODEL','')
    return list(dict.fromkeys(s.strip() for s in [default,*os.getenv('DOCK_MODELS','').split(',')] if s.strip()))[:40]


def chat_catalog():
    """Only an explicit host-side lookup. Never infer availability from a failed request."""
    unavailable = dict(status='UNAVAILABLE', available=[], missing=[])
    base = os.getenv('DOCK_API_BASE', 'http://127.0.0.1:3425/v1')
    match = re.fullmatch(r'http://127[.]0[.]0[.]1:([1-9][0-9]{0,4})/v1/?', base)
    if not match or int(match[1]) > 65535:
        return unavailable
    # A direct HTTPConnection neither follows redirects nor uses environment proxies.
    # Do not send the Hub login, gateway credentials or any chat content.
    conn = http.client.HTTPConnection('127.0.0.1', int(match[1]), timeout=3)
    try:
        conn.request('GET', '/v1/models')
        with conn.getresponse() as response:
            if response.status != 200:
                return unavailable
            body = response.read(2_000_001)
            if len(body) > 2_000_000 or response.length:
                return unavailable
        data = json.loads(body)
        if not isinstance(data, dict) or data.get('has_more') or data.get('next'):
            return unavailable
        rows = data.get('data')
        if not isinstance(rows, list) or not all(
                isinstance(row, dict) and isinstance(row.get('id'), str) and row['id'].strip()
                for row in rows):
            return unavailable
        ids = {row['id'] for row in rows}
        allowed = choices()
        return dict(status='OK', available=[m for m in allowed if m in ids],
                    missing=[m for m in allowed if m not in ids])
    except (OSError, ValueError, RecursionError, http.client.HTTPException):
        return unavailable
    finally:
        conn.close()


def local_post(url,body):
    request=Request(url,json.dumps(body).encode(),{'Content-Type':'application/json'})
    with build_opener(ProxyHandler({}),NoRedirect).open(request,timeout=15) as response:
        return json.loads(response.read(4_000_000))


def embed(texts):
    data=local_post('http://127.0.0.1:11434/api/embed',dict(model='nomic-embed-text',input=texts))
    vectors=data['embeddings']
    if len(vectors)!=len(texts) or any(len(x)!=768 or not all(map(math.isfinite,x)) for x in vectors):
        raise ValueError('Expected 768-dimensional vectors')
    return vectors


def semantic(query,db):
    collection=os.getenv('DOCK_COLLECTION','')
    local=os.getenv('DOCK_LOCAL_VECTORS')=='1'
    hits,errors=[],[]
    archive=bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='archive' AND type='table'").fetchone())
    if not (local or collection or archive):
        return hits,errors
    try:
        vector=embed([query])[0]
    except Exception:
        return [],['Ollama nomic-embed-text 未就緒，僅列文字結果']
    if collection:
        try:
            if not re.fullmatch(r'[a-zA-Z0-9_-]{1,100}',collection):
                raise ValueError
            body=dict(query=vector,using='text_vec',limit=6,with_payload=True,with_vector=False)
            data=local_post('http://127.0.0.1:6333/collections/'+collection+'/points/query',body)
            for pt in data['result']['points']:
                p=pt['payload']
                if p.get('text'):
                    hits.append(dict(origin='qdrant',source='Mnemosyne · 向量',ref=str(p.get('file_id',pt['id'])),
                        step=p.get('chunk_index',0),excerpt=p['text'][:500],score=pt['score']))
        except Exception:
            errors.append('Qdrant 集合或 text_vec 未就緒')
    if archive:
        try:
            hits.extend(archived(db,vector))
        except Exception:
            errors.append('歷史索引無法讀取，請檢查來源或重建')
    elif local:
        try:
            # Match cached private vectors to the current source bytes, never store the text twice.
            from hashlib import sha256
            from sqlite3 import connect
            from contextlib import closing
            uri=Path(os.environ['RECALL_DB']).expanduser().resolve().as_uri()+'?mode=ro'
            with closing(connect(uri,uri=True,timeout=1)) as src:
                src.execute('PRAGMA trusted_schema=OFF')
                rows=src.execute("SELECT id,substr(content,1,800) FROM messages WHERE length(content)>5 ORDER BY id DESC LIMIT 64").fetchall()
            db.execute("CREATE TABLE IF NOT EXISTS recall_vectors(digest TEXT PRIMARY KEY, vec TEXT)")
            docs={sha256(t.encode()).hexdigest():(i,t) for i,t in rows}
            vecs={}
            for k in docs:
                row=db.execute("SELECT vec FROM recall_vectors WHERE digest=?",(k,)).fetchone()
                if row:
                    vecs[k]=json.loads(row[0])
            missing=[k for k in docs if k not in vecs]
            for n in range(0,len(missing),8):
                batch=missing[n:n+8]
                values=embed([docs[k][1] for k in batch])
                vecs.update(zip(batch,values))
            if missing:
                db.executemany('INSERT OR IGNORE INTO recall_vectors VALUES(?,?)',[(k,json.dumps(vecs[k])) for k in missing])
                db.execute('DELETE FROM recall_vectors WHERE rowid NOT IN (SELECT rowid FROM recall_vectors ORDER BY rowid DESC LIMIT 512)')
            def similarity(v):
                return sum(x*y for x,y in zip(v,vector))/(math.hypot(*v)*math.hypot(*vector) or 1)
            for score,k in sorted(((similarity(v),k) for k,v in vecs.items()),reverse=True)[:5]:
                i,t=docs[k]
                hits.append(dict(origin='recall-vec',source='SymHost · 本機向量',ref='messages',step=i,excerpt=t[:500],score=score))
        except Exception:
            errors.append('SymHost 向量來源未就緒')
    return hits,errors


def plan(db,obj):
    topic=obj['topic'].strip()
    if not 1<=len(topic)<=80:
        raise ValueError
    db.execute('CREATE TABLE IF NOT EXISTS projects(topic TEXT PRIMARY KEY,version INTEGER,body TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS revisions(topic TEXT,version INTEGER,body TEXT,PRIMARY KEY(topic,version))')
    if 'restore' in obj:
        row=db.execute('SELECT version,body FROM revisions WHERE topic=? AND version=?',(topic,obj['restore'])).fetchone()
        return dict(version=row[0],body=row[1]) if row else dict(status='MISSING')
    if 'body' in obj:
        if not isinstance(obj['body'],str) or len(obj['body'])>30000:
            raise ValueError
        db.execute('INSERT OR IGNORE INTO projects VALUES(?,0,?)',(topic,''))
        db.execute('INSERT OR IGNORE INTO revisions SELECT * FROM projects WHERE topic=? AND version>0',(topic,))
        if db.execute('UPDATE projects SET body=?,version=version+1 WHERE topic=? AND version=?',
                      (obj['body'],topic,obj['version'])).rowcount!=1:
            return dict(status='CONFLICT')
    row=db.execute('SELECT version,body FROM projects WHERE topic=?',(topic,)).fetchone()
    return dict(version=row[0],body=row[1]) if row else dict(version=0,body='')


def skill_context(goal):
    names=['dock-delivery']
    for pattern,name in [('審|审|review|audit|PR','dock-review'),('影片|视频|拍攝|video|剪輯','dock-video'),
                         ('搜|查證|研究|research|search','dock-research'),('介面|前端|UI|design','dock-design')]:
        if re.search(pattern,goal,re.I):
            names.append(name)
    return '\n'.join((SKILLS/n/'SKILL.md').read_text(encoding='utf8').split('---',2)[-1] for n in names)


def documents():
    """Re-read live text. Only embeddings and content digests go in the archive."""
    from hashlib import sha256
    from sqlite3 import connect
    from contextlib import closing
    sources = {
        'RECALL_DB': 'SELECT conv_id,step_index,content FROM messages',
        'MNEME_DB': 'SELECT path,chunk_index,text_content FROM chunks JOIN files USING(file_id)'
    }
    for name,sql in sources.items():
        if not os.getenv(name):
            continue
        uri=Path(os.environ[name]).expanduser().resolve().as_uri()+'?mode=ro'
        with closing(connect(uri,uri=True,timeout=1)) as src:
            src.execute('PRAGMA trusted_schema=OFF')
            for ref,step,text in src.execute(sql):
                if not isinstance(text,str):
                    continue
                for offset in range(0,len(text),800):
                    chunk=text[offset:offset+800]
                    yield sha256(chunk.encode()).hexdigest(),chunk,name,Path(str(ref).replace(chr(92),'/')).name,step,offset


def index_memory(db):
    # Keep slow embedding work out of the main database's writer transaction.
    db.execute('CREATE TEMP TABLE live_docs(digest TEXT PRIMARY KEY, vec BLOB) WITHOUT ROWID')
    try:
        return _stage_index(db)
    finally:
        db.execute('DROP TABLE temp.live_docs')


def _stage_index(db):
    from struct import pack
    exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='archive'").fetchone()
    pending={}
    count=0

    def flush():
        if not pending:
            return
        vectors=embed(list(pending.values()))
        db.executemany('UPDATE live_docs SET vec=? WHERE digest=?',
                       [(pack('<768f',*v),key) for key,v in zip(pending,vectors,strict=True)])
        pending.clear()

    for key,chunk,*_ in documents():
        if not db.execute('INSERT OR IGNORE INTO live_docs(digest) VALUES(?)',(key,)).rowcount:
            continue
        count+=1
        if not exists or not db.execute('SELECT 1 FROM archive WHERE digest=?',(key,)).fetchone():
            pending[key]=chunk
        if len(pending)==8:
            flush()
    flush()
    db.execute('SAVEPOINT publish_index')
    try:
        db.execute('CREATE TABLE IF NOT EXISTS archive(digest TEXT PRIMARY KEY,vec BLOB)')
        db.execute('INSERT OR IGNORE INTO archive SELECT digest,vec FROM live_docs WHERE vec IS NOT NULL')
        if count:
            db.execute('DELETE FROM archive WHERE digest NOT IN (SELECT digest FROM live_docs)')
            if db.execute('SELECT count(*) FROM archive').fetchone()[0]!=count:
                raise ValueError('Index changed during build')
    except BaseException:
        db.execute('ROLLBACK TO publish_index')
        raise
    finally:
        db.execute('RELEASE publish_index')
    return count


def archived(db,vector):
    from struct import unpack
    import heapq
    best=[]
    norm=math.hypot(*vector)
    for i,(key,text,name,ref,step,offset) in enumerate(documents()):
        row=db.execute('SELECT vec FROM archive WHERE digest=?',(key,)).fetchone()
        if not row:
            continue
        v=unpack('<768f',row[0])
        score=sum(x*y for x,y in zip(v,vector))/(norm*math.hypot(*v) or 1)
        hit=dict(origin='archive',source=name+' · 索引',ref=ref,step=step,offset=offset,excerpt=text,score=score)
        heapq.heappush(best,(score,i,hit))
        if len(best)>6:
            heapq.heappop(best)
    return [x[2] for x in sorted(best,reverse=True)]

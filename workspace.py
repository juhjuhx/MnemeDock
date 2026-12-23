"""Local retrieval, project notes and supervised agent context."""
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request
from capabilities import NoRedirect
import json
import math
import os
import re

ROOT=Path(__file__).resolve().parent
SKILLS=ROOT/'.opencode'/'skills'


def choices():
    default=os.getenv('MAGPIE_MODEL','')
    return list(dict.fromkeys(s.strip() for s in [default,*os.getenv('DOCK_MODELS','').split(',')] if s.strip()))[:40]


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
    if not (local or collection):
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
    if local:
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
    if 'body' in obj:
        if not isinstance(obj['body'],str) or len(obj['body'])>30000:
            raise ValueError
        db.execute('INSERT OR IGNORE INTO projects VALUES(?,0,?)',(topic,''))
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

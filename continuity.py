"""同庫增量索引。舊 topic 保留原值，舊工單不推測歸屬。"""
import json
import re

from inbox import ROOT, reserved

SCHEMA = 'id TEXT PRIMARY KEY,name TEXT NOT NULL,storage TEXT UNIQUE NOT NULL'


def migrate(db):
    db.execute(f'CREATE TABLE IF NOT EXISTS conversations({SCHEMA})')
    db.execute('''CREATE TABLE IF NOT EXISTS job_links(
        job TEXT PRIMARY KEY,conversation TEXT NOT NULL,operation TEXT UNIQUE NOT NULL)''')
    db.execute('CREATE INDEX IF NOT EXISTS conversation_jobs ON job_links(conversation)')
    db.execute('CREATE TABLE IF NOT EXISTS identity(slot INTEGER PRIMARY KEY,host TEXT)')
    if not db.execute('SELECT 1 FROM identity').fetchone():
        db.execute('INSERT OR IGNORE INTO identity VALUES(1,lower(hex(randomblob(16))))')
    db.execute('CREATE TABLE IF NOT EXISTS retries(original TEXT PRIMARY KEY,replacement TEXT UNIQUE)')
    db.commit()


def directory(db):
    for table in ('turns','projects'):
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
            db.execute(f"""INSERT OR IGNORE INTO conversations
                SELECT lower(hex(randomblob(16))),topic,topic FROM {table}
                WHERE topic NOT IN (SELECT storage FROM conversations)
                  AND (? OR instr(topic, ?) <> 1)
                GROUP BY topic""",(table=='turns',ROOT))
    return [dict(r) for r in db.execute("""SELECT c.id,c.name FROM conversations c
        WHERE instr(c.storage, ?) <> 1
           OR EXISTS (SELECT 1 FROM turns WHERE topic=c.storage)
        ORDER BY (SELECT max(rowid) FROM turns WHERE topic=c.storage) DESC,c.rowid DESC""",(ROOT,))]


def validate(value):
    if not isinstance(value,str) or not re.fullmatch('[a-f0-9]{32}',value):
        raise ValueError


def create(db,name,cid):
    validate(cid)
    if not 0<len(name.strip())<=80:
        raise ValueError
    directory(db)
    db.execute('INSERT OR IGNORE INTO conversations VALUES(?,?,?)',(cid,name,'@'+cid))
    if db.execute('SELECT name FROM conversations WHERE id=?',(cid,)).fetchone()[0]!=name:
        raise ValueError
    return cid


def storage(db,cid):
    validate(cid)
    row=db.execute('SELECT storage FROM conversations WHERE id=?',(cid,)).fetchone()
    # Old builds may have indexed a private project. Keep all rows intact.
    if not row or (reserved(row[0]) and not db.execute(
            'SELECT 1 FROM turns WHERE topic=? LIMIT 1',(row[0],)).fetchone()):
        raise ValueError
    return row[0]


def page(db,op,cid,before=None):
    cursor=int(before) if before is not None else 2**63-1
    if op=='history':
        rows=db.execute("""SELECT rowid AS cursor,id,question,result,created,
            (SELECT replacement FROM retries WHERE original=turns.id) AS replacement FROM turns
            WHERE topic=? AND rowid<? ORDER BY rowid DESC LIMIT 101""",(storage(db,cid),cursor))
        items=[dict(r) for r in rows]
        for item in items:
            result=item.pop('result')
            item['reply']=json.loads(result) if result else {'status':'UNKNOWN'}
        limit=100
    else:
        rows=db.execute("""SELECT j.rowid AS cursor,j.*,l.conversation,l.operation
            FROM jobs j LEFT JOIN job_links l ON j.id=l.job
            WHERE l.conversation IS ? AND j.rowid<? ORDER BY j.rowid DESC LIMIT 31""",(cid,cursor))
        items=[dict(r) for r in rows]
        limit=30
    return dict(items=items[:limit],before=items[limit-1]['cursor'] if len(items)>limit else None)

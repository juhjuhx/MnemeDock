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
    db.execute('''CREATE TABLE IF NOT EXISTS conversation_preferences(
        conversation TEXT PRIMARY KEY, revision INTEGER NOT NULL DEFAULT 0,
        pinned INTEGER NOT NULL DEFAULT 0, archived INTEGER NOT NULL DEFAULT 0,
        model TEXT, updated INTEGER)''')
    db.commit()


def directory(db):
    for table in ('turns','projects'):
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
            db.execute(f"""INSERT OR IGNORE INTO conversations
                SELECT lower(hex(randomblob(16))),topic,topic FROM {table}
                WHERE topic NOT IN (SELECT storage FROM conversations)
                  AND (? OR instr(topic, ?) <> 1)
                GROUP BY topic""",(table=='turns',ROOT))
    return [dict(r) for r in db.execute("""SELECT c.id,c.name,coalesce(p.revision,0) revision,
        coalesce(p.pinned,0) pinned,coalesce(p.archived,0) archived,p.model,
        max(coalesce(p.updated,0),coalesce((SELECT strftime('%s',max(created))*1000 FROM turns
            WHERE topic=c.storage),0)) updated FROM conversations c
        LEFT JOIN conversation_preferences p ON c.id=p.conversation
        WHERE instr(c.storage, ?) <> 1
           OR EXISTS (SELECT 1 FROM turns WHERE topic=c.storage)
        ORDER BY updated DESC,c.rowid DESC""",(ROOT,))]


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


def trust(model):
    """Magpie provider namespace, never infer trust across two auto groups."""
    if (not isinstance(model,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:/-]{0,199}',model)
            or any(part in ('','.','..') for part in model.split('/'))):
        raise ValueError
    if model.startswith(('group/','auto/')):
        return ('group',model)
    if '/' in model:
        return ('provider',model.split('/',1)[0])
    return ('exact',model)


def preference(db,cid):
    storage(db,cid)
    row=db.execute('SELECT * FROM conversation_preferences WHERE conversation=?',(cid,)).fetchone()
    return dict(row) if row else dict(revision=0,model=None,pinned=False,archived=False)


def edit(db,cid,revision,changes):
    if (type(changes) is not dict or not changes or set(changes)-{'name','pinned','archived','model'}
            or type(revision) is not int):
        raise ValueError
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    state=preference(db,cid)
    if revision!=state['revision']:
        return dict(status='CONFLICT')
    for flag in ('pinned','archived'):
        if flag in changes and type(changes[flag]) is not bool:
            raise ValueError
    if 'model' in changes and changes['model'] is not None:
        trust(changes['model'])
    if 'name' in changes:
        name=changes['name']
        if not isinstance(name,str) or not 0<len(name.strip())<=80 or not name.isprintable():
            raise ValueError
        db.execute('UPDATE conversations SET name=? WHERE id=?',(name.strip(),cid))
    state.update(changes)
    db.execute("""INSERT OR REPLACE INTO conversation_preferences
        (conversation,revision,pinned,archived,model,updated) VALUES(?,?,?,?,?,strftime('%s','now')*1000)""",
        (cid,revision+1,state['pinned'],state['archived'],state['model']))
    return dict(status='OK',revision=revision+1)

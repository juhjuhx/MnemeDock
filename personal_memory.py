"""主機持有人專用的本機記憶。由 Hub 驗證存取權，絕不呼叫工具或模型。"""
import difflib
import hashlib
import json
import re
import secrets
import sqlite3
import unicodedata

import continuity
import dispatch

KINDS = ('fact', 'preference', 'project', 'skill')
ACTIVE = ('PROPOSED', 'APPROVED')
SECRET = re.compile(
    r'(?i)\b(?:bearer\s+|(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-)[\w-]{8,}|'
    r'-----BEGIN [^-]*PRIVATE KEY|[a-z][a-z0-9+.-]*://[^/\s]*:[^/\s]*@)|'
    r'(?:api[ _-]?key|password|token|secret|密碼|密码|私鑰|私钥|金鑰|登入碼)\s*[:=：]'
)


def migrate(db):
    db.execute('SAVEPOINT memory_schema')
    try:
        _migrate(db)
    except BaseException:
        db.execute('ROLLBACK TO memory_schema')
        raise
    finally:
        db.execute('RELEASE memory_schema')


def _migrate(db):
    """同庫、可重複執行。不使用 executescript 隱式提交呼叫者的交易。"""
    db.execute("""CREATE TABLE IF NOT EXISTS personal_memory(
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, subject TEXT NOT NULL, scope TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('PROPOSED','APPROVED','REJECTED','FORGOTTEN')),
        value TEXT, confidence TEXT NOT NULL, evidence_id TEXT NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP, conflicts_with TEXT,
        conflict_revision INTEGER, tombstone INTEGER NOT NULL DEFAULT 0,
        CHECK((state='FORGOTTEN' AND value IS NULL AND tombstone=1) OR
              (state!='FORGOTTEN' AND length(value) BETWEEN 1 AND 800 AND tombstone=0)))""")
    if 'conflict_revision' not in {col[1] for col in db.execute('PRAGMA table_info(personal_memory)')}:
        db.execute('ALTER TABLE personal_memory ADD COLUMN conflict_revision INTEGER')
    db.execute('''CREATE TABLE IF NOT EXISTS personal_skill_versions(
        memory_id TEXT PRIMARY KEY, digest TEXT NOT NULL, activated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
    db.execute("""CREATE INDEX IF NOT EXISTS personal_memory_scope_state
        ON personal_memory(scope,state,updated_at)""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS personal_memory_approved
        ON personal_memory(scope,kind,subject COLLATE NOCASE) WHERE state='APPROVED'""")
    db.execute("""CREATE TABLE IF NOT EXISTS personal_memory_events(
        event_id TEXT PRIMARY KEY,memory_id TEXT NOT NULL,action TEXT NOT NULL,
        revision INTEGER NOT NULL,owner_authorized INTEGER NOT NULL,
        at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("""CREATE TABLE IF NOT EXISTS personal_memory_disabled(scope TEXT PRIMARY KEY)""")
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='personal_memory_search'").fetchone():
        return
    try:
        db.execute("""CREATE VIRTUAL TABLE personal_memory_search
            USING fts5(subject, value, tokenize='unicode61')""")
    except sqlite3.OperationalError as error:
        if 'no such module: fts5' not in str(error).lower():
            raise
    else:
        db.execute("""INSERT INTO personal_memory_search(rowid,subject,value)
            SELECT rowid,subject,value FROM personal_memory WHERE state='APPROVED' AND tombstone=0""")


def _rows(db, sql, args=()):
    cursor = db.cursor()
    cursor.row_factory = sqlite3.Row
    return [dict(row) for row in cursor.execute(sql, args)]


def _scope(db, obj):
    cid = obj['conversation']
    topic = continuity.storage(db, cid)
    scope = obj.get('scope', 'conversation')
    if scope == 'conversation':
        return cid, topic
    if scope == 'global':
        return 'global', topic
    repo = obj.get('repo')
    if scope == 'project' and isinstance(repo, str) and re.fullmatch(r'[\w.-]+/[\w.-]+', repo, re.ASCII):
        for job, payload, op in db.execute("""SELECT job,payload,operation FROM job_links
                JOIN jobs ON job=jobs.id WHERE conversation=?""", (cid,)):
            if not dispatch.intact(db, job):
                continue
            data = json.loads(payload)
            if (data.get('repo'), data.get('conversation'), data.get('operation')) == (repo, cid, op):
                return 'project:'+repo, topic
    raise ValueError


def _text(value, maximum):
    if not isinstance(value, str):
        raise ValueError
    value = unicodedata.normalize('NFC', value).strip()
    if not 0 < len(value) <= maximum or any(not c.isprintable() and c!='\n' for c in value):
        raise ValueError
    if SECRET.search(unicodedata.normalize('NFKC', value)):
        raise PermissionError
    return value


def _fts(db):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='personal_memory_search'").fetchone())


def _record(db, ident, action):
    row, = _rows(db, 'SELECT rowid,* FROM personal_memory WHERE id=?', (ident,))
    rowid = row.pop('rowid')
    db.execute("""INSERT INTO personal_memory_events(event_id,memory_id,action,revision,owner_authorized)
        VALUES(?,?,?,?,1)""", (secrets.token_hex(16), ident, action, row['revision']))
    if _fts(db):
        db.execute('DELETE FROM personal_memory_search WHERE rowid=?', (rowid,))
        if row['state'] == 'APPROVED':
            db.execute('INSERT INTO personal_memory_search(rowid,subject,value) VALUES(?,?,?)',
                       (rowid, row['subject'], row['value']))
    return row


def _search(db, obj, scope, action):
    recall = action == 'recall'
    disabled = bool(db.execute('SELECT 1 FROM personal_memory_disabled WHERE scope=?', (scope,)).fetchone())
    if recall and disabled:
        return dict(status='OK', items=[], total=0, disabled=True)
    clause = 'scope=? AND tombstone=0'
    params = [scope]
    if recall:
        clause = """scope IN (?, 'global') AND state='APPROVED' AND kind!='skill' AND tombstone=0
            AND scope NOT IN (SELECT scope FROM personal_memory_disabled)"""
    elif action == 'export':
        clause += " AND state='APPROVED'"
    query = obj.get('query','')
    if query:
        query = _text(query, 120)
        match = 'instr(lower(subject),lower(?)) OR instr(lower(value),lower(?))'
        params.extend((query, query))
        # FTS5 做字詞比對，中文無空白的子字串仍由 instr 覆蓋。
        if _fts(db) and any(c.isalnum() for c in query):
            match += ' OR rowid IN (SELECT rowid FROM personal_memory_search WHERE personal_memory_search MATCH ?)'
            params.append('"'+query.replace('"','""')+'"')
        clause += ' AND ('+match+')'
    count = db.execute('SELECT count(*) FROM personal_memory WHERE '+clause, params).fetchone()[0]
    offset = 0 if recall else obj.get('offset',0)
    if type(offset) is not int or not 0 <= offset < 2**63:
        raise ValueError
    limit = 50 if action=='list' else 200
    rows = _rows(db, 'SELECT * FROM personal_memory WHERE '+clause+
                 """ ORDER BY updated_at DESC, confidence='USER_STATED' DESC, rowid DESC
                     LIMIT ? OFFSET ?""", (*params, limit, offset))
    if recall:
        remaining = 4000
        selected = []
        for row in rows:
            size = len(row['value'])+len(row['subject'])+3
            if size > remaining:
                continue
            remaining -= size
            selected.append(row)
            if len(selected)==6:
                break
        rows = selected
        count = len(rows)
    return dict(status='OK', items=rows, total=count, disabled=disabled,
                next=offset+limit if count>offset+limit else None)


def _same(db, scope, kind, subject):
    return _rows(db, """SELECT * FROM personal_memory WHERE scope=? AND kind=?
         AND subject=? COLLATE NOCASE AND state IN ('PROPOSED','APPROVED')""",
         (scope, kind, subject))


def _fields(obj):
    if obj.get('sensitive') or obj.get('containsSecret'):
        raise PermissionError
    kind = obj.get('kind','fact')
    if kind not in KINDS:
        raise ValueError
    return kind, ' '.join(_text(obj['subject'],80).split()), _text(obj['value'],800)


def _propose(db, obj, scope, topic, imported=None):
    kind, subject, value = _fields(obj)
    cid = obj['conversation']
    evidence = 'owner:'+cid
    inferred = obj.get('inferred', False)
    if type(inferred) is not bool or (inferred and not obj.get('turn')):
        raise ValueError
    if 'turn' in obj:
        turn = obj['turn']
        continuity.validate(turn)
        if not db.execute('SELECT 1 FROM turns WHERE topic=? AND id=?', (topic, turn)).fetchone():
            raise ValueError
        evidence = 'turn:'+cid+':'+turn
    if imported:
        evidence = 'import:'+imported
    current = _same(db, scope, kind, subject)
    for row in current:
        if row['value']==value:
            return row
    conflict = next((r for r in current if r['state']=='APPROVED'), {})
    ident = imported or secrets.token_hex(16)
    db.execute("""INSERT INTO personal_memory
        (id,kind,subject,scope,state,value,confidence,evidence_id,conflicts_with,conflict_revision)
        VALUES(?,?,?,?,'PROPOSED',?,?,?,?,?)""", (ident, kind, subject, scope, value,
        'INFERRED' if inferred or imported else 'USER_STATED', evidence, conflict.get('id'), conflict.get('revision')))
    return _record(db, ident, 'IMPORT' if imported else 'PROPOSE')


def _import(db, obj, scope, topic, commit):
    items = obj['items']
    if type(items) is not list or not 1 <= len(items) <= 200:
        raise ValueError
    preview = []
    seen = set()
    for item in items:
        if type(item) is not dict or item.get('scope')!=scope or item.get('state')!='APPROVED':
            raise ValueError
        kind, subject, value = _fields(item)
        ident = item['id']
        continuity.validate(ident)
        if ident in seen:
            raise ValueError
        seen.add(ident)
        prior = db.execute('SELECT scope,state FROM personal_memory WHERE id=?', (ident,)).fetchone()
        if prior and prior[0]!=scope:
            raise ValueError
        if prior:
            decision = 'FORGOTTEN' if prior[1]=='FORGOTTEN' else 'ALREADY_EXISTS'
        else:
            current = _same(db, scope, kind, subject)
            decision = 'CONFLICT' if current else 'PROPOSE'
        preview.append(dict(id=ident, subject=subject, decision=decision))
    if not commit:
        return dict(status='OK', items=preview, total=len(items))
    if obj.get('confirmed') is not True or any(p['decision'] not in ('PROPOSE','CONFLICT') for p in preview):
        return dict(status='CONFLICT')
    restored = [_propose(db, dict(item, conversation=obj['conversation']), scope, topic, item['id'])
                for item in items]
    return dict(status='OK', items=restored, total=len(restored))


def _change(db, obj, scope, action):
    ident, revision = obj['id'], obj['revision']
    continuity.validate(ident)
    if type(revision) is not int:
        raise ValueError
    found = _rows(db, 'SELECT * FROM personal_memory WHERE id=? AND scope=?', (ident, scope))
    if not found or found[0]['revision']!=revision or found[0]['tombstone']:
        return dict(status='CONFLICT')
    item = found[0]
    extra, args = '', []
    if obj.get('sensitive') or obj.get('containsSecret'):
        raise PermissionError
    skill = item['kind']=='skill'
    if skill and action in ('skill_preview', 'approve', 'rollback'):
        preview = _skill_preview(db, item)
        if action == 'skill_preview':
            return preview
        if (obj.get('confirmed') is not True or obj.get('digest')!=preview['digest']
                or obj.get('permissionChange') or obj.get('billingChange')
                or preview['test']!='PASS'):
            raise PermissionError
        if action=='rollback':
            return _rollback(db, item, preview)
    if action == 'forget':
        db.execute('DELETE FROM personal_skill_versions WHERE memory_id=?', (ident,))
        extra = ", value=NULL, subject='', evidence_id='', conflicts_with=NULL, tombstone=1"
        state = 'FORGOTTEN'
    elif action == 'edit' and item['state'] in ACTIVE:
        value = _text(obj['value'],800)
        if skill and item['state']=='APPROVED':
            candidate = dict(conversation=obj['conversation'], subject=item['subject'], kind='skill', value=value)
            return dict(status='OK', item=_propose(db, candidate, scope, None))
        extra = ", value=?, confidence='USER_STATED', evidence_id=?"
        args = [value, 'owner:'+obj['conversation']]
        state = 'PROPOSED'
    elif action == 'approve' and item['state']=='PROPOSED':
        current = _same(db, scope, item['kind'], item['subject'])
        active = next((r for r in current if r['state']=='APPROVED'), None)
        if active:
            if (active['id']!=item['conflicts_with'] or active['revision']!=item['conflict_revision']):
                return dict(status='CONFLICT')
            db.execute("""UPDATE personal_memory SET state='REJECTED',
                updated_at=CURRENT_TIMESTAMP,revision=revision+1 WHERE id=?""", (active['id'],))
            _record(db, active['id'], 'REJECT')
        elif item['conflicts_with'] is not None:
            return dict(status='CONFLICT')
        if skill:
            db.execute('INSERT INTO personal_skill_versions(memory_id,digest) VALUES(?,?)',
                       (ident, preview['digest']))
        state = 'APPROVED'
    elif action == 'reject' and item['state']=='PROPOSED':
        state = 'REJECTED'
    else:
        raise ValueError
    db.execute("UPDATE personal_memory SET state=?,revision=revision+1,updated_at=CURRENT_TIMESTAMP"+
               extra+" WHERE id=? AND revision=?", (state, *args, ident, revision))
    return dict(status='OK', item=_record(db, ident, action.upper()))


def handle(db, obj):
    """僅供通過 Hub 管理者授權的呼叫者。交易外沒有網路、模型或派工副作用。"""
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE' if obj.get('action') not in ('list','recall','export','preview_import') else 'BEGIN')
    db.execute('SAVEPOINT memory_op')
    try:
        scope, topic = _scope(db, obj)
        action = obj.get('action','list')
        if action in ('list','recall','export'):
            return _search(db, obj, scope, action)
        if action in ('preview_import','import'):
            return _import(db, obj, scope, topic, action=='import')
        if action == 'disable':
            if type(obj['disabled']) is not bool:
                raise ValueError
            if obj['disabled']:
                db.execute('INSERT OR IGNORE INTO personal_memory_disabled VALUES(?)', (scope,))
            else:
                db.execute('DELETE FROM personal_memory_disabled WHERE scope=?', (scope,))
            return dict(status='OK', disabled=obj['disabled'])
        if action == 'propose':
            return dict(status='OK', item=_propose(db, obj, scope, topic))
        return _change(db, obj, scope, action)
    except (KeyError, ValueError, TypeError, PermissionError, sqlite3.IntegrityError) as error:
        db.execute('ROLLBACK TO memory_op')
        return dict(status='RESTRICTED' if isinstance(error, PermissionError) else 'INVALID')
    except BaseException:
        db.execute('ROLLBACK TO memory_op')
        raise
    finally:
        db.execute('RELEASE memory_op')


# 技能只保留文字版本。無 shell、工具、安裝、路由或權限設定入口。
_POLICY = re.compile(
    r"(?i)\b(?:sudo|chmod|curl|wget|shell|exec|billing|permission|provider|api_key|auto_approve)\b"
    r"|https?://|\x60\x60\x60|\$\(|權限|自動批准|自動核准|付費|帳單|路由|額度|金鑰"
)


def _digest(item):
    data = [item[k] for k in ('id','scope','subject','value','evidence_id','conflicts_with')]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()


def _skill_preview(db, item):
    previous = None
    if item['conflicts_with']:
        rows = _rows(db, """SELECT m.*,v.digest FROM personal_memory m
            JOIN personal_skill_versions v ON v.memory_id=m.id
            WHERE m.id=? AND m.scope=? AND m.kind='skill' AND m.subject=? COLLATE NOCASE
            AND m.tombstone=0""", (item['conflicts_with'],item['scope'],item['subject']))
        if rows and _digest(rows[0])==rows[0]['digest']:
            previous = rows[0]
    before = previous['value'] if previous else ''
    restricted = _POLICY.search(unicodedata.normalize('NFKC', item['subject']+' '+item['value']))
    changes = difflib.unified_diff(before.splitlines(), item['value'].splitlines(),
                                   fromfile='原版本', tofile='提案', lineterm='')
    return dict(status='OK', digest=_digest(item), diff='\n'.join(changes),
                test='RESTRICTED' if restricted else 'PASS', check='TEXT_ONLY_POLICY',
                previous=previous['id'] if previous else None)


def _rollback(db, item, preview):
    if item['state']!='APPROVED' or not preview['previous']:
        return dict(status='CONFLICT')
    previous = preview['previous']
    prior = _rows(db, "SELECT * FROM personal_memory WHERE id=? AND state='REJECTED'", (previous,))
    if not prior or _skill_preview(db, prior[0])['test']!='PASS':
        return dict(status='CONFLICT')
    db.execute("""UPDATE personal_memory SET state='REJECTED',
        revision=revision+1,updated_at=CURRENT_TIMESTAMP WHERE id=?""", (item['id'],))
    _record(db, item['id'], 'REJECT')
    db.execute("""UPDATE personal_memory SET state='APPROVED',
        revision=revision+1,updated_at=CURRENT_TIMESTAMP WHERE id=?""", (previous,))
    return dict(status='OK', item=_record(db, previous, 'APPROVE'))

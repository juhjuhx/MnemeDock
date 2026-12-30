"""主機持有的模型路由。目錄、真實回答及一次性診斷分開記錄。"""
import hashlib
import http.client
import json
import os
import re
import time
from datetime import datetime, timezone

import workspace


TTL = 60
PAGE = 50
ROLES = {'chat': 'MAGPIE_MODEL', 'review': 'MAGPIE_REVIEW_MODEL',
         'build': 'MAGPIE_BUILD_MODEL'}


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_./:+-]{0,199}', value):
        return None
    if ('//' in value or '..' in value or value.endswith('/')
            or re.search(r'(^|/)(sk-|ghp_|github_pat_|AIza|eyJ[A-Za-z0-9_-]+[.])', value)
            or re.search(r'(^|/)(localhost|127[.]|192[.]168[.]|10[.]\d+[.]|\d+[.]\d+[.]\d+[.]\d+:)', value)):
        return None
    return value


def allowed():
    """An upstream catalog can never enlarge the host's explicit allowlist."""
    extra = os.getenv('DOCK_OPERATOR_MODELS', '').split(',')
    ids = (item.strip() for item in (*workspace.choices(), *extra))
    return list(dict.fromkeys(item for item in ids if _id(item)))[:1000]


def _port():
    base = os.getenv('DOCK_API_BASE', 'http://127.0.0.1:3425/v1')
    m = re.fullmatch(r'http://127[.]0[.]0[.]1:([1-9][0-9]{0,4})/v1/?', base)
    return int(m[1]) if m and int(m[1]) <= 65535 else None


def _scope():
    base = os.getenv('DOCK_API_BASE', 'http://127.0.0.1:3425/v1').rstrip('/')
    # Use the Hub's gateway_id convention without importing hub.
    return hashlib.sha256(json.dumps(base,ensure_ascii=False).encode()).hexdigest()


def _utc(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat(timespec='seconds') if stamp else None


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS operator_routes(
        slot INTEGER PRIMARY KEY CHECK(slot=1), revision INTEGER NOT NULL, settings TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS operator_probes(
        operation TEXT PRIMARY KEY, endpoint TEXT NOT NULL, receipt TEXT NOT NULL)""")


def _read(db):
    row = db.execute('SELECT revision,settings FROM operator_routes WHERE slot=1').fetchone()
    old = json.loads(row[1]) if row else {}
    if old.get('endpoint') != _scope():
        old = dict(endpoint=_scope(), checked=None, http=None, ids=[], valid=False,
                   overrides={}, disabled=[])
    old['revision'] = row[0] if row else 0
    return old


def _save(db, state):
    expected = state['revision']
    payload = json.dumps(state, separators=(',', ':'))
    if not expected:
        changed = db.execute('INSERT OR IGNORE INTO operator_routes VALUES(1,1,?)',(payload,))
    else:
        changed = db.execute('UPDATE operator_routes SET settings=?, revision=revision+1 '
                             'WHERE slot=1 AND revision=?',(payload,expected))
    return 'OK' if changed.rowcount == 1 else 'CONFLICT'


def _roles(state):
    return {k: _id(state['overrides'].get(k, os.getenv(env))) for k,env in ROLES.items()}


def roles(db):
    """Preserve a stale configured route; do not silently substitute another."""
    return _roles(_read(db))


def _catalog(state):
    if not state['checked']:
        return 'UNCHECKED'
    if not state['valid']:
        return 'UNAVAILABLE'
    return 'OK' if 0 <= time.time() - state['checked'] < TTL else 'STALE'


def _enabled(state, model):
    return bool(_id(model) and model in allowed() and model not in state['disabled'])


def selectable(db, model):
    state = _read(db)
    return _enabled(state, model) and _catalog(state) == 'OK' and model in state['ids']


def usable(db, model):
    # Expiry prevents selecting another model, not using a previously approved one.
    state = _read(db)
    if not _id(model) or model in state['disabled']:
        return False
    if model in state['overrides'].values() and model not in allowed():
        return False
    return not state.get('verified',state['valid']) or model in state['ids']


def _request(model=None):
    """Fixed host endpoint. No keys, redirect handler, proxy, user content or fallback."""
    port = _port()
    if not port:
        return None, None
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=15 if model else 3)
    status = None
    try:
        if model:
            payload = dict(model=model, stream=False, max_tokens=24,
                           messages=[dict(role='user', content='Reply only OK.')])
            conn.request('POST','/v1/chat/completions',json.dumps(payload),
                         {'Content-Type':'application/json'})
        else:
            conn.request('GET','/v1/models')
        with conn.getresponse() as response:
            status = response.status
            if status != 200:
                return status, None
            limit = 65536 if model else 2_000_000
            body = response.read(limit+1)
            if len(body) > limit or response.length:
                return status, None
            result = json.loads(body)
            return status, result if isinstance(result, dict) else None
    except (OSError, ValueError, RecursionError, http.client.HTTPException):
        return status, None
    finally:
        conn.close()


def _refresh(db, state):
    code, reply = _request()
    rows = reply.get('data') if reply else None
    valid = bool(isinstance(rows, list) and len(rows)<=10000 and not reply.get('has_more')
                 and not reply.get('next') and all(isinstance(r,dict) and
                 isinstance(r.get('id'),str) and r['id'].strip() for r in rows))
    state['verified'] = valid or state.get('verified',state['valid'])
    if valid:
        state['ids'] = sorted({r['id'] for r in rows if _id(r['id'])})
    state.update(checked=time.time(), valid=valid, http=code)
    with db:
        status = _save(db, state)
    return 'UNAVAILABLE' if not valid and status=='OK' else status


def _edit(state, obj):
    model = _id(obj.get('model'))
    if type(obj.get('revision')) is not int or obj['revision'] != state['revision']:
        return 'CONFLICT'
    if not model or model not in allowed():
        return 'NOT_ALLOWED'
    if obj['action']=='disable':
        disabled = obj.get('disabled',True)
        if type(disabled) is not bool:
            return 'INVALID'
        blocked = set(state['disabled'])
        if disabled:
            blocked.add(model)
        elif _catalog(state)=='OK' and model in state['ids']:
            blocked.discard(model)
        else:
            return 'STALE'
        state['disabled'] = sorted(blocked)
        return 'OK'
    if _catalog(state)!='OK' or model not in state['ids']:
        return 'STALE'
    if model in state['disabled']:
        return 'DISABLED'
    if obj['action']=='role':
        role = obj.get('role')
        if not isinstance(role,str) or role not in ROLES:
            return 'INVALID'
        state['overrides'][role] = model
    return 'OK'


def _probe(db, obj):
    op = obj.get('operation')
    if not isinstance(op,str) or not re.fullmatch('[a-f0-9]{32}', op):
        return 'INVALID', None
    # Persist uncertainty before network I/O. A lost response is never retried.
    with db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT endpoint,receipt FROM operator_probes WHERE operation=?',(op,)).fetchone()
        if row:
            saved = json.loads(row[1])
            if row[0]!=_scope() or saved['requested']!=obj.get('model'):
                return 'CONFLICT', None
            return saved['status'], saved
        state = _read(db)
        status = _edit(state, obj)
        if status!='OK':
            return status, None
        model = obj['model']
        receipt = dict(operation=op, requested=model, actual=None, status='UNKNOWN',
                       checked=_utc(time.time()), http=None, cost=None)
        db.execute('INSERT INTO operator_probes VALUES(?,?,?)',
                   (op,state['endpoint'],json.dumps(receipt)))
    code, reply = _request(model)
    receipt.update(http=code,checked=_utc(time.time()))
    if code == 200 and reply:
        rows = reply.get('choices')
        message = (rows[0].get('message') if isinstance(rows,list) and rows
                   and isinstance(rows[0],dict) else None)
        actual = _id(reply.get('model'))
        receipt['actual'] = actual
        answer = message.get('content') if isinstance(message,dict) else None
        if actual and isinstance(answer,str) and answer.strip().upper().rstrip('.')=='OK':
            receipt['status'] = 'OK' if actual==model or _group(model) else 'MISMATCH'
    elif code and 400 <= code < 500:
        receipt['status'] = 'FAILED'
    with db:
        db.execute('UPDATE operator_probes SET receipt=? WHERE operation=?',
                   (json.dumps(receipt),op))
    return receipt['status'], receipt


def _group(model):
    return model.startswith(('group/','auto/'))


def _admin():
    return os.getenv('DOCK_OPERATOR_ADMIN')=='yes' and os.getenv('DOCK_READ_ONLY')!='yes'


def _source(model):
    return model.split('/',1)[0] if '/' in model else 'magpie'


def _last_reply(db):
    # Return bounded receipt metadata only. No question, answer or raw reply crosses the API.
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='turns'").fetchone():
        return None
    row = db.execute("""SELECT strftime('%Y-%m-%dT%H:%M:%SZ',created),
                    json_extract(result,'$.requested'),json_extract(result,'$.model'),
                    json_extract(result,'$.usage.total_tokens')
                    FROM (SELECT created,result FROM turns ORDER BY rowid DESC LIMIT 40)
                    WHERE json_valid(result) AND json_extract(result,'$.gateway')=?
                    AND json_extract(result,'$.mode')='chat'
                    AND length(json_extract(result,'$.answer'))>0 LIMIT 1""",(_scope(),)).fetchone()
    if row:
        return dict(checked=row[0], requested=_id(row[1]), actual=_id(row[2]),
                    tokens=row[3] if type(row[3]) is int else None, cost=None)
    return None


def _view(db, query, mode, offset, status, probe, source=None):
    state = _read(db)
    catalog = _catalog(state)
    selected = _roles(state)
    permitted = set(allowed())
    live = set(state['ids'])
    denied = set(state['disabled'])
    missing = [role for role, model in selected.items() if model and
               (model in denied or (role in state['overrides'] and model not in permitted)
                or (state.get('verified',state['valid']) and model not in live))]
    if probe is None:
        last = db.execute('SELECT receipt FROM operator_probes WHERE endpoint=? '
                          'ORDER BY rowid DESC LIMIT 1',(state['endpoint'],)).fetchone()
        probe = json.loads(last[0]) if last else None
    models = permitted | live | {m for m in selected.values() if m}
    ordered = sorted(models, key=lambda m:(m not in permitted, m.casefold(),m))
    matches = [m for m in ordered if query in m.casefold() and (not source or _source(m)==source)
               and
               (not mode or mode=='all' or _group(m)==(mode=='auto'))]
    items = [dict(id=m, source=_source(m),
                  group=_group(m), allowed=m in permitted,
                  available=catalog=='OK' and m in live, disabled=m in denied)
             for m in matches[offset:offset+PAGE]]
    return dict(status=status, revision=state['revision'], checked=_utc(state['checked']),
                http=state['http'], admin=_admin(), catalog=catalog, roles=selected,
                missing=missing, items=items, total=len(matches), last_probe=probe,
                sources=sorted({_source(m) for m in ordered})[:100],last_reply=_last_reply(db))


def handle(db, obj):
    """The caller authenticates the Hub session. This method owns its short writes."""
    action = obj.get('action','list')
    source = obj.get('source')
    query, mode, offset = obj.get('query',''), obj.get('mode'), obj.get('offset',0)
    if ((source not in (None,'') and not _id(source))
            or not isinstance(query,str) or len(query)>200 or mode not in (None,'','all','manual','auto')
            or type(offset) is not int or not 0<=offset<=12000):
        return _view(db,'',None,0,'INVALID',None)
    status, probe = 'OK', None
    if action=='list':
        pass
    elif os.getenv('DOCK_READ_ONLY')=='yes':
        status = 'READ_ONLY'
    elif db.in_transaction:
        status = 'BUSY'
    elif action=='refresh':
        status = _refresh(db,_read(db))
    elif action not in ('role','disable','probe'):
        status = 'INVALID'
    elif not _admin() or obj.get('confirmed') is not True:
        status = 'CONFIRM_REQUIRED' if _admin() else 'FORBIDDEN'
    elif action=='probe':
        status, probe = _probe(db,obj)
    else:
        state = _read(db)
        status = _edit(state,obj)
        if status=='OK':
            with db:
                status = _save(db,state)
    return _view(db,query.strip().casefold(),mode,offset,status,probe,source)

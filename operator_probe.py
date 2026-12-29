import os
import shutil
from operator_capabilities import describe


def installed() -> list[dict]:
    names = ("paseo", "devin", "mira", "orca", "dsh", "opencode", "hermes", "pi", "codex")
    result = []
    for name in names:
        location = shutil.which(name)
        result.append({"id": name, "installed": bool(location) and os.path.isabs(location)})
    return result


def handle(db,obj,choices):
    """Detection is not permission. Only alter the preference for future drafts."""
    import datetime
    import subprocess
    import tempfile
    import re
    admin=os.getenv('DOCK_OPERATOR_ADMIN')=='yes' and os.getenv('DOCK_READ_ONLY')!='yes'
    migrate(db)
    available=installed()
    if not any(row['id']=='omo' for row in available):
        available.append(dict(id='omo',installed=os.path.isabs(shutil.which('omo') or '')))
    allowed={c['worker'] for c in choices}
    action=obj.get('action','list')
    ident=obj.get('worker')
    if action!='list':
        if not admin or obj.get('confirmed') is not True:
            return dict(status='READ_ONLY')
        rows=[row for row in available if row['id']==ident]
        if not rows:
            raise ValueError
        if action=='probe':
            version=None
            # No general command arguments, accounts, global settings or model call.
            if rows[0]['installed'] and ident in ('paseo','dsh','opencode','hermes','codex'):
                with tempfile.TemporaryDirectory() as tmp:
                    env=dict(HOME=tmp,PATH=os.defpath+':/opt/homebrew/bin',PASEO_HOME=tmp,
                             OPENCODE_DISABLE_AUTOUPDATE='1',HERMES_HOME=tmp,DSH_HOME=tmp)
                    try:
                        proc=subprocess.run([shutil.which(ident),'--version'],cwd=tmp,env=env,
                            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5)
                        m=re.search(rb'\b\d+\.\d+\.\d+\b',proc.stdout[:256])
                        if proc.returncode==0 and m:
                            version=m[0].decode()
                    except (OSError,subprocess.TimeoutExpired):
                        pass
            checked=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
            db.execute('INSERT INTO executor_preferences(id,version,checked) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET version=excluded.version,checked=excluded.checked',(ident,version,checked))
        elif action=='select' and rows[0]['installed'] and ident in allowed:
            db.execute('UPDATE executor_preferences SET selected=0')
            db.execute('INSERT INTO executor_preferences(id,selected) VALUES(?,1) ON CONFLICT(id) DO UPDATE SET selected=1,disabled=0',(ident,))
        elif action=='disable':
            db.execute('INSERT INTO executor_preferences(id,disabled) VALUES(?,1) ON CONFLICT(id) DO UPDATE SET selected=0,disabled=1',(ident,))
        else:
            raise ValueError
    for row in available:
        worker=row['id']
        saved=db.execute('SELECT * FROM executor_preferences WHERE id=?',(worker,)).fetchone()
        saved=dict(saved) if saved else {}
        row.update(version=saved.get('version'),checked=saved.get('checked'),selected=bool(saved.get('selected')),
                   disabled=bool(saved.get('disabled')),selectable=worker in allowed and row['installed'],
                   **describe(worker,row['installed'],saved.get('version'),worker in allowed,bool(saved.get('disabled'))))
    return dict(items=available,status='OK',admin=admin)


def migrate(db):
    db.execute('CREATE TABLE IF NOT EXISTS executor_preferences(id TEXT PRIMARY KEY, version TEXT, checked TEXT, selected INTEGER DEFAULT 0, disabled INTEGER DEFAULT 0)')


def enabled(db,worker):
    return not db.execute('SELECT 1 FROM executor_preferences WHERE id=? AND disabled=1',(worker,)).fetchone()


def options(db,choices):
    selected=db.execute('SELECT id FROM executor_preferences WHERE selected=1 AND disabled=0').fetchone()
    return sorted([c for c in choices if enabled(db,c['worker'])],
                  key=lambda c: bool(selected and c['worker']!=selected[0]))

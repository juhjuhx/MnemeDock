"""One opt-in grant per local plugin, one existing Hub ledger."""
from dataclasses import asdict
import hmac
import json
import os
import re
import secrets
import time
import tempfile
from subprocess import SubprocessError

import continuity
import dispatch
import dock_bridge
import dock_transport as wire
import operator_sources as sources
import portal


def registry(db):
    db.execute("CREATE TABLE IF NOT EXISTS plugin_config(id TEXT PRIMARY KEY, data TEXT)")
    return db.execute('SELECT host FROM identity').fetchone()[0]


def read(db,key):
    row=db.execute('SELECT data FROM plugin_config WHERE id=?',(key,)).fetchone()
    return json.loads(row[0]) if row else dict(revision=0,status='未連線')


def scope(db,key):
    g=wire.grant(key)
    if g['host']!=registry(db) or not portal.allowed(g['workspace']):
        raise PermissionError
    continuity.storage(db,g['conversation'])
    return g


def bind(db,key,workspace,base,conversation):
    if not sources._admin() or key not in wire.HOSTS or not portal.allowed(workspace) or not re.fullmatch('[a-f0-9]{40}',base):
        raise PermissionError
    continuity.storage(db,conversation)
    g=dict(workspace=workspace,base=base,conversation=conversation,host=registry(db),
           key=secrets.token_hex(32),session=secrets.token_hex(16))
    path=wire.home()/('plugin-'+key+'.json')
    with os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'w') as f:
        json.dump(g,f)


def valid_target(db,obj):
    return (obj.get('peer')==registry(db) and type(obj.get('revision')) is int
            and read(db,obj['id'])['revision']==obj['revision']
            and any(t['id']==obj.get('conversation') and not t['archived'] for t in continuity.directory(db)))


def verify(obj,run,ledger):
    repo=obj.get('workspace')
    if (not sources._admin() or obj.get('confirmed') is not True or obj.get('id') not in wire.HOSTS
            or obj.get('peer')!=obj.get('host') or not portal.allowed(repo)):
        return None
    with ledger() as db:
        if not valid_target(db,obj):
            return None
    try:
        sha=run('gh','api','--hostname','github.com','repos/'+repo+'/commits/HEAD','--jq','.sha')
        return sha if re.fullmatch('[0-9a-f]{40}',sha) else None
    except (OSError,SubprocessError):
        return None


def manage(db,obj,verified=None):
    db.execute('BEGIN IMMEDIATE')
    host=registry(db)
    admin=sources._admin()
    items=[]
    targets=dict(orca='≥1.4.276',paseo='0.23.2',alma='95894901',magpie='0.1.8056',mirasim='0.0.940')
    for key in wire.HOSTS:
        state=read(db,key)
        gateway=key=='magpie'
        current=state.get('active',{})
        grant={}
        if admin and obj.get('action')=='list':
            try:
                grant=scope(db,key)
            except (ValueError,OSError,KeyError,TypeError):
                pass
        items.append(dict(id=key,bound=bool(grant),base=grant.get('base'),conversation=grant.get('conversation'),
            name='Mira Bot · Mirasim' if key=='mirasim' else key.title(),role='模型目錄與 MCP' if gateway else 'MCP 插件',
            protocol='http' if gateway else 'stdio',port=current.get('port',sources._port() if gateway else None),
            host=host,workspace=grant.get("workspace") or (state.get('candidate') or current).get('workspace',os.getenv('DOCK_REPO','')),
            version='目標 '+targets[key]+' · 本機版本未驗',checked=state.get('checked',''),status=state['status'],
            revision=state['revision'],enabled=bool(current)))
    if obj.get('action')=='list':
        threads=[dict(id=r['id'],name=r['name']) for r in continuity.directory(db)
                 if not r['archived']] if admin else []
        return dict(status='OK',admin=admin,items=items,threads=threads,
                    projects=sorted(set(portal.projects().values())) if admin else [])
    if not admin:
        return dict(status='READ_ONLY')
    key=obj['id']
    if key not in wire.HOSTS or obj.get('peer')!=host:
        return dict(status='主機不符')
    state=read(db,key)
    if type(obj.get('revision')) is not int or obj.get('revision')!=state['revision']:
        return dict(status='設定已變更，請重新讀取')
    action=obj['action']
    try:
        if action=='verify':
            if not verified or not valid_target(db,obj) or not portal.allowed(obj.get('workspace')):
                return dict(status='無法核對版本，請檢查專案或 GitHub 權限')
            state['proof']=dict(conversation=obj['conversation'],workspace=obj['workspace'],base=verified,stamp=time.time())
            db.execute('INSERT OR REPLACE INTO plugin_config VALUES(?,?)',(key,json.dumps(state)))
            return dict(status='OK',base=verified)
        if action=='bind':
            proof=state.get('proof',{})
            if (not proof or obj.get('conversation')!=proof.get('conversation') or obj.get('confirmed') is not True or obj.get('workspace')!=proof['workspace']
                    or obj.get('base')!=proof['base'] or not 0<=time.time()-proof['stamp']<=60
                    or obj.get('conversation') not in {t['id'] for t in continuity.directory(db) if not t['archived']}):
                return dict(status='請重新核對版本和對話')
            bind(db,key,proof['workspace'],proof['base'],obj['conversation'])
            state=dict(revision=state['revision'],status='已綁定')
        elif action in ('disable','revoke'):
            if action=='revoke':
                (wire.home()/('plugin-'+key+'.json')).unlink(missing_ok=True)
            state=dict(revision=state['revision'],status='已撤銷' if action=='revoke' else '已停用',
                       previous=state.get('active') if action=='disable' else None)
        elif action in ('probe','apply','restore'):
            g=scope(db,key)
            candidate=dict(session=g['session'],workspace=obj['workspace'],port=obj['port'])
            if action=='restore':
                candidate=state.get('previous')
            if not candidate or candidate['session']!=g['session'] or candidate['workspace']!=g['workspace']:
                return dict(status='工作區或授權不符')
            if key=='magpie':
                if not sources._port() or candidate['port']!=sources._port():
                    return dict(status='僅允許主機已設定的目錄埠')
                code,data=sources._request()
                if code!=200 or not isinstance((data or {}).get('data'),list):
                    return dict(status='目錄無法連線')
            elif candidate['port'] is not None:
                return dict(status='stdio 無連接埠')
            if action=='probe':
                state.update(candidate=candidate,stamp=time.time(),status='本機授權有效 · 待套用')
            else:
                if action=='apply' and (state.get('candidate')!=candidate or time.time()-state['stamp']>60):
                    return dict(status='請先測試')
                state.update(active=candidate,previous=state.get('active'),candidate=None,status='已套用 · 等待 MCP')
            state['checked']=sources._utc(time.time())
        else:
            raise ValueError
    except (PermissionError,OSError,KeyError,ValueError):
        return dict(status='需主機授權 · 請先安裝並綁定')
    state['revision']+=1
    db.execute('INSERT OR REPLACE INTO plugin_config VALUES(?,?)',(key,json.dumps(state)))
    return dict(status=state['status'])


def run_isolated(runner,route,prompt,job):
    # The bridge only delivers the approved text. Do not inherit global tools or project config.
    model=job['build_route']
    provider=dict(npm='@ai-sdk/openai-compatible',name='Magpie',
                  options=dict(baseURL='http://127.0.0.1:'+str(job['gateway_port'])+'/v1',apiKey='local'),
                  models={model:dict(name=model)})
    config=dict(provider=dict(magpie=provider),enabled_providers=['magpie'],model='magpie/'+model,
                small_model='magpie/'+model,permission={'*':'deny'},autoupdate=False,share='disabled')
    with tempfile.TemporaryDirectory() as home:
        home=os.path.realpath(home)
        env=dict(HOME=home,PATH=os.environ['PATH'],OPENCODE_CONFIG_CONTENT=json.dumps(config),
                 OPENCODE_DISABLE_AUTOUPDATE='1',OPENCODE_DISABLE_DEFAULT_PLUGINS='1',
                 OPENCODE_DISABLE_CLAUDE_CODE='1')
        return runner.run([*route[:2],'--standalone',*route[2:],prompt],cwd=home,env=env,timeout=1800)


def can_launch(db,job):
    b=job['bridge']
    route=job.get('build_route')
    if (not sources._admin() or not sources._port() or job.get('gateway_port')!=sources._port()
            or os.getenv('DOCK_PROVIDER','magpie')!='magpie' or job['worker']!='opencode' or job.get('provider')!='magpie'
            or b['budget']!=0 or not route or not route.endswith(':free')
            or route!=os.getenv('DOCK_BRIDGE_FREE_MODEL')):
        return False
    try:
        g=scope(db,b['plugin'])
        return (g['session']==b['session']==read(db,b['plugin']).get('active',{}).get('session')
                and g['base']==job['base'] and g['workspace']==job['repo']
                and g['conversation']==job['conversation'] and g['host']==b['host'])
    except (ValueError,KeyError,OSError):
        return False


def execute(db,key,g,name,args,insert):
    dock_bridge.validate(name,args)
    if name=='dock_capabilities':
        return dict(version=1,tools=dock_bridge.TOOL_NAMES,approval='host only')
    cid=g['conversation']
    binding=dict(plugin=key,session=g['session'],host=g['host'],workspace=g['workspace'],
                 runtime='opencode',role='build',skills=[],budget=0)
    if name=='dock_submit_draft':
        if not sources._admin():
            raise PermissionError
        prior=db.execute("""SELECT j.* FROM jobs j JOIN job_links l ON j.id=l.job
                            WHERE l.operation=?""",(args['operation'],)).fetchone()
        if prior:
            frozen=json.loads(prior['payload'])
            if (frozen.get('bridge')!=binding or frozen.get('goal')!=args['goal']
                    or not dispatch.intact(db,prior['id'])):
                return dict(status='CONFLICT')
            return dict(id=prior['id'],state=prior['state'],operation=args['operation'])
        item=dict(repo=g['workspace'],base=g['base'],goal=args['goal'],worker='opencode',
                  mode='local patch only',revision=1,conversation=cid,operation=args['operation'],
                  provider=os.getenv('DOCK_PROVIDER','magpie'),build_route=sources.roles(db)['build'],
                  bridge=binding,gateway_port=sources._port())
        try:
            job=insert(db,item)
        except ValueError:
            return dict(status='CONFLICT')
        return dict(id=job['id'],state=job['state'],operation=args['operation'])
    query="""SELECT j.*,l.operation,j.rowid AS pos FROM jobs j JOIN job_links l ON l.job=j.id
             WHERE l.conversation=? AND json_extract(j.payload,'$.bridge.session')=?"""
    fields=[cid,g['session']]
    if 'id' in args:
        query+=' AND j.id=?'
        fields.append(args['id'])
    if 'cursor' in args:
        query+=' AND j.rowid<?'
        fields.append(args['cursor'])
    limit=args.get('limit',10)
    rows=db.execute(query+' ORDER BY j.rowid DESC LIMIT ?',fields+[limit+1]).fetchall()
    def view(row):
        if json.loads(row['payload'])['bridge']!=binding or not dispatch.intact(db,row['id']):
            raise PermissionError
        phase=db.execute("""SELECT CASE WHEN phase IN ('APPROVED','WAITING') AND expires<=?
                           THEN 'EXPIRED' ELSE phase END FROM gates WHERE job=?""",(time.time(),row['id'])).fetchone()
        return dict(asdict(dispatch.ReceiptView.project(row,phase and phase[0])),operation=row['operation'])
    if 'id' in args:
        return view(rows[0]) if rows else dict(status='NOT_FOUND')
    return dict(items=[view(r) for r in rows[:limit]],cursor=rows[limit-1]['pos'] if len(rows)>limit else None)


def http(handler,authority,ledger,insert):
    handler.close_connection=True
    try:
        headers=handler.headers
        size=int(headers['Content-Length'])
        if (headers.get('Host')!=authority or 'Origin' in headers or 'Transfer-Encoding' in headers
                or not 0<size<=32768 or not sources._admin()):
            raise PermissionError
        handler.connection.settimeout(5)
        raw=handler.rfile.read(size)
        key,nonce,payload=json.loads(raw)
        if not re.fullmatch('[0-9a-f]{48}',nonce):
            raise ValueError
        with ledger() as db:
            db.execute('BEGIN IMMEDIATE')
            g=scope(db,key)
            state=read(db,key)
            if (state.get('active',{}).get('session')!=g['session'] or
                    not hmac.compare_digest(headers.get('X-Dock',''),wire.sign(g['key'],b'client',raw))):
                raise PermissionError
            if payload is None:
                challenge=secrets.token_hex(24)
                handler.challenge=(key,g['session'],challenge)
                result=dict(ready=True,challenge=challenge)
            else:
                expected=getattr(handler,'challenge',None)
                handler.challenge=None
                if expected!=(key,g['session'],nonce):
                    raise PermissionError
                name,args=payload
                result=execute(db,key,g,name,args,insert)
                if name=='dock_capabilities':
                    state.update(checked=sources._utc(time.time()),status='MCP 已驗證 · 宿主版本未驗')
                    db.execute('UPDATE plugin_config SET data=? WHERE id=?',(json.dumps(state),key))
    except (ValueError,PermissionError,KeyError,OSError,TypeError,RecursionError):
        return handler.send_error(403)
    data=json.dumps(result).encode()
    handler.protocol_version='HTTP/1.1'
    handler.send_response(200)
    handler.send_header('Content-Type','application/json')
    handler.send_header('Content-Length',str(len(data)))
    handler.send_header('X-Dock',wire.sign(g['key'],nonce.encode(),data))
    handler.send_header('Connection','keep-alive' if payload is None else 'close')
    handler.end_headers()
    handler.wfile.write(data)


if __name__=='__main__':
    import argparse
    import hub
    parser=argparse.ArgumentParser()
    parser.add_argument('key',choices=wire.HOSTS)
    for field in ('workspace','base','conversation'):
        parser.add_argument(field)
    with hub.ledger() as db:
        try:
            bind(db,**vars(parser.parse_args()))
        except FileExistsError:
            parser.error('已有授權，請先在主機撤銷，原授權未變更。')

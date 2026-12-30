"""Paseo 0.23 離線接線。只由主機傳入已批准的操作，沒有通用命令或聊天入口。"""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess

_VERSION = '0.23.0'
_BINARY = '/Applications/Paseo.app/Contents/Resources/bin/paseo'
_UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
_PROMPT = 'MnemeDock offline receipt check'
_REPLY = 'OFFLINE_NO_MODEL'
_ERRORS = (ValueError, OSError, subprocess.SubprocessError, RecursionError, TypeError, KeyError)


def _require(condition):
    if not condition:
        raise ValueError('Unverified local QA endpoint or operation')


def lookup_args(operation):
    """沿用 C2 OpenCode 工作者的固定查詢，拒絕任意 selector。"""
    _require(isinstance(operation,str) and re.fullmatch('[0-9a-f]{32}',operation))
    return ['ls','--all','--global','--json','--label','mneme_operation='+operation]


def matched_session(rows,operation):
    """沿用 C2 DSH 的唯一匹配契約。任何格式錯誤或歧義皆不採信。"""
    if not isinstance(rows,list) or len(rows)>1000:
        return None
    if not isinstance(operation,str) or not re.fullmatch('[0-9a-f]{32}',operation):
        return None
    found = None
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('labels'),dict):
            return None
        uid = row.get('id')
        if not isinstance(uid,str) or not _UUID.fullmatch(uid):
            return None
        if row['labels'].get('mneme_operation') == operation:
            if found:
                return None
            found = uid
    return found


@dataclass(frozen=True)
class Task:
    job: str
    operation: str
    workspace: str
    provider: str = 'qa'
    model: str = 'qa-1'

    def __post_init__(self):
        lookup_args(self.operation)
        _require(isinstance(self.job,str) and re.fullmatch('[0-9a-f]{64}',self.job))
        _require(isinstance(self.workspace,str) and re.fullmatch('wks_[0-9a-f]{16}',self.workspace))
        _require((self.provider,self.model)==('qa','qa-1'))


# 固定 ACP 測試程序。無模型、工具或網路，僅記錄 prompt 次數。
_ACP = """
import json,sys,uuid
for raw in sys.stdin:
    req=json.loads(raw)
    if 'id' not in req:
        continue
    method=req.get('method')
    result={}
    if method=='initialize':
        result={'protocolVersion':1,'agentCapabilities':{},'agentInfo':{'name':'qa','version':'1'}}
    elif method=='session/new':
        result={'sessionId':str(uuid.uuid4()),'models':{'availableModels':[
            {'modelId':'qa-1','name':'qa-1'}],'currentModelId':'qa-1'}}
    elif method=='session/prompt':
        with open(sys.argv[1],'a') as calls:
            print('prompt',file=calls)
        update={'sessionUpdate':'agent_message_chunk','content':{'type':'text','text':'OFFLINE_NO_MODEL'}}
        print(json.dumps({'jsonrpc':'2.0','method':'session/update','params':{
            'sessionId':req['params']['sessionId'],'update':update}}),flush=True)
        result={'stopReason':'end_turn'}
    print(json.dumps({'jsonrpc':'2.0','id':req['id'],'result':result}),flush=True)
"""


def _qa_config(root):
    command = ['/usr/bin/python3','-I','-c',_ACP,str(root/'calls')]
    return dict(version=1, pluginsEnabled=False, features=dict(voiceMode=dict(enabled=False)),
                daemon=dict(listen=str(root/'d.sock'),relay=dict(enabled=False),
                            mcp=dict(enabled=False,injectIntoAgents=False),mcpServer=dict(enabled=False)),
                agents=dict(providers=dict(qa={'label':'QA','extends':'acp','enabled':True,
                                               'command':command})))


# 0.23 在 Unix socket 以外仍會 bind 一個 loopback agent endpoint。
# 只准本機監聽，封鎖對外 TCP/UDP 和其他 Unix socket，包含原有 daemon。
_PROFILE = """
(version 1)
(allow default)
(deny network*)
(allow network* (local unix-socket (subpath (param "ROOT"))))
(allow network* (remote unix-socket (subpath (param "ROOT"))))
(allow network-bind network-inbound (local ip "localhost:*"))
(deny file-read* file-write* (subpath "/Users"))
"""


def _invoke(home, *args):
    root = home.parent.parent
    _require(re.fullmatch('/private/tmp/mnp-[a-z0-9_]+',str(root)))
    _require(home == root/'home/paseo')
    for path in (root,root/'home',home,root/'studio',root/'tmp'):
        stat = path.lstat()
        _require(path.is_dir() and not path.is_symlink() and stat.st_uid==os.getuid()
                 and stat.st_mode & 0o077 == 0)
    config = home/'config.json'
    _require(not config.is_symlink() and config.stat().st_size<16000
             and json.loads(config.read_bytes())==_qa_config(root))
    env = dict(HOME=str(home.parent),PASEO_HOME=str(home),TMPDIR=str(root/'tmp'),
               PATH='/usr/bin:/bin:/usr/sbin:/sbin',LANG='en_US.UTF-8',SHELL='/bin/sh',CI='1')
    argv = ['/usr/bin/sandbox-exec','-D','ROOT='+str(root),'-p',_PROFILE,_BINARY,*args]
    if args != ('--version',):
        argv += ['--home',str(home)]
    proc = subprocess.run(argv, cwd=root/'studio', env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20, check=False)
    _require(proc.returncode==0 and len(proc.stdout)<=1024*1024)
    return json.loads(proc.stdout) if '--json' in args else proc.stdout.decode().strip()


def _result(task,status,reason,agent=None,phase=None,evidence=False):
    if type(task) is not Task:
        return dict(status=status,reason=reason,agent_id=None,phase=None,evidence=False)
    return dict(status=status,reason=reason,agent_id=agent,phase=phase,evidence=evidence,
                workspace=task.workspace,provider=task.provider,model=task.model)


@dataclass(frozen=True)
class Paseo:
    """home、server_id、cwd 來自主機選定的隔離執行環境，絕不取自 HTTP 參數。"""
    home: Path
    server_id: str
    cwd: Path

    def __post_init__(self):
        object.__setattr__(self,'home',Path(self.home))
        object.__setattr__(self,'cwd',Path(self.cwd))
        _require(self.cwd == self.home.parent.parent/'studio')
        _require(isinstance(self.server_id,str) and re.fullmatch('srv_[A-Za-z0-9_-]{12}',self.server_id))

    def _cli(self,*args):
        return _invoke(self.home,*args)

    def _check(self,task):
        _require(type(task) is Task)
        task.__post_init__()
        sock = self.cwd.parent/'d.sock'
        _require(not sock.is_symlink() and sock.is_socket() and sock.stat().st_uid==os.getuid())
        _require(self._cli('--version')==_VERSION)
        state = self._cli('daemon','status','--json')
        expected = dict(home=str(self.home),serverId=self.server_id,daemonVersion=_VERSION,
                        localDaemon='running',connectedDaemon='reachable',desktopManaged=False,
                        listen=str(sock),configuredListen=str(sock),extraListeners=[])
        _require(isinstance(state,dict) and all(state.get(k)==v for k,v in expected.items()))
        _require(state['relay']['enabled'] is False and state['relay']['state']=='off')
        _require(state['tailscale']['mainIsSocket'] is True and state['tailscale']['ip'] is None)
        _require(any(row['provider']==task.provider and row['available'] is True
                     for row in state['providers']))
        spaces = self._cli('workspace','ls','--json')
        _require(isinstance(spaces,list) and len(spaces)==1 and spaces[0]['workspaceId']==task.workspace
                 and spaces[0]['cwd']==str(self.cwd) and spaces[0]['isolation']=='local')

    def dispatch(self,task,claim):
        """claim(task) 需原子核對已有批准並永久消耗，提交後才回傳 True。任何中斷都不補送。"""
        try:
            self._check(task)
            rows = self._cli(*lookup_args(task.operation))
        except _ERRORS:
            return _result(task,'BLOCKED','PREFLIGHT')
        if rows != []:
            return self.readback(task)
        if not callable(claim) or claim(task) is not True:
            return _result(task,'BLOCKED','NO_CLAIM')
        try:
            # Hub 交易在 CLI 之外。若授權消耗期間執行環境改變，不要改派或補送。
            self._check(task)
            agent = self._cli('run','--workspace',task.workspace,'--provider',task.provider,
                              '--model',task.model,'--no-wait','-q','--label','dock_job='+task.job,
                              '--label','mneme_operation='+task.operation,'--title','dock-'+task.job[:12],
                              _PROMPT)
            _require(isinstance(agent,str) and _UUID.fullmatch(agent))
        except _ERRORS:
            return _result(task,'UNKNOWN','CHECK_LABEL')
        return self.readback(task,agent)

    def readback(self,task,agent_id=None):
        """查詢不能進入 dispatch。idle 只描述 Paseo，回執驗收仍由 Hub 判斷。"""
        try:
            self._check(task)
            rows = self._cli(*lookup_args(task.operation))
            agent = matched_session(rows,task.operation)
            _require(agent and len(rows)==1 and (agent_id is None or agent_id==agent))
            row = rows[0]
            _require(row['labels']['dock_job']==task.job and row['workspaceId']==task.workspace
                     and row['provider']==task.provider+'/'+task.model and row['cwd']==str(self.cwd))
            info = self._cli('inspect',agent,'--json')
            _require(info['Id']==agent and info['Provider']==task.provider and info['Model']==task.model
                     and info['Cwd']==str(self.cwd))
            phase = info['Status']
            _require(phase in ('idle','running','initializing','error','waiting'))
            proof = False
            if phase=='idle':
                logs = self._cli('logs',agent,'--tail','3','--json')
                proof = logs['agentId']==agent and [(x['type'],x['text']) for x in logs['items']]==[
                    ('user_message',_PROMPT),('assistant_message',_REPLY)]
            return _result(task,'OBSERVED','SYNTHETIC' if proof else 'STATE_ONLY',agent,phase,proof)
        except _ERRORS:
            return _result(task,'UNKNOWN','UNVERIFIED')


def envelope(bridge,task):
    """Only the isolated diagnostic provider is implemented. No external model."""
    return dict(adapter='paseo', version=_VERSION, job=task.job, operation=task.operation,
                workspace=task.workspace, server=bridge.server_id, model=task.model,
                provider=task.provider, budget=0, scope='offline ACP diagnostic')


def _matches(db,bridge,task,payload):
    expected=dict(workspace=task.workspace,server=bridge.server_id,
                  provider=task.provider,model=task.model)
    return (payload.get('worker')=='paseo' and payload.get('operation')==task.operation
            and payload.get('goal')=='offline ACP diagnostic'
            and payload.get('diagnostic')==expected
            and db.execute('SELECT 1 FROM job_links WHERE job=? AND operation=? AND conversation=?',
                           (task.job,task.operation,payload.get('conversation'))).fetchone() is not None)


def _enabled(db):
    import operator_probe
    return os.getenv('DOCK_READ_ONLY')!='yes' and operator_probe.enabled(db,'paseo')


def request_diagnostic(ledger,bridge,task):
    """主機離線驗收專用。只申請，批准與消耗仍走 Hub 原交易。"""
    import dispatch
    with ledger() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute("SELECT payload FROM jobs WHERE id=? AND state='DRAFT' AND receipt IS NULL",
                       (task.job,)).fetchone()
        if not (row and _enabled(db) and dispatch.intact(db,task.job)
                and _matches(db,bridge,task,json.loads(row[0]))):
            return False
        db.execute("UPDATE jobs SET state='REQUESTED' WHERE id=?",(task.job,))
        dispatch.record(db,task.job,'REQUESTED')
        return True


def execute(ledger,bridge,task,ticket,*,read_only=False):
    """Host-only. Readback cannot consume approval; UNKNOWN never enables replay."""
    import dispatch
    spec=envelope(bridge,task)
    with ledger() as db:
        job=db.execute('SELECT payload,state,receipt FROM jobs WHERE id=?',(task.job,)).fetchone()
        if not job or not dispatch.intact(db,task.job):
            return _result(task,'BLOCKED','JOB')
        payload=json.loads(job[0])
        if not _matches(db,bridge,task,payload):
            return _result(task,'BLOCKED','SCOPE')
        if job[1]=='TURN_ENDED':
            return json.loads(job[2])
        if job[1]=='UNKNOWN_EXTERNAL_STATE':
            read_only=True
        elif job[1]!='REQUESTED' or read_only:
            return _result(task,'BLOCKED','NO_CLAIM')

    def claim(candidate):
        if candidate!=task:
            return False
        with ledger() as db:
            if not dispatch.consume(db,task.job,ticket,spec):
                return False
            # 在相同寫入交易內核對停用狀態，拒絕時不留下已消耗的批准。
            if not _enabled(db):
                db.rollback()
                return False
            return True

    observed=bridge.readback(task) if read_only else bridge.dispatch(task,claim)
    if observed.get('evidence') and observed.get('reason')=='SYNTHETIC':
        marker=json.dumps({'adapter':'direct'})
        receipt=dict(observed,adapter='paseo',operation=task.operation,synthetic=True)
        with ledger() as db:
            changed=db.execute("""UPDATE jobs SET state='TURN_ENDED',receipt=?
                WHERE id=? AND state='UNKNOWN_EXTERNAL_STATE' AND receipt=?
                  AND EXISTS(SELECT 1 FROM gates WHERE job=? AND ticket=? AND phase='CONSUMED')""",
                (json.dumps(receipt),task.job,marker,task.job,ticket))
            if changed.rowcount==1:
                dispatch.record(db,task.job,'TURN_ENDED')
                return receipt
        return _result(task,'UNKNOWN','CHECK_LABEL')
    return observed

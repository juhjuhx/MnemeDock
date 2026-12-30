"""macOS 本機驗收。建立專用暫存 HOME，結束時只停止該 HOME 的 Paseo。"""
from contextlib import contextmanager
import json
from pathlib import Path
import secrets
import sys
import tempfile
import time
from types import SimpleNamespace

if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from operator_paseo import Paseo, Task, _invoke, _qa_config, _VERSION


def check(value,step):
    if not value:
        raise RuntimeError('Paseo QA failed: '+step)


@contextmanager
def isolated():
    check(sys.platform=='darwin','requires macOS with Paseo 0.23.0')
    with tempfile.TemporaryDirectory(prefix='mnp-',dir='/private/tmp') as directory:
        root = Path(directory)
        home = root/'home/paseo'
        cwd = root/'studio'
        for path in (home.parent,home,cwd,root/'tmp'):
            path.mkdir(mode=0o700)
        (home/'config.json').write_text(json.dumps(_qa_config(root)))
        counts = root/'calls'

        def calls():
            return len(counts.read_text().splitlines()) if counts.exists() else 0

        def cli(*args):
            return _invoke(home,*args)

        check(cli('--version')==_VERSION,'version')
        try:
            cli('daemon','start','--timeout','12')
            state = cli('daemon','status','--json')
            bridge = Paseo(home,state['serverId'],cwd)
            result = cli('workspace','create','--isolation','local','--path',str(cwd),'--json')
            workspace = result['workspaceId']
            check(cli('provider','models','qa','--json')[0]['id']=='qa-1','offline provider')
            bridge._check(Task('0'*64,'0'*32,workspace))
            check(calls()==0,'provider setup')
            yield SimpleNamespace(home=home,server_id=bridge.server_id,cwd=cwd,workspace=workspace,
                                  bridge=bridge,calls=calls)
        finally:
            if (root/'d.sock').is_socket():
                cli('daemon','stop')
            check(not (root/'d.sock').exists(),'shutdown')


def verify():
    import os
    from unittest.mock import patch
    import continuity, dispatch, hub
    from operator_paseo import execute, envelope, request_diagnostic
    with isolated() as qa, patch.dict(os.environ,DOCK_HOME=str(qa.cwd.parent/'hub')):
        operation=secrets.token_hex(16)
        with hub.ledger() as db:
            cid=continuity.create(db,'Paseo QA',secrets.token_hex(16))
            row=hub._insert_draft(db,dict(conversation=cid, operation=operation,worker='paseo',
                goal='offline ACP diagnostic',diagnostic=dict(workspace=qa.workspace,
                server=qa.server_id,provider='qa',model='qa-1')))
        task=Task(row['id'],operation,qa.workspace)
        check(request_diagnostic(hub.ledger,qa.bridge,task),'host-only request')
        check(not request_diagnostic(hub.ledger,qa.bridge,task),'duplicate request')
        with hub.ledger() as db:
            ticket,code=dispatch.gate(db,task.job,envelope(qa.bridge,task))
        wrong=Paseo(qa.home,'srv_'+'0'*12,qa.cwd)
        check(execute(hub.ledger,wrong,task,ticket)['status']=='BLOCKED','wrong host')
        denied=execute(hub.ledger,qa.bridge,task,ticket)
        before=qa.calls()
        check(denied['reason']=='NO_CLAIM' and before==0,'before approval')
        with hub.ledger() as db:
            check(dispatch.decide(db,task.job,ticket,code)=='APPROVED','synthetic approval')
        result=execute(hub.ledger,qa.bridge,task,ticket)
        until=time.monotonic()+8
        while result['status']=='OBSERVED' and not result['evidence'] and time.monotonic()<until:
            time.sleep(.15)
            result=execute(hub.ledger,qa.bridge,task,ticket,read_only=True)
        approved=qa.calls()
        check(result.get('synthetic') and approved==1,'synthetic receipt')
        check(execute(hub.ledger,qa.bridge,task,ticket)==result,'duplicate')
        repeated=qa.calls()
        reopened=Paseo(qa.home,qa.server_id,qa.cwd)
        proof=reopened.readback(task,result['agent_id'])
        check(proof['evidence'] and proof['agent_id']==result['agent_id'],'same session')
        check(execute(hub.ledger,reopened,task,ticket,read_only=True)==result,'Hub reconnect')
        with hub.ledger() as db:
            job=dispatch.inspect(db,task.job)['job']
            check(job['state']=='TURN_ENDED' and json.loads(job['receipt'])==result,'Hub receipt')
            check(db.execute('SELECT count(*) FROM jobs').fetchone()[0]==1,'unique job')
        recovered=qa.calls()
        check(approved==repeated==recovered,'extra invocation')
        print(json.dumps(dict(version=_VERSION,conversation=cid,job=task.job,**result,
                              approved_calls=approved-before,duplicate_calls=repeated-approved,
                              reconnect_calls=recovered-repeated,before_approval_calls=before,
                              real_model_calls=0)))
    print('QA daemon stopped, temporary HOME removed')


if __name__=='__main__':
    verify()

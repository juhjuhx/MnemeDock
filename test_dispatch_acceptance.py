"""R7 offline acceptance. Never resolve the real OpenCode executable."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import subprocess
import tempfile
import threading
import shutil
import unittest
from unittest.mock import patch
import dispatch
import hub


class Acceptance(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root=Path(root.name)
        env=patch.dict(os.environ,DOCK_HOME=str(self.root/'home'),DOCK_AGENT='opencode',
                       DOCK_PROVIDER='magpie',MAGPIE_BUILD_MODEL='fixture')
        env.start()
        self.addCleanup(env.stop)
        self.job=hub.prepare('a/b','a'*40,'fixture')['id']
        hub.request_work(self.job)

    def test_execution_view_is_bounded_and_never_authorizes_replay(self):
        import json
        with hub.ledger() as db:
            dispatch.gate(db,self.job,{})
            self.assertEqual(dispatch.inspect(db,self.job)['execution']['phase'],'WAITING')
            for state,receipt in [
                ('TURN_ENDED',dict(exit_code=0,duration_s=1.25,argv=['private'],retry_allowed=True)),
                ('UNKNOWN_EXTERNAL_STATE',dict(exit_code=True,duration_s=-1,retry_allowed=True)),
                ('NEW_STATE',dict(exit_code='0',duration_s=float('inf'))),
            ]:
                db.execute("UPDATE jobs SET state=?,receipt=? WHERE id=?",(state,json.dumps(receipt),self.job))
                view=dispatch.inspect(db,self.job)['execution']
                ended=state=='TURN_ENDED'
                self.assertEqual(view,dict(job_id=self.job,worker='opencode',
                    phase=state if ended else 'UNKNOWN_EXTERNAL_STATE',
                    exit_code=0 if ended else None,duration_s=1.25 if ended else None))
                self.assertEqual(dispatch.inspect(db,self.job)['execution'],view)
            db.execute("UPDATE jobs SET receipt='invalid' WHERE id=?",(self.job,))
            self.assertIsNone(dispatch.inspect(db,self.job)['execution']['exit_code'])

    def test_direct_request_preserves_cli_and_rejects_unknown_routes(self):
        request=dispatch.DirectRequest('opencode','magpie','group/build:v2','prompt')
        self.assertEqual(request.argv(),['opencode','run','--model','magpie/group/build:v2','prompt'])
        self.assertEqual(dispatch.DirectRequest('codex','','m','x').argv(),
                         ['codex','exec','--sandbox','workspace-write','--model','m','x'])
        for agent,provider,model in [('other','magpie','m'),('opencode','bad/name','m'),
                                     ('codex','','--flag'),('opencode','magpie','')]:
            with self.assertRaises(ValueError):
                dispatch.DirectRequest(agent,provider,model,'x').argv()

    def test_no_inferred_adapter_or_permission(self):
        for name in ('paseo','devin','mira','orca','other'):
            self.assertFalse(any(dispatch.direct_capabilities(name).values()))
            with self.assertRaises(ValueError):
                dispatch.DirectRequest(name,'magpie','example','test').argv()
        for name in ('opencode','codex'):
            self.assertEqual([op for op,yes in dispatch.direct_capabilities(name).items() if yes],['launch'])

    def test_route_change_before_confirmation_requires_new_review(self):
        def change(_):
            os.environ['DOCK_PROVIDER']='other'
            return self.job
        with patch('builtins.input',side_effect=change),patch.object(hub,'workspace',return_value='dock/test'), \
             patch.object(hub.subprocess,'run') as run:
            with self.assertRaisesRegex(ValueError,'route changed'):
                hub.launch(self.job,direct=True,queued=True)
            run.assert_not_called()
        self.assertEqual(hub.preview(self.job)['state'],'REQUESTED')

    def test_builder_choice_only_requests_an_allowed_worker(self):
        import json
        os.environ['DOCK_DRAFT_WORKERS']=''
        with self.assertRaises(ValueError):
            hub.prepare('a/b','a'*40,'fixture',worker='codex')
        os.environ.update(DOCK_DRAFT_WORKERS='codex,unknown',MAGPIE_BUILD_MODEL='demo:free')
        options=hub.builder_options()
        self.assertEqual([x['worker'] for x in options],['opencode','codex'])
        self.assertTrue(all(x['requires_approval'] for x in options))
        self.assertEqual([x['budget'] for x in options],['provider_free_label','unknown'])
        self.assertEqual([x['configured'] for x in options],[True,False])
        self.assertNotIn('demo',json.dumps(options))
        with self.assertRaises(ValueError):
            hub.prepare('a/b','a'*40,'fixture',worker='unknown')
        choice=hub.prepare('a/b','a'*40,'fixture',worker='codex')
        self.assertEqual(choice['state'],'DRAFT')
        self.assertEqual(json.loads(choice['payload'])['worker'],'codex')
        with patch.object(hub.subprocess,'run') as run:
            with self.assertRaisesRegex(ValueError,'Worker changed'):
                hub.launch(choice['id'],direct=True)
            run.assert_not_called()
        self.assertEqual(hub.preview(choice['id'])['state'],'DRAFT')

    def test_concurrent_approval(self):
        with hub.ledger() as db:
            ticket,code=dispatch.gate(db,self.job,{})
        barrier=threading.Barrier(2)
        def decide(_):
            barrier.wait(timeout=5)
            with hub.ledger() as db:
                return dispatch.decide(db,self.job,ticket,code)
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(decide,range(2))),['APPROVED','STALE'])
        self.assertFalse(hub.reserve(self.job,True,'REQUESTED'))

    def test_lockout(self):
        with hub.ledger() as db:
            ticket,code=dispatch.gate(db,self.job,{})
        for i in range(3):
            with hub.ledger() as db:
                self.assertEqual(dispatch.decide(db,self.job,ticket,'wrong'),'BAD_CODE')
        with hub.ledger() as db:
            self.assertEqual(dispatch.decide(db,self.job,ticket,code),'STALE')

    def test_drift(self):
        def approve(_):
            with hub.ledger() as db:
                ticket=dispatch.inspect(db,self.job)['ticket']
                dispatch.decide(db,self.job,ticket,'123')
        with patch('dispatch.secrets.token_hex',side_effect=['t','123']),patch('dispatch.time.sleep',side_effect=approve):
            self.assertFalse(dispatch.wait(hub.ledger,self.job,{},lambda:False))
        self.assertEqual(hub.preview(self.job)['state'],'REQUESTED')

    def test_timeout(self):
        with patch('hub.workspace',return_value='dock/x'),patch('builtins.input',return_value=self.job),patch('hub.subprocess.run',side_effect=subprocess.TimeoutExpired('fixture',1)) as run:
            with self.assertRaises(subprocess.TimeoutExpired):
                hub.launch(self.job,direct=True,queued=True)
            with self.assertRaises(ValueError):
                hub.launch(self.job,direct=True,queued=True)
            run.assert_called_once()
        self.assertEqual(hub.preview(self.job)['state'],'UNKNOWN_EXTERNAL_STATE')

    @unittest.skipUnless(os.name=='posix','POSIX shell fixture')
    def test_subprocess(self):
        repo=self.root/'test'
        repo.mkdir()
        self.addCleanup(os.chdir,Path.cwd())
        os.chdir(repo)
        def git(*args):
            return subprocess.check_output(['git',*args],text=True,stderr=subprocess.PIPE).strip()
        git('init','-b','dock/test')
        git('remote','add','origin','https://github.com/a/b')
        Path('text').write_text('old\n')
        git('add','text')
        git('-c','user.name=fixture','-c','user.email=test@example.invalid','-c','commit.gpgsign=false','commit','-m','fixture')
        base=git('rev-parse','HEAD')
        exe=self.root/'opencode'
        exe.write_text("""#!/bin/sh
set -eu
test "$1" = run
test "$3" = magpie/fixture
echo changed >>text
echo private >untracked
""")
        exe.chmod(0o700)
        with patch.dict(os.environ,PATH=str(self.root)+os.pathsep+os.environ['PATH']):
            self.assertEqual(shutil.which('opencode'),str(exe))
            for share in (False,True):
                Path('text').write_text('old\n')
                Path('untracked').unlink(missing_ok=True)
                key=hub.prepare('a/b',base,'test '+str(share))['id']
                with patch('builtins.input',return_value=key):
                    hub.launch(key,direct=True,share_patch=share)
                self.assertEqual(hub.preview(key)['state'],'TURN_ENDED')
                with hub.ledger() as db:
                    result=dispatch.inspect(db,key)['patch']
                if share:
                    self.assertIn('changed',result['diff'])
                    self.assertIn('untracked',result['extra'])
                    self.assertNotIn('private',str(result))
                else:
                    self.assertIsNone(result)

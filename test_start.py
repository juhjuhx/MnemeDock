import os
import tempfile
import unittest
from unittest.mock import patch
import hub
import launch


class Start(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,DOCK_HOME=tmp.name,MAGPIE_MODEL='m',MAGPIE_BUILD_MODEL='build',
                       DOCK_PROVIDER='magpie',DOCK_AGENT='opencode')
        env.start()
        self.addCleanup(env.stop)
        self.key=hub.prepare('a/b','a'*40,'docs')['id']

    def test_first_start_then_restart(self):
        with patch('launch.probe',return_value=('offline',None,None)),patch('sys.argv',['launch.py']), patch('builtins.input',return_value='') as ask,patch('hub.serve') as serve:
            launch.main()
            ask.reset_mock()
            launch.main()
            ask.assert_not_called()
            self.assertEqual(serve.call_count,2)

    def test_gateway_swap(self):
        with patch('hub.chat',return_value={'answer':'reply'}) as service:
            hub.ask('t','1'*32,'secret')
            os.environ['DOCK_API_BASE']='https://example.org/v1'
            hub.ask('t','2'*32,'new')
            self.assertEqual(len(service.call_args.args[0]),1)

    def test_withdraw(self):
        hub.request_work(self.key)
        hub.request_work(self.key,True)
        self.assertFalse(hub.reserve(self.key,True,'REQUESTED'))

    def test_queued_execution(self):
        key=self.key
        with patch('hub.workspace',return_value='dock/test'),patch('builtins.input',return_value=key),patch('hub.subprocess.run') as proc,patch('hub.run',return_value='1 file changed'):
            hub.request_work(key)
            proc.return_value.returncode=0
            hub.launch(key,True,True)
            self.assertEqual(proc.call_args.args[0][:4],['opencode','run','--model','magpie/build'])
            self.assertEqual(hub.preview(key)['receipt']['tracked_diff'],'1 file changed')
            with self.assertRaises(ValueError):
                hub.launch(key,True,True)
            proc.assert_called_once()


class WindowsShortcutTests(unittest.TestCase):
    def test_both_interpreters_keep_the_mode(self):
        from pathlib import Path
        for mode in ('setup','work'):
            code=Path(__file__).with_name(mode.title()+'.cmd').read_text()
            self.assertIn(f'(python -X utf8 launch.py --{mode}) else (py -3 -X utf8 launch.py --{mode})',code)

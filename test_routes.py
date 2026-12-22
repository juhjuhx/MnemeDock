import os
import tempfile
import unittest
from unittest.mock import patch
import hub


class Routes(unittest.TestCase):
    def setUp(self):
        home=tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        env=patch.dict(os.environ, DOCK_HOME=home.name, MAGPIE_MODEL='group/chat',
                       MAGPIE_REVIEW_MODEL='group/review', MAGPIE_BUILD_MODEL='group/build')
        env.start()
        self.addCleanup(env.stop)

    def test_route_separation(self):
        self.assertEqual(hub.routes(),dict(chat='group/chat',review='group/review',build='group/build'))
        with patch.dict(os.environ,MAGPIE_REVIEW_MODEL=''):
            self.assertIsNone(hub.routes()['review'])

    def test_review_route(self):
        data=dict(head='b',base='a',files=[dict(patch='ok')],status='EVIDENCE_ONLY')
        with patch.dict(os.environ,DOCK_ALLOW_REVIEW='yes',DOCK_REPO='a/b'),patch('hub.review',return_value=data),patch('hub.chat',return_value={'answer':'ok'}) as call:
            result=hub.assess('a/b',1,'b',hub.snapshot(data))
            self.assertTrue(result['advisory'])
            self.assertEqual(call.call_args.kwargs,dict(route='review'))

    def test_direct(self):
        sha='b'*40
        key=hub.prepare('a/b',sha,'fix docs')['id']
        answers=['https://github.com/a/b.git',sha,'','dock/test']
        with patch('builtins.input',return_value=key),patch('hub.run',side_effect=answers*4),patch('hub.subprocess.run') as proc:
            proc.return_value.returncode=0
            hub.launch(key,direct=True)
            with self.assertRaises(ValueError):
                hub.launch(key,direct=True)
            proc.assert_called_once()
            self.assertEqual(proc.call_args.args[0][:4],['opencode','run','--model','magpie/group/build'])
            self.assertEqual(hub.prepare('a/b',sha,'fix docs')['state'],'TURN_ENDED')
            with self.assertRaises(ValueError):
                hub.report(key,'a'*8+'-1111-1111-1111-'+'0'*12)

    def test_drift(self):
        sha='a'*40
        key=hub.prepare('a/b',sha,'docs')['id']
        with patch('builtins.input',return_value=key),patch('hub.run',side_effect=['https://github.com/a/b',sha,'','dock/test','https://github.com/a/b','b'*40]),patch('hub.subprocess.run') as proc:
            with self.assertRaises(ValueError):
                hub.launch(key,direct=True)
            proc.assert_not_called()
            self.assertEqual(hub.prepare('a/b',sha,'docs')['state'],'DRAFT')

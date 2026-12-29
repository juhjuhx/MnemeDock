import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import pickup as p


class Pickup(unittest.TestCase):
    def setUp(self):
        self.files={p.PACK+n:Path('docs/ptc',n).read_bytes() for n in p.DOCS}
        manifest=json.dumps(dict(files={n:hashlib.sha256(self.files[p.PACK+n]).hexdigest() for n in p.DOCS})).encode()
        self.files[p.PACK+'manifest.json']=manifest
        lease=hashlib.sha256(json.dumps([p.REPO.lower(),'mobile-hub',3,'mobile-hub',p.BASE,'dispatch'],separators=(',',':')).encode()).hexdigest()
        task=dict(id='mobile-hub',revision=3,branch=p.BRANCH,head_sha='a'*40,base_sha=p.BASE,
                  state='READY_FOR_AGENT_PICKUP',issue=2,packet_commit='c'*40,lease=lease,
                  manifest_sha256=hashlib.sha256(manifest).hexdigest())
        self.files['.ptc/ledger.json']=json.dumps(dict(repo=p.REPO,tasks=[task])).encode()
        self.pr=dict(state='open',body='PR',base=dict(ref='main',sha=p.BASE),
                     head=dict(ref=p.BRANCH,sha='a'*40,repo=dict(full_name=p.REPO)))
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        git={'origin':'https://github.com/'+p.REPO,'--show-current':p.BRANCH,
             '--porcelain':'','HEAD':'a'*40,'--git-common-dir':tmp.name}
        for stub in [patch('pickup.run',side_effect=lambda *args:git[args[-1]]),
                     patch('pickup.raw',side_effect=lambda ref,path:self.files[path]),
                     patch('pickup.fetch',side_effect=lambda path:json.dumps(self.pr if path=='pulls/1'
                           else dict(state='open',body=lease+' '+task['packet_commit'])))]:
            stub.start()
            self.addCleanup(stub.stop)

    def test_stale(self):
        self.pr['head']['sha']='b'*40
        with self.assertRaises(SystemExit):
            p.verify()

    def test_manifest(self):
        self.files[p.PACK+'PLAN.md']=b'changed'
        with self.assertRaises(SystemExit):
            p.verify()

    def test_one_shot(self):
        with patch('sys.argv',['pickup.py']),patch('builtins.input',side_effect=['magpie/test','START']*2),patch('pickup.subprocess.call',return_value=0) as proc:
            with self.assertRaises(SystemExit) as status:
                p.main()
            self.assertEqual(status.exception.code,0)
            with self.assertRaises(FileExistsError):
                p.main()
            proc.assert_called_once()
            self.assertIn('PR',proc.call_args.args[0][-1])

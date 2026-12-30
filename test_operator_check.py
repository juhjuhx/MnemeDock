"""隔離測試，不連正式服務或執行 CLI。"""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import hub
import operator_check as check
import operator_probe
from operator_proof import validated_session


class Proof(unittest.TestCase):
    def test_only_exact_session(self):
        sid='ses_abcdefgh'
        data=[dict(type=k,sessionID=sid,part=part) for k,part in [
            ('step_start',{}),('text',dict(text='DOCK_ACK')),('step_finish',dict(reason='stop'))]]
        raw=b'\n'.join(json.dumps(x).encode() for x in data)
        self.assertEqual(validated_session(raw,0),sid)
        for bad in (raw+b'\n{}',raw[:-1],raw.replace(b'DOCK_ACK',b'anything'),raw.replace(b'stop',b'length'),
                    raw.replace(b'abcdefgh',b'ijklmnop',1),raw.replace(b'"text":',b'"sessionID":"ses_ijklmnop","text":'),
                    raw.replace(b'"text":',b'"tool":"anything","text":'),b'['*3000,b'\xff',b'x'*524289):
            self.assertIsNone(validated_session(bad,0))
        for code in (False,None,1):
            self.assertIsNone(validated_session(raw,code))


class Isolated(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env=patch.dict(os.environ,DOCK_HOME=folder.name,DOCK_OPERATOR_ADMIN='yes',
                       DOCK_READ_ONLY='no',DOCK_CHECK_MODEL=check.MODEL)
        env.start()
        self.addCleanup(env.stop)
        self.cid='d'*32
        with hub.ledger() as db:
            hub.continuity.create(db,'測試',self.cid)

    def test_select_distinct_origin_no_authorization(self):
        with hub.ledger() as db:
            def select(candidate):
                return operator_probe.handle(db,dict(confirmed=True,action='origin',worker='mira',candidate=candidate),[])
            self.assertEqual(select('mira')['status'],'INVALID')
            for name in ('openmir-io/mira','runmira/mira'):
                row=next(x for x in select(name)['items'] if x['id']=='mira')
                self.assertEqual(row['origin'],name)
                self.assertFalse(row['selectable'])
            with patch.dict(os.environ,DOCK_READ_ONLY='yes'):
                self.assertEqual(select('openmir-io/mira')['status'],'READ_ONLY')

    @patch('operator_check.preflight',return_value='/fixture')
    @patch('operator_check.invoke')
    def test_only_once(self,invoke,preflight):
        for op,status,end in [('a','VERIFIED','TURN_ENDED'),('b','UNKNOWN','UNKNOWN_EXTERNAL_STATE')]:
            invoke.reset_mock()
            invoke.return_value={'status':status}
            key=check.submit(hub,self.cid,op*32)['id']
            self.assertEqual(check.submit(hub,self.cid,op*32)['id'],key)
            with self.assertRaises(ValueError):
                hub.launch(key,direct=True)
            self.assertEqual(check.run_approved(hub,key,lambda *_:False)['state'],'DRAFT')
            invoke.assert_not_called()
            for _ in range(2):
                job=check.run_approved(hub,key,lambda *_:True)
                self.assertEqual(job['state'],end)
            invoke.assert_called_once()
            with self.assertRaises(ValueError):
                hub.repeat_draft(self.cid,key)

    def test_disabled(self):
        with hub.ledger() as db:
            operator_probe.handle(db,dict(action='disable',confirmed=True,worker='opencode'),[])
        with self.assertRaises(ValueError):
            check.submit(hub,self.cid,'c'*32)

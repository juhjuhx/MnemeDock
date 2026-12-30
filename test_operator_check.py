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

    @patch.dict(os.environ, DOCK_OPERATOR_MODELS=check.MODEL)
    @patch('operator_check.preflight',return_value='/fixture')
    @patch('operator_check.invoke')
    def test_model_disabled_during_approval(self,invoke,preflight):
        key=check.submit(hub,self.cid,'e'*32)['id']
        def approve(*args):
            with hub.ledger() as db:
                result=hub.operator_sources.handle(db,dict(action='disable',confirmed=True,
                                                         model=check.MODEL,revision=0))
                self.assertEqual(result['status'],'OK')
            return True
        with self.assertRaises(ValueError):
            check.run_approved(hub,key,approve)
        with self.assertRaises(ValueError):
            check.submit(hub,self.cid,'f'*32)
        invoke.assert_not_called()
        with hub.ledger() as db:
            self.assertEqual(hub.dispatch.inspect(db,key)['job']['state'],'DRAFT')

    def test_disabled(self):
        with hub.ledger() as db:
            operator_probe.handle(db,dict(action='disable',confirmed=True,worker='opencode'),[])
        with self.assertRaises(ValueError):
            check.submit(hub,self.cid,'c'*32)

    def test_paseo_rejects_draft(self):
        import types, operator_paseo
        result=check.submit(hub,self.cid,'a'*32)
        key=result['id']
        with hub.ledger() as db:
            job=hub.dispatch.inspect(db,key)['job']
            self.assertEqual(job['state'],'DRAFT')
            self.assertIsNone(job['receipt'])
            self.assertEqual(json.loads(job['payload'])['diagnostic'],'fixed-ack-v1')
        self.assertFalse(operator_paseo.request_diagnostic(
            hub.ledger,types.SimpleNamespace(server_id='srv_'+'0'*12),
            operator_paseo.Task(key,'a'*32,'wks_'+'0'*16)))
        with self.assertRaises(ValueError):
            hub.request_work(key)
        with hub.ledger() as db:
            self.assertEqual(hub.dispatch.inspect(db,key)['job'],job)


class Relay(unittest.TestCase):
    def test_only_fixed_synthetic_prompt_reaches_gateway_once(self):
        from http.client import HTTPConnection
        from types import SimpleNamespace
        from urllib.parse import urlsplit

        def cli(_argv, **kw):
            config=json.loads(kw['env']['OPENCODE_CONFIG_CONTENT'])
            options=config['provider']['magpie']['options']
            url=urlsplit(options['baseURL'])
            self.assertEqual(url.hostname,'127.0.0.1')
            for code in (200,409):
                conn=HTTPConnection(url.hostname,url.port,timeout=4)
                try:
                    data=json.dumps(dict(model=check.MODEL,stream=True,messages=['private-marker'],tools=['x']))
                    conn.request('POST','/v1/chat/completions',data,{'Authorization':'Bearer '+options['apiKey']})
                    with conn.getresponse() as response:
                        self.assertEqual(response.status,code)
                        response.read()
                finally:
                    conn.close()
            stdout=b'\n'.join(json.dumps(dict(type=k,sessionID='ses_abcdefgh',part=v)).encode()
                        for k,v in [('step_start',{}),('text',dict(text='DOCK_ACK')),('step_finish',dict(reason='stop'))])
            return SimpleNamespace(returncode=0,stdout=stdout)

        with patch('operator_check.http.client.HTTPConnection') as gateway,patch('operator_check.subprocess.run',cli):
            response=gateway.return_value.getresponse.return_value.__enter__.return_value
            response.status=200
            response.__iter__.return_value=[b'data: '+json.dumps(dict(model=check.MODEL)).encode()+b'\n',b'data: [DONE]\n']
            result=check.invoke('/fixture')
            self.assertEqual(result['status'],'VERIFIED')
            gateway.return_value.request.assert_called_once()
            sent=json.loads(gateway.return_value.request.call_args.args[2])
            self.assertEqual(sent['messages'],[dict(role='user',content=check.PROMPT)])
            self.assertNotIn('tools',sent)

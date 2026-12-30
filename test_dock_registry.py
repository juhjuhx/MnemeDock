import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from unittest.mock import patch

import continuity
import dispatch
import dock_registry as registry
import hub
from tools.plugin_pack import build


@unittest.skipUnless(os.name=='posix','POSIX host grant')
class PluginTest(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        env=patch.dict(os.environ,DOCK_HOME=folder.name,DOCK_OPERATOR_ADMIN='yes',
                       DOCK_REPO='example/demo',DOCK_READ_ONLY='no')
        env.start()
        self.addCleanup(env.stop)
        self.server=hub.ThreadingHTTPServer(('127.0.0.1',0),hub.UI)
        self.server.authority='127.0.0.1:'+str(self.server.server_port)
        self.server.key=os.urandom(20)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        with hub.ledger() as db:
            self.cid=continuity.create(db,'fixture','c'*32)
            self.host=registry.registry(db)
            for key in registry.wire.HOSTS:
                registry.bind(db,key,'example/demo','b'*40,self.cid)

    def change(self,key,action,**data):
        with hub.ledger() as db:
            obj=dict(id=key,action=action,peer=self.host,workspace='example/demo',
                     port=None,revision=registry.read(db,key)['revision'])
            obj.update(data)
            return registry.manage(db,obj)['status']

    def call(self,name,**args):
        msg=dict(jsonrpc='2.0',id=1,method='tools/call',params=dict(name='dock_'+name,arguments=args))
        p=subprocess.run([sys.executable,'-I',str(self.path/'dock_bridge.py')],
            input=json.dumps(msg)+'\n',capture_output=True,text=True,timeout=9,check=True,
            env=dict(DOCK_HOME=str(self.root),DOCK_BRIDGE_TEST_PORT=str(self.server.server_port)))
        self.assertFalse(p.stderr)
        out=json.loads(p.stdout)
        return json.loads(out['result']['content'][0]['text']) if 'result' in out else out['error']

    def test_admin_setup_http(self):
        import http.client
        self.server.key=os.urandom(20).hex().encode()
        def send(action,**changes):
            body=dict(op='plugins',action=action,host=self.host,id='orca',peer=self.host,
                      revision=1,workspace='example/demo',confirmed=True,conversation=self.cid,base='a'*40)
            body.update(changes)
            conn=http.client.HTTPConnection(self.server.authority,timeout=4)
            try:
                conn.request('POST','/api',json.dumps(body),{'Origin':'http://'+self.server.authority,
                             'Authorization':self.server.key.decode()})
                res=conn.getresponse()
                return json.load(res) if res.status==200 else dict(status=res.status)
            finally:
                conn.close()
        self.change('orca','revoke')
        for settings in [dict(DOCK_READ_ONLY='yes'),dict(DOCK_OPERATOR_ADMIN='no')]:
            with patch.dict(os.environ,**settings),patch('hub.run') as network:
                self.assertFalse(send('list')['admin'])
                for action in ['verify','bind','probe','apply','restore','revoke','disable']:
                    self.assertEqual(send(action)['status'],'READ_ONLY')
                network.assert_not_called()
        with patch('hub.run',return_value='a'*40) as network:
            self.assertNotEqual(send('verify',workspace='evil/demo')['status'],'OK')
            self.assertEqual(send('verify',host='a'*32)['status'],403)
            self.assertNotEqual(send('verify',revision=0)['status'],'OK')
            network.assert_not_called()
            self.assertEqual(send('verify')['status'],'OK')
            network.assert_called_once()
        path=self.root/'plugin-orca.json'
        with hub.ledger() as db:
            other=continuity.create(db,'fixture','d'*32)
        for extra in [dict(conversation=other),dict(confirmed=False),dict(conversation='5'*32),dict(workspace='evil/demo'),
                      dict(base='f'*40),dict(peer='f'*32),dict(revision=0)]:
            self.assertNotEqual(send('bind',**extra)['status'],'已綁定')
            self.assertFalse(path.exists())
        with patch('dock_registry.time.time',return_value=9999999999):
            self.assertNotEqual(send('bind')['status'],'已綁定')
        self.assertEqual(send('bind')['status'],'已綁定')
        self.assertEqual(path.stat().st_mode&0o777,0o600)
        grant=json.loads(path.read_text())
        self.assertNotIn(grant['key'],str(send('list')))
        self.assertNotEqual(send('bind')['status'],'已綁定')
        self.assertEqual(grant,json.loads(path.read_text()))

    def test_permissions(self):
        self.assertEqual(self.change('orca','probe',peer='a'*32),'主機不符')
        self.assertIn('無連接埠',self.change('orca','probe',port=80))
        self.assertIn('僅允許',self.change('magpie','probe',port=1))
        self.assertIn('先測試',self.change('orca','apply'))
        self.assertIn('不符',self.change('orca','probe',workspace='other/project'))
        with patch.dict(os.environ,DOCK_READ_ONLY='yes'):
            self.assertEqual(self.change('orca','probe'),'READ_ONLY')

    def test_connection_scoped_challenge(self):
        import http.client
        self.change('orca','probe')
        self.change('orca','apply')
        key=registry.wire.grant('orca')['key']
        def request(conn,nonce,payload=None):
            raw=json.dumps(['orca',nonce,payload]).encode()
            conn.request('POST','/bridge/v1',raw,{'X-Dock':registry.wire.sign(key,b'client',raw)})
            response=conn.getresponse()
            data=response.read()
            if response.status==200:
                self.assertEqual(response.getheader('X-Dock'),registry.wire.sign(key,nonce.encode(),data))
                return json.loads(data)
            return response.status
        challenges=[]
        for i in range(2):
            conn=http.client.HTTPConnection(self.server.authority,timeout=4)
            self.addCleanup(conn.close)
            challenge=request(conn,'a'*48)['challenge']
            self.assertRegex(challenge,'^[0-9a-f]{48}$')
            self.assertNotIn(challenge,challenges)
            challenges.append(challenge)
            reply=request(conn,challenges[0],['dock_capabilities',{}])
            self.assertEqual(reply if i else reply['version'],403 if i else 1)

    def test_host_executor(self):
        self.path=self.root/'orca'
        build(self.root)
        with zipfile.ZipFile(self.root/'orca.zip') as z:
            z.extractall(self.path)
        self.change('orca','probe')
        self.change('orca','apply')
        route='fixture:free'
        op='9'*32
        with patch.dict(os.environ,MAGPIE_BUILD_MODEL=route,DOCK_PROVIDER='magpie',DOCK_AGENT='opencode'):
            job=self.call('submit_draft',goal='offline',operation=op)['id']
            with patch.dict(os.environ,MAGPIE_BUILD_MODEL='different'):
                self.assertEqual(self.call('submit_draft',goal='offline',operation=op)['id'],job)
            with self.assertRaises(ValueError):
                hub.launch(job)
            with patch.dict(os.environ,DOCK_BRIDGE_FREE_MODEL=''):
                with self.assertRaises(ValueError):
                    hub.launch(job,direct=True)
            counter=self.root/'count'
            worker=self.root/'opencode'
            worker.write_text('#!/bin/sh\n[ "$PWD" = "$HOME" ] && [ "$2" = "--standalone" ] || exit 9\necho 1 >> "$PATH/count"\n')
            worker.chmod(0o700)
            with patch.dict(os.environ,DOCK_BRIDGE_FREE_MODEL=route,PATH=str(self.root),HOME=str(self.root)), \
                    patch.object(hub,'workspace',return_value='dock/test'),patch.object(hub,'run',return_value=''), \
                    patch('builtins.input',side_effect=['',job,job]),patch('builtins.print'):
                hub.launch(job,direct=True)
                self.assertFalse(counter.exists())
                hub.launch(job,direct=True)
                with self.assertRaises(ValueError):
                    hub.launch(job,direct=True)
            for _ in range(2):
                self.assertEqual(self.call('get_receipt',id=job)['phase'],'TURN_ENDED')
            self.assertEqual(counter.read_text(),'1\n')
            second=self.call('submit_draft',goal='race',operation='8'*32)['id']
            for reason in ('disable_model','revoke'):
                checks=[]
                def verify(_):
                    checks.append(1)
                    if len(checks)==2:
                        if reason=='revoke':
                            self.change('orca','revoke')
                        else:
                            with hub.ledger() as db:
                                state=registry.sources._read(db)
                                state['disabled']=[route]
                                registry.sources._save(db,state)
                    return 'dock/test'
                with patch.dict(os.environ,DOCK_BRIDGE_FREE_MODEL=route,PATH=str(self.root)), \
                        patch.object(hub,'workspace',side_effect=verify), \
                        patch('builtins.input',return_value=second),patch('builtins.print'):
                    with self.assertRaises(ValueError):
                        hub.launch(second,direct=True)
                self.assertEqual(len(checks),2)
                self.assertEqual(hub.preview(second)['state'],'DRAFT')
                self.assertEqual(counter.read_text(),'1\n')

                with hub.ledger() as db:
                    state=registry.sources._read(db)
                    state['disabled']=[]
                    registry.sources._save(db,state)

    def test_archive(self):
        archives=Path(os.environ.get("TEST_ARCHIVES",self.root))
        if archives==self.root:
            build(self.root)
        for key in os.getenv('TEST_PLUGIN',','.join(registry.wire.HOSTS)).split(','):
            self.path=self.root/key
            with zipfile.ZipFile(archives/(key+'.zip')) as z:
                z.extractall(self.path)
            subprocess.run([sys.executable,'-I',str(self.path/'install.py')],check=True)
            self.assertEqual(self.call('capabilities')['code'],-32603)
            options={}
            if key=='magpie':
                options['port']=registry.sources._port()
            with patch.object(registry.sources,'_request',return_value=(200,dict(data=[]))):
                self.assertIn('待套用',self.change(key,'probe',**options))
                self.assertIn('已套用',self.change(key,'apply',**options))
            self.assertEqual(self.call('capabilities')['version'],1)
            op=os.urandom(16).hex()
            draft=self.call('submit_draft',goal='fixture',operation=op)
            self.assertEqual(draft['state'],'DRAFT')
            self.assertEqual(draft,self.call('submit_draft',goal='fixture',operation=op))
            self.assertEqual(self.call('submit_draft',goal='other',operation=op)['status'],'CONFLICT')
            self.assertEqual(len(self.call('list_jobs')['items']),1)
            job=draft['id']
            self.assertEqual(self.call('inspect_job',id=job)['phase'],'DRAFT')
            hub.request_work(job)
            with hub.ledger() as db:
                ticket,code=dispatch.gate(db,job,{})
            calls=[]
            def run():
                with hub.ledger() as db:
                    if dispatch.consume(db,job,ticket,{}):
                        calls.append(job)
            run()
            self.assertEqual(calls,[])
            with hub.ledger() as db:
                dispatch.decide(db,job,ticket,code)
            with patch('dock_registry.time.time',return_value=9999999999):
                self.assertEqual(self.call('get_receipt',id=job)['phase'],'EXPIRED')
            run()
            self.assertEqual(self.call('get_receipt',id=job)['phase'],'UNKNOWN_EXTERNAL_STATE')
            with hub.ledger() as db:
                db.execute("UPDATE jobs SET state='COMPLETED', receipt=? WHERE id=?",
                           (json.dumps(dict(exit_code=0,private='do-not-return')),job))
            for _ in range(2):
                run()
                view=self.call('get_receipt',id=job)
                self.assertEqual(view['exit_code'],0)
                self.assertNotIn('do-not-return',str(view))
            self.assertEqual(calls,[job])
            self.change(key,'disable')
            self.assertIn('code',self.call('capabilities'))
            with patch.object(registry.sources,'_request',return_value=(200,dict(data=[]))):
                self.change(key,'restore')
            self.assertEqual(self.call('capabilities')['version'],1)
            self.change(key,'revoke')
            self.assertIn('code',self.call('capabilities'))
            print(key,'stdio before/approved/duplicate/reconnect = 0/1/0/0')

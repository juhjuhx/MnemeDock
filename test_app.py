"""App pairing and restart tests using a synthetic home and a disposable server."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest

import launch


class AppTest(unittest.TestCase):
    @contextmanager
    def managed(self, folder, port):
        args = [sys.executable, '-IB', 'app/host.py']
        env = dict(PATH=os.environ['PATH'], HOME=str(folder), DOCK_HOME=str(folder),
                   DOCK_TEST_PORT=str(port))
        with subprocess.Popen(args+['start'], env=env, stdout=subprocess.PIPE,
                              text=True) as process:
            try:
                line = process.stdout.readline()
                self.assertIn('Login:',line)
                state,version,instance = launch.probe(folder,port)
                self.assertEqual((state,version),('ours',launch.build_id()))
                status = subprocess.check_output(args+['start'],env=env,text=True)
                self.assertIn(instance,status)
                yield instance,line.split()[-1]
            finally:
                subprocess.run(args+['stop'],env=env,check=True,timeout=10)
                process.wait(timeout=5)

    def test_inbox_records_are_not_studio_projects(self):
        import inbox
        with tempfile.TemporaryDirectory() as tmp:
            with socket.socket() as listener:
                listener.bind(('127.0.0.1',0))
                port=listener.getsockname()[1]
            with self.managed(Path(tmp),port) as (_,key):
                def call(op,**fields):
                    c=HTTPConnection('127.0.0.1',port,timeout=5)
                    try:
                        c.request('POST','/api',json.dumps(dict(op=op,**fields)),
                                  {'Authorization':key,'Origin':f'http://127.0.0.1:{port}'})
                        response=c.getresponse()
                        body=response.read()
                        return json.loads(body) if response.status==200 else response.status
                    finally:
                        c.close()
                item=call('desk',action='capture',id='a'*32,kind='note',
                          title='筆記',body='正文',submit=False)
                self.assertEqual(call('conversations'),[])
                for topic in (inbox.INDEX,' '+inbox.INDEX+' ',inbox.ROOT+item['id']):
                    self.assertEqual(call('studio',topic=topic,body='改寫',version=1),403)
                cid='b'*32
                self.assertEqual(call('create',name=inbox.INDEX,conversation=cid),dict(id=cid))
                self.assertEqual(call('studio',conversation=cid,body='一般企劃',version=0)['body'],'一般企劃')
                self.assertEqual(call('desk',action='list'),[item])
                self.assertEqual(call('conversations'),[dict(id=cid,name=inbox.INDEX)])

    def test_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            with socket.socket() as listener:
                listener.bind(('127.0.0.1',0))
                port = listener.getsockname()[1]
            def request(path, key=None):
                c = HTTPConnection('127.0.0.1',port,timeout=3)
                try:
                    if key:
                        c.request('POST','/api',json.dumps({'op':'models'}),
                                  {'Authorization':key,'Origin':f'http://127.0.0.1:{port}'})
                    else:
                        c.request('GET',path)
                    r = c.getresponse()
                    return r.status,r.read().decode()
                finally:
                    c.close()
            with self.managed(Path(tmp),port) as (instance,key):
                self.assertNotIn('id="key"',request('/app/invalid')[1])
                self.assertIn('id="key"',request('/app/'+instance)[1])
                self.assertIsNone(json.loads(request('',key)[1])['default'])
            with self.managed(Path(tmp),port) as (new,fresh):
                self.assertNotEqual(new,instance)
                self.assertNotIn('id="key"',request('/app/'+instance)[1])
                self.assertEqual(request('',key)[0],403)
                self.assertEqual(request('',fresh)[0],200)

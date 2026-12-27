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

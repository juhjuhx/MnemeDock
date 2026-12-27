"""隔離主機，隨機空埠，不印登入碼，不接正式模型。"""
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import launch


class Daily(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        (self.home/'profile.json').write_text(json.dumps({'DOCK_API_BASE':'http://127.0.0.1:1/v1'}))
        self.env={k:os.environ[k] for k in ('PATH','SYSTEMROOT','TEMP','LANG') if k in os.environ}
        self.env.update(DOCK_HOME=tmp.name,HOME=tmp.name)
        self.entry=[sys.executable,'-B','-c',
                    "import launch;launch.webbrowser.open=lambda url:print('OPEN',url,flush=True);launch.main()"]

    def port(self,p):
        self.env['DOCK_TEST_PORT']=str(p)

    def run_entry(self,*args):
        return subprocess.run(self.entry+list(args),capture_output=True,env=self.env,timeout=8,text=True)

    def start(self):
        proc=subprocess.Popen(self.entry,env=self.env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        self.addCleanup(proc.stderr.close)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(lambda:proc.wait(timeout=3))
        self.addCleanup(lambda:proc.terminate() if proc.poll() is None else None)
        for _ in range(80):
            if proc.poll() is not None:self.fail('啟動失敗')
            if (self.home/'.hub-instance').exists():break
            time.sleep(.05)
        self.assertTrue((self.home/'.hub-instance').exists())
        return proc

    def test_cycle(self):
        with socket.socket() as s:
            s.bind(('127.0.0.1',0))
            port=s.getsockname()[1]
        self.port(port)
        version=launch.build_id()
        for _ in range(2):
            proc=self.start()
            self.assertEqual(launch.probe(self.home,port)[:2],('ours',version))
            result=self.run_entry()
            self.assertEqual(result.returncode,0)
            self.assertIn('OPEN http://127.0.0.1:'+str(port),result.stdout)
            self.assertNotIn('Login:',result.stdout)
            self.assertIsNone(proc.poll())
            self.assertIn(version,self.run_entry('--status').stdout)
            with tempfile.TemporaryDirectory() as other:
                self.env['DOCK_HOME']=other
                self.assertNotEqual(self.run_entry('--stop').returncode,0)
                self.assertIsNone(proc.poll())
                self.env['DOCK_HOME']=str(self.home)
            self.assertEqual(self.run_entry('--stop').returncode,0)
            self.assertEqual(proc.wait(timeout=4),0)
            self.assertEqual(launch.probe(self.home,port)[0],'offline')

    def test_unrelated(self):
        from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
        import threading
        class Other(BaseHTTPRequestHandler):
            def do_GET(self):self.send_error(404)
            def log_message(self,*args):pass
        with ThreadingHTTPServer(('127.0.0.1',0),Other) as srv:
            self.port(srv.server_port)
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            try:
                for args in ([],['--stop']):
                    r=self.run_entry(*args)
                    self.assertNotEqual(r.returncode,0)
                    self.assertNotIn('OPEN',r.stdout)
                    self.assertEqual(launch.probe(self.home,srv.server_port)[0],'occupied')
                self.assertFalse((self.home/'orders.sqlite').exists())
            finally:srv.shutdown()

    def test_route_is_not_generation(self):
        cfg=dict(DOCK_API_BASE='http://127.0.0.1:3425/v1',MAGPIE_MODEL='demo')
        with patch('launch.http.client.HTTPConnection') as conn:
            response=conn.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=b'{"data":[{"id":"demo"}]}'
            self.assertIn('聊天路由已列出',launch.route_status(cfg))
            conn.return_value.request.assert_called_once_with('GET','/v1/models')
            response.status=401
            self.assertIn('需授權',launch.route_status(cfg))
            conn.reset_mock()
            self.assertIn('未探測',launch.route_status({'DOCK_API_BASE':'https://example.invalid'}))
            conn.assert_not_called()

    def test_legacy_launcher_refuses_unexpected_html(self):
        with patch('launch.http.client.HTTPConnection') as conn,patch('launch.webbrowser.open') as opened:
            response=conn.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=b'other'
            with self.assertRaises(SystemExit):
                launch.open_current()
            opened.assert_not_called()

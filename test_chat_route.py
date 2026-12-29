"""以兩個臨時 loopback 埠驗證手動路由檢查與聊天恢復。"""
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

import hub


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body):
        self.send_response(code)
        if code == 302:
            self.send_header('Location', '/forbidden')
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        self.server.reads.append((self.path, self.headers.get('Authorization')))
        if self.path != '/v1/models':
            return self.reply(404, {})
        self.reply(*self.server.catalog)

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.calls.append((self.path, payload['model']))
        if payload['model'] == 'retired':
            return self.reply(404, {'error':'private diagnostic'})
        self.reply(200, {'model':payload['model'], 'choices':[{'message':{'content':'OK'}}]})


class ChatRouteTests(unittest.TestCase):
    def server(self, handler):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, kwargs={'poll_interval':0.02}, daemon=True).start()
        return server

    def setUp(self):
        gateway = self.gateway = self.server(Gateway)
        gateway.calls = []
        gateway.reads = []
        gateway.catalog = (200, {'data':[{'id':'not-approved'}, {'id':'active'}]})
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = 'http://127.0.0.1:%d/v1' % gateway.server_port
        env = patch.dict(os.environ, DOCK_HOME=folder.name, DOCK_API_BASE=self.base,
                         MAGPIE_MODEL='retired', DOCK_MODELS='active,other',
                         DOCK_READ_ONLY='no', MAGPIE_KEY='synthetic')
        env.start()
        self.addCleanup(env.stop)
        self.hub = self.server(hub.UI)
        self.hub.key = b'fixture'
        self.hub.authority = '127.0.0.1:%d' % self.hub.server_port
        self.cid = 'a'*32

    def api(self, op, **args):
        conn = HTTPConnection(*self.hub.server_address, timeout=5)
        try:
            conn.request('POST', '/api', json.dumps(dict(op=op, **args)),
                         {'Authorization':'fixture','Origin':'http://'+self.hub.authority})
            res = conn.getresponse()
            self.assertEqual(res.status, 200)
            body = res.read()
            if res.headers.get_content_type() == 'application/x-ndjson':
                return json.loads(body.splitlines()[-1])['result']
            return json.loads(body)
        finally:
            conn.close()

    def test_explicit_refresh_only(self):
        self.assertEqual(self.api('models')['default'], 'retired')
        self.assertFalse(self.gateway.reads)
        with patch.dict(os.environ, DOCK_READ_ONLY='yes', http_proxy=self.base):
            self.assertEqual(self.api('chat_catalog', url='https://invalid.test'),
                             dict(status='OK', available=['active'], missing=['retired','other']))
        self.assertEqual(self.gateway.reads, [('/v1/models', None)])
        self.assertEqual(self.api('models')['default'], 'retired')
        self.assertEqual(self.gateway.calls, [])

    def test_unavailable_does_not_infer_absence(self):
        for status, rows in [(302, []), (401, []), (200, [None]), (200, [{'id':''}]),
                             (200, 'bad'), (200, [{'id':'x'*2_000_000}])]:
            self.gateway.catalog = (status, {'data':rows})
            self.assertEqual(self.api('chat_catalog'),
                             dict(status='UNAVAILABLE', available=[], missing=[]))
        self.assertEqual(self.gateway.reads, [('/v1/models', None)]*6)
        for base in ('https://external.invalid/v1', self.base+'?x', self.base+'/other'):
            with patch.dict(os.environ, DOCK_API_BASE=base), patch('http.client.HTTPConnection.connect') as connect:
                self.assertEqual(hub.studio.chat_catalog()['status'], 'UNAVAILABLE')
                connect.assert_not_called()

    def test_404_history_and_explicit_retry(self):
        self.api('create', conversation=self.cid, name='診斷')
        first = dict(conversation=self.cid, id='1'*32, question='ping')
        failed = self.api('stream', **first)
        self.assertEqual((failed['status'],failed['reason']), ('UNKNOWN','HTTP 404'))
        self.assertNotIn('private diagnostic', str(failed))
        self.assertEqual(self.api('stream', **first), failed)
        items = self.api('history', conversation=self.cid)['items']
        self.assertEqual(items[0]['reply'], failed)
        self.assertEqual(self.gateway.reads, [])
        self.assertEqual(self.api('chat_catalog')['available'], ['active'])
        self.assertEqual(self.gateway.calls, [('/v1/chat/completions','retired')])
        retry = dict(first, id='2'*32, retry_of=first['id'], model='active')
        self.assertEqual(self.api('stream', **retry)['status'], 'ERROR')
        retry['confirmed'] = True
        self.assertEqual(self.api('stream', **dict(retry,model='not-approved'))['status'], 'ERROR')
        self.assertEqual(self.api('stream', **retry)['answer'], 'OK')
        self.assertEqual(self.api('stream', **retry)['model'], 'active')
        self.assertEqual(self.api('stream', **dict(retry,id='3'*32))['status'], 'ALREADY_RETRIED')
        rows = self.api('history', conversation=self.cid)['items']
        self.assertEqual([row['id'] for row in rows], [retry['id'], first['id']])
        self.assertEqual(rows[1]['replacement'], retry['id'])
        self.assertEqual(rows[0]['reply']['answer'], 'OK')
        self.assertEqual(self.gateway.calls, [('/v1/chat/completions','retired'),
                                              ('/v1/chat/completions','active')])
        self.assertFalse(self.api('jobs', conversation=self.cid)['items'])

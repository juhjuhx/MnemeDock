import http.client
import json
import ssl
import tempfile
import threading
import unittest
from pathlib import Path
from app.phone import Pairing, serve


class PhoneTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.calls = []
        self.start()

    def start(self):
        self.state = Pairing(self.root, lambda obj: self.calls.append(obj) or ['sample'])
        self.server = serve(self.state,0)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever,daemon=True).start()

    def post(self, path, token, obj):
        ctx = ssl.create_default_context(cafile=str(self.root/'cert.pem'))
        conn = http.client.HTTPSConnection('127.0.0.1',self.server.server_port,context=ctx,timeout=5)
        try:
            conn.request('POST',path,json.dumps(obj),{'Authorization':'Bearer '+token})
            reply = conn.getresponse()
            return reply.status,json.loads(reply.read())
        finally:
            conn.close()

    def test_reconnect_without_writes(self):
        qr = self.state.invite()
        secret = qr.split(':')[-1]
        code, data = self.post('/pair',secret,{})
        self.assertEqual(code,200)
        token = data['device']
        self.assertEqual(self.post('/pair',secret,{})[0],403)
        self.assertNotIn(token,(self.root/'device').read_text())
        self.server.shutdown()
        self.server.server_close()
        self.start()
        for _ in range(2):
            self.assertEqual(self.post('/read',token,{'op':'topics'}),(200,['sample']))
        for op in ('approve','stream','decide','draft','ask','chat','project','review','cancel'):
            self.assertEqual(self.post('/read',token,{'op':op})[0],403)
        self.state.revoke()
        self.assertEqual(self.post('/read',token,{'op':'jobs'})[0],403)
        self.assertEqual(self.calls,[{'op':'topics'}]*2)

    def test_expiry_rotation_and_unknown_device(self):
        old = self.state.invite().split(':')[-1]
        new = self.state.invite().split(':')[-1]
        self.assertEqual(self.post('/pair',old,{})[0],403)
        self.state.deadline=0
        self.assertEqual(self.post('/pair',new,{})[0],403)
        self.assertEqual(self.post('/read',new,{'op':'jobs'})[0],403)
        self.assertEqual(self.calls,[])

    def test_one_phone_only_and_strict_operations(self):
        def link():
            secret = self.state.invite().split(':')[-1]
            return self.post('/pair',secret,{})[1]['device']
        first, second = link(), link()
        self.assertEqual(self.post('/read',first,{'op':'topics'})[0],403)
        self.assertEqual(self.post('/read',second,{'op':'history','topic':'safe','extra':'discard'})[0],200)
        self.assertEqual(self.calls,[{'op':'history','topic':'safe'}])
        self.assertEqual(self.post('/read',second,{'op':'history','topic':{}})[0],403)

    def test_duplicate_pair_race(self):
        from concurrent.futures import ThreadPoolExecutor
        code = self.state.invite().split(':')[-1]
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(lambda _:self.post('/pair',code,{})[0],range(2)))
        self.assertEqual(sorted(statuses),[200,403])

    def test_scope_upgrade(self):
        token=self.post('/pair',self.state.invite().split(':')[-1],{})[1]['device']
        row=dict(id='e'*32,title='test',kind='plan',body='content',submit=True)
        self.assertEqual(self.post('/capture',token,dict(row,op='run',confirmed=True))[0],200)
        self.assertEqual(self.calls,[dict(row,op='capture')])
        self.assertEqual(self.post('/read',token,dict(op='run'))[0],403)
        self.assertEqual(self.post('/read',token,dict(op='inbox'))[0],200)
        file=self.root/'device'
        file.write_text(file.read_text().split(':')[1])
        self.assertEqual(self.post('/capture',token,row)[0],403)
        self.assertEqual(self.post('/read',token,dict(op='inbox'))[0],403)
        self.assertEqual(self.post('/read',token,dict(op='topics'))[0],200)

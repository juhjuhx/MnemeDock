"""Connection controls against a disposable loopback catalog. Never contacts Magpie."""
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import operator_sources as src


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, data):
        self.send_response(status)
        if status == 302:
            self.send_header('Location', '/other')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        self.server.requests.append((self.path, self.headers.get('Authorization')))
        self.reply(*self.server.catalog)

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.requests.append((self.path, self.headers.get('Authorization'), data))
        # Independent writer must be able to obtain the lock while inference is pending.
        other = sqlite3.connect(self.server.database, timeout=0.1)
        try:
            other.execute('BEGIN IMMEDIATE')
            other.rollback()
            self.server.unlocked = True
        finally:
            other.close()
        self.reply(*self.server.reply)


class Sources(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        server = self.server = ThreadingHTTPServer(('127.0.0.1', 0), Gateway)
        server.database = Path(tmp.name)/'orders.sqlite'
        server.requests = []
        server.catalog = (200, {'data':[{'id':m} for m in [
            'one/a','one/b','two/c','group/current','auto/by-name',
            'https://private.example/x','sk-abcdefghijklmnopqrstu',
            *[f'one/q{i:03}' for i in range(310)]]]})
        server.reply = (200, {'model':'one/a', 'choices':[{'message':{'content':'OK'}}]})
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, kwargs={'poll_interval':0.01},
                         daemon=True).start()
        env = patch.dict(os.environ, clear=True, MAGPIE_MODEL='one/a',
                         MAGPIE_REVIEW_MODEL='group/chat', MAGPIE_BUILD_MODEL='group/chat',
                         DOCK_MODELS='one/b', DOCK_OPERATOR_MODELS='group/current,auto/by-name',
                         DOCK_OPERATOR_ADMIN='yes', MAGPIE_KEY='synthetic-secret',
                         DOCK_API_BASE=f'http://127.0.0.1:{server.server_port}/v1')
        env.start()
        self.addCleanup(env.stop)
        self.db = self.connect()

    def connect(self):
        db = sqlite3.connect(self.server.database)
        self.addCleanup(db.close)
        src.migrate(db)
        return db

    def call(self, action='list', **args):
        return src.handle(self.db, dict(op='sources', action=action, **args))

    def test_catalog(self):
        self.assertEqual(self.call()['catalog'], 'UNCHECKED')
        self.assertEqual(self.server.requests, [])
        data = self.call('refresh')
        self.assertEqual((data['catalog'],data['http']), ('OK',200))
        self.assertEqual(set(data['missing']), {'review','build'})
        self.assertEqual(data['roles']['build'], 'group/chat')
        self.assertIsNone(data['last_probe'])
        self.assertEqual(len(data['items']), 50)
        self.assertGreater(data['total'], 310)
        self.assertFalse(self.call(query='two/c')['items'][0]['allowed'])
        self.assertEqual(self.call(query='one/q',offset=300)['items'][0]['id'],'one/q300')
        self.assertEqual(self.call(query='one/q',offset=300)['total'],310)
        self.assertEqual(self.call(query='private')['total'],0)
        self.assertEqual(self.call(query='sk-')['total'],0)
        self.assertEqual(self.call(mode='auto')['total'],3)
        self.assertNotIn('secret', json.dumps(data))
        self.assertEqual(self.server.requests,[('/v1/models',None)])
        self.assertFalse(src.selectable(self.db, 'two/c'))
        self.assertTrue(src.selectable(self.db, 'group/current'))
        with patch('operator_sources.time.time',return_value=10**10):
            self.assertEqual(self.call()['catalog'],'STALE')
            self.assertFalse(src.selectable(self.db,'one/a'))

    def test_role_and_revision(self):
        revision = self.call('refresh')['revision']
        args = dict(role='review', model='one/b', revision=revision, confirmed=True)
        self.assertEqual(self.call('role', **args)['roles']['review'],'one/b')
        self.assertEqual(self.call('role', **args)['status'],'CONFLICT')
        self.assertEqual(src.roles(self.connect())['review'],'one/b')
        self.assertEqual(src.roles(self.db)['build'],'group/chat')
        args.update(model='one/b',revision=self.call()['revision'])
        self.assertEqual(self.call('disable', **args)['status'],'OK')
        self.assertFalse(src.selectable(self.db,'one/b'))
        self.assertEqual(src.roles(self.db)['review'],'one/b')
        self.assertIn('review', self.call()['missing'])
        self.assertEqual(len(self.server.requests),1)

    def test_no_implicit_permissions(self):
        rev = self.call('refresh')['revision']
        base = dict(revision=rev, role='chat', model='one/a', operation='b'*32)
        for action in ('role','disable','probe'):
            self.assertNotEqual(self.call(action,**base)['status'],'OK')
            for env in ({'DOCK_OPERATOR_ADMIN':'no'},{'DOCK_READ_ONLY':'yes'}):
                with patch.dict(os.environ,env):
                    self.assertNotEqual(self.call(action, confirmed=True, **base)['status'],'OK')
        self.assertNotEqual(self.call('role', model='two/c', revision=rev, role='chat',
                                      confirmed=True)['status'],'OK')
        self.assertEqual(len(self.server.requests),1)

    def test_probe_reconnect(self):
        rev = self.call('refresh')['revision']
        args = dict(model='one/a', revision=rev, confirmed=True, operation='1'*32)
        data = self.call('probe', **args)
        self.assertEqual(data['last_probe']['status'],'OK')
        self.assertEqual(data['last_probe']['actual'],'one/a')
        self.assertTrue(self.server.unlocked)
        self.db=self.connect()
        self.assertEqual(self.call('probe',**args)['last_probe'], data['last_probe'])
        self.assertNotEqual(self.call('probe', **dict(args, model='one/b'))['status'],'OK')
        self.assertEqual(len(self.server.requests),2)
        path,auth,payload=self.server.requests[-1]
        self.assertEqual(path,'/v1/chat/completions')
        self.assertIsNone(auth)
        self.assertEqual(payload['model'],'one/a')
        self.assertLess(len(payload['messages'][0]['content']),50)

    def test_failed_probe_not_repeated(self):
        rev = self.call('refresh')['revision']
        self.server.reply = (429, {'error':'private diagnostic'})
        args = dict(model='one/a', revision=rev, confirmed=True, operation='2'*32)
        for _ in range(2):
            data = self.call('probe',**args)
            self.assertNotIn('private diagnostic',str(data))
            self.assertNotEqual(data['last_probe']['status'],'OK')
            self.assertEqual(data['last_probe']['http'],429)
        self.assertEqual(len(self.server.requests),2)

    def test_refuse_redirect_or_ambiguous_catalog(self):
        for code,body in [(302,{}),(200,{'data':[{}]}),(200,{'data':[],'has_more':True})]:
            self.server.catalog=(code,body)
            self.assertEqual(self.call('refresh')['catalog'],'UNAVAILABLE')
        self.assertEqual(self.server.requests,[('/v1/models',None)]*3)
        with patch.dict(os.environ, DOCK_API_BASE='https://example.invalid/v1'):
            self.assertEqual(self.call('refresh')['catalog'],'UNAVAILABLE')
        self.assertEqual(len(self.server.requests),3)

    def test_duplicate_while_running_and_dropped_response(self):
        rev = self.call('refresh')['revision']
        args = dict(action='probe', model='one/a', revision=rev, confirmed=True, operation='3'*32)
        started, finish = threading.Event(), threading.Event()
        calls = []

        def dropped(model):
            calls.append(model)
            started.set()
            finish.wait(2)
            return None, None

        def run():
            db = sqlite3.connect(self.server.database)
            try:
                src.handle(db,args)
            finally:
                db.close()
        with patch('operator_sources._request',side_effect=dropped):
            worker=threading.Thread(target=run)
            worker.start()
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(self.call(**args)['status'],'UNKNOWN')
            finally:
                finish.set()
                worker.join(3)
            self.assertFalse(worker.is_alive())
            self.assertEqual(self.call(**args)['status'],'UNKNOWN')
        self.assertEqual(calls,['one/a'])

    def test_refresh_only_after_explicit_confirmation(self):
        with patch('operator_sources.time.time',return_value=100):
            rev = self.call('refresh')['revision']
        with patch('operator_sources.time.time',return_value=160):
            self.assertEqual(self.call()['catalog'],'STALE')
            self.assertEqual(self.call('role',role='chat',model='one/b',
                                       revision=rev,confirmed=True)['status'],'STALE')
            self.assertEqual(self.call('probe',model='one/a',operation='4'*32,
                                       revision=rev,confirmed=True)['status'],'STALE')
            self.assertEqual(src.roles(self.db)['chat'],'one/a')
        with patch.dict(os.environ,DOCK_READ_ONLY='yes'):
            self.assertEqual(self.call('refresh')['status'],'READ_ONLY')
        with patch.dict(os.environ,DOCK_API_BASE='http://127.0.0.1:1/v1'):
            self.assertEqual(self.call()['catalog'],'UNCHECKED')
        self.assertEqual(len(self.server.requests),1)

    def test_mode_and_source_filter(self):
        self.call('refresh')
        self.assertEqual(self.call(source='two')['total'],1)
        self.assertEqual(self.call(mode='manual', source='two')['items'][0]['id'],'two/c')
        self.assertEqual(self.call(mode='manual',query='group/current')['total'],0)
        self.assertEqual(self.call(mode='auto',query='group/current')['total'],1)
        self.assertEqual(self.call(source='https://invalid.example')['status'],'INVALID')
        self.assertEqual(len(self.server.requests),1)

    def test_reply_is_not_a_probe(self):
        data = self.call('refresh')
        self.assertIsNone(data['last_reply'])
        self.db.execute('CREATE TABLE turns(result TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP)')
        from hashlib import sha256
        gateway = sha256(json.dumps(os.environ['DOCK_API_BASE']).encode()).hexdigest()
        body = dict(gateway=gateway, mode='chat', requested='group/current', model='one/b',
                    answer='do not expose this', usage={'total_tokens':4})
        self.db.execute('INSERT INTO turns(result) VALUES(?)',(json.dumps(body),))
        self.db.commit()
        data = self.call()
        self.assertEqual(data['last_reply']['actual'],'one/b')
        self.assertEqual(data['last_reply']['requested'],'group/current')
        self.assertIsNone(data['last_probe'])
        self.assertNotIn('do not expose',json.dumps(data))

    def test_expiry_or_failed_refresh_cannot_reenable_absent_model(self):
        self.assertFalse(src.selectable(self.db,'one/a'))
        self.assertTrue(src.usable(self.db,'one/a'))
        self.call('refresh')
        self.assertFalse(src.usable(self.db,'group/chat'))
        self.server.catalog=(503,{})
        self.assertEqual(self.call('refresh')['catalog'],'UNAVAILABLE')
        self.assertTrue(src.usable(self.db,'one/a'))
        self.assertFalse(src.usable(self.db,'group/chat'))
        self.assertFalse(src.selectable(self.db,'one/a'))
        self.assertEqual(set(self.call()['missing']),{'review','build'})

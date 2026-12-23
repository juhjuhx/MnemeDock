import unittest, tempfile, sqlite3, os, json
from unittest.mock import patch
from http.client import HTTPConnection
from pathlib import Path
import hub

class Hub(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p=Path(tmp.name)
        env=patch.dict(os.environ,DOCK_HOME=str(self.p),RECALL_DB=str(self.p/'a'),MNEME_DB=str(self.p/'b'))
        env.start()
        self.addCleanup(env.stop)

    def test_sources(self):
        for db,sql in [('a',"""create table messages(id,source,conv_id,step_index,content);
        insert into messages values(2,'codex','c',4,'前次決策');"""),
                       ('b',"""create table files(file_id,path);
        create table chunks(file_id,chunk_index,text_content);
        insert into files values(1,'/private/doc.md');
        insert into chunks values(1,3,'預算決策');""")]:
            with sqlite3.connect(self.p/db) as c:
                c.executescript(sql)
        files=[self.p/x for x in 'ab']
        before=[f.read_bytes() for f in files]
        result=hub.recall('決策')
        self.assertEqual(len(result['hits']),2)
        self.assertNotIn('/private',str(result))
        self.assertEqual(before,[f.read_bytes() for f in files])
        self.assertFalse(hub.recall("' OR 1=1")['hits'])

    def test_missing(self):
        self.assertEqual(len(hub.recall('test')['errors']),2)
        self.assertFalse((self.p/'a').exists())

    def test_order(self):
        item=hub.prepare('owner/repo','a'*40,'edit docs')
        self.assertEqual(item,hub.prepare('owner/repo','a'*40,'edit docs'))
        self.assertNotEqual(item,hub.prepare('owner/repo','a'*40,'edit src'))
        self.assertTrue(hub.reserve(item['id']))
        self.assertFalse(hub.reserve(item['id']))

    def test_invalid(self):
        for repo,sha in [('x;y/z','a'*40),('a/b','main')]:
            with self.assertRaises(ValueError):
                hub.prepare(repo,sha,'x')

    def test_stale(self):
        with patch('hub.run',side_effect=['{"base":{"sha":"a"},"head":{"sha":"b"}}','[]','{}',
                                          '{"base":{"sha":"a"},"head":{"sha":"c"}}']):
            self.assertEqual(hub.review('a/b',1)['status'],'STALE')

    def test_crash(self):
        sha='a'*40
        key=hub.prepare('a/b',sha,'fix')['id']
        answer=['git@github.com:a/b.git',sha,'','dock/demo']
        with patch('builtins.input',return_value=key), patch('hub.run',side_effect=answer*2+[TimeoutError()]+answer*2) as run:
            with self.assertRaises(TimeoutError):
                hub.launch(key)
            with self.assertRaises(ValueError):
                hub.launch(key)
            self.assertEqual(sum(c.args[0]=='orca' for c in run.call_args_list),1)

    def test_ack(self):
        sha='b'*40
        key=hub.prepare('a/b',sha,'docs')['id']
        with patch('builtins.input',return_value=key), patch('hub.run',side_effect=[
                'https://github.com/a/b.git',sha,'','dock/demo','https://github.com/a/b.git',sha,'','dock/demo','{"outcome":{"kind":"terminal"}}']):
            hub.launch(key)
        self.assertEqual(hub.prepare('a/b',sha,'docs')['state'],'LAUNCH_REPORTED')

    def test_no_model(self):
        with patch.dict(os.environ,MAGPIE_MODEL=''):
            self.assertEqual(hub.chat([])['status'],'DISABLED')

    def test_http(self):
        import threading
        import http.client
        import json
        with hub.ThreadingHTTPServer(('127.0.0.1',0),hub.UI) as server:
            server.key=b'local'
            t=threading.Thread(target=server.serve_forever,daemon=True)
            t.start()
            def send(obj,key='local',origin='http://127.0.0.1:8435'):
                client=http.client.HTTPConnection(*server.server_address)
                client.request('POST','/api',json.dumps(obj),{'Authorization':key,'Origin':origin,
                              'Host':'127.0.0.1:8435'})
                r=client.getresponse()
                data=r.read()
                client.close()
                return json.loads(data) if r.status==200 else r.status
            try:
                self.assertEqual(send({},'wrong'),403)
                self.assertEqual(send({},origin='https://example.org'),403)
                self.assertEqual(send({'op':'launch'})['status'],'ERROR')
                order=dict(op='draft',repo='o/r',sha='f'*40,goal='docs')
                self.assertEqual(send(order),send(order))
                self.assertEqual(len(send({'op':'jobs'})),1)
                self.assertEqual(send(dict(op='memory',q='abc'))['hits'],[])
                with patch('hub.chat',return_value=dict(answer='ok')) as model:
                    msgs=[dict(role='user',content='hi')]
                    self.assertEqual(send(dict(op='chat',messages=msgs))['answer'],'ok')
                    model.assert_called_once_with(msgs)
            finally:
                server.shutdown()
                t.join()

    def test_concurrent(self):
        from concurrent.futures import ThreadPoolExecutor
        key=hub.prepare('x/y','c'*40,'test')['id']
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(pool.map(hub.reserve,[key]*16)),1)

    def test_resume(self):
        with patch('hub.chat',return_value={'answer':'記得','model':'demo'}) as model:
            hub.ask('音樂','a'*32,'測試')
            hub.ask('音樂','a'*32,'測試')
            self.assertEqual(model.call_count,1)
            hub.ask('音樂','b'*32,'繼續')
            self.assertEqual(len(model.call_args.args[0]),3)
            self.assertEqual(len(hub.history('音樂')),2)
            self.assertEqual(hub.history('other'),[])
            with self.assertRaises(ValueError):
                hub.ask('音樂','a'*32,'不同')

    def test_uncertain(self):
        with patch('hub.chat',side_effect=TimeoutError()) as model:
            self.assertEqual(hub.ask('docs','c'*32,'hello')['status'],'UNKNOWN')
            self.assertEqual(hub.ask('docs','c'*32,'hello')['status'],'UNKNOWN')
            model.assert_called_once()

    def test_review_opt_in(self):
        with patch.dict(os.environ,DOCK_ALLOW_REVIEW=''), patch('hub.chat') as model:
            self.assertEqual(hub.assess('a/b',2,'a'*40,'x')['status'],'DISABLED')
            model.assert_not_called()

    def test_changed_before_consent(self):
        with patch.dict(os.environ,DOCK_ALLOW_REVIEW='yes',DOCK_REPO='a/b'), patch('hub.review',
                return_value=dict(status='EVIDENCE_ONLY',head='b'*40,files=[dict(patch='yy')])),patch('hub.chat') as model:
            self.assertEqual(hub.assess('a/b',2,'b'*40,'old'),{'status':'STALE'})
            model.assert_not_called()

    def test_review_changed(self):
        data=dict(status='EVIDENCE_ONLY',base='a',head='b'*40,files=[dict(patch='xx')])
        with patch.dict(os.environ,DOCK_ALLOW_REVIEW='yes',DOCK_REPO='a/b'), patch('hub.review',side_effect=[
                data,
                dict(status='STALE')]),patch('hub.chat',return_value={'answer':'looks good'}):
            self.assertEqual(hub.assess('a/b',2,'b'*40,hub.snapshot(data)),{'status':'STALE'})

    def test_report(self):
        key=hub.prepare('a/b','b'*40,'docs')['id']
        with self.assertRaises(ValueError):
            hub.report(key,'abc')
        hub.reserve(key)
        with patch('hub.run',return_value='{"state":"done"}'):
            hub.report(key,'12345678-1234-4321-8234-123456789abc')
        self.assertEqual(hub.prepare('a/b','b'*40,'docs')['state'],'TURN_ENDED')


class MobileUI(unittest.TestCase):
    """T04 手機工作台：index.html 響應式 + routes/ask 介面。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name)
        env = patch.dict(os.environ, DOCK_HOME=str(self.p),
                         MAGPIE_MODEL='demo', MAGPIE_BUILD_MODEL='',
                         MAGPIE_REVIEW_MODEL='', RECALL_DB='',
                         MNEME_DB='', MAGPIE_KEY='', DOCK_REPO='')
        env.start()
        self.addCleanup(env.stop)

    def test_index_tabs_exist(self):
        html = Path(__file__).with_name('index.html').read_text(encoding='utf-8')
        for kw in ['聊天', '記憶', 'PR', '草稿', '工單']:
            self.assertIn(kw, html)

    def test_index_viewport(self):
        html = Path(__file__).with_name('index.html').read_text(encoding='utf-8')
        self.assertIn('viewport', html)
        self.assertIn('initial-scale', html)

    def test_routes_returns_all_models(self):
        with hub.ThreadingHTTPServer(('127.0.0.1', 0), hub.UI) as server:
            server.key = b'testkey'
            import threading
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            def send(obj):
                client = HTTPConnection(*server.server_address)
                client.request('POST', '/api', json.dumps(obj), {
                    'Authorization': b'testkey',
                    'Origin': 'http://127.0.0.1:8435',
                    'Host': '127.0.0.1:8435',
                    'Content-Type': 'application/json',
                })
                r = client.getresponse()
                data = r.read()
                client.close()
                return json.loads(data) if r.status == 200 else {'status': r.status}
            r = send(dict(op='routes'))
            self.assertIn('chat', r)
            self.assertIn('review', r)
            self.assertIn('build', r)
            server.shutdown()
            t.join(timeout=1)

    def test_ask_403_on_wrong_key(self):
        with hub.ThreadingHTTPServer(('127.0.0.1', 0), hub.UI) as server:
            server.key = b'testkey'
            import threading
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            client = HTTPConnection(*server.server_address)
            client.request('POST', '/api', json.dumps(dict(op='ask', topic='t', id='f'*32, question='q')), {
                'Authorization': b'wrongkey',
                'Origin': 'http://127.0.0.1:8435',
                'Host': '127.0.0.1:8435',
            })
            r = client.getresponse()
            self.assertEqual(r.status, 403)
            client.close()
            server.shutdown()
            t.join(timeout=1)

    def test_ask_success_with_cost(self):
        with patch('hub.chat', return_value=dict(answer='hi', model='demo',
                                                 usage={'prompt_tokens': 1, 'completion_tokens': 2, 'total_tokens': 3})):
            with hub.ThreadingHTTPServer(('127.0.0.1', 0), hub.UI) as server:
                server.key = b'testkey'
                import threading
                t = threading.Thread(target=server.serve_forever, daemon=True)
                t.start()
                def send(obj):
                    client = HTTPConnection(*server.server_address)
                    client.request('POST', '/api', json.dumps(obj), {
                        'Authorization': b'testkey',
                        'Origin': 'http://127.0.0.1:8435',
                        'Host': '127.0.0.1:8435',
                        'Content-Type': 'application/json',
                    })
                    r = client.getresponse()
                    data = r.read()
                    client.close()
                    return json.loads(data) if r.status == 200 else {'status': r.status}
                r = send(dict(op='ask', topic='t', id='a'*32, question='q'))
                self.assertEqual(r['answer'], 'hi')
                self.assertEqual(r['requested'], 'demo')
                self.assertIn('cost',r)
                self.assertIsNone(r.get('cost'))
                server.shutdown()
                t.join(timeout=1)


if __name__ == '__main__':
    unittest.main()

import unittest, tempfile, sqlite3, os
from unittest.mock import patch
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
        with patch('builtins.input',return_value=key), patch('hub.run',side_effect=answer+[TimeoutError()]+answer) as run:
            with self.assertRaises(TimeoutError):
                hub.launch(key)
            with self.assertRaises(ValueError):
                hub.launch(key)
            self.assertEqual(sum(c.args[0]=='orca' for c in run.call_args_list),1)

    def test_ack(self):
        sha='b'*40
        key=hub.prepare('a/b',sha,'docs')['id']
        with patch('builtins.input',return_value=key), patch('hub.run',side_effect=[
                'https://github.com/a/b.git',sha,'','dock/demo','{"outcome":{"kind":"terminal"}}']):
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

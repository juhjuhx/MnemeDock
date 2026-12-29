import sqlite3
import unittest
from unittest.mock import Mock
import workspace
import inbox


class Inbox(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.store=inbox.Inbox(lambda obj: workspace.plan(self.db,obj))
        self.req=dict(id='a'*32,kind='plan',title='企劃',body='測試',submit=False)

    def test_capture_and_approval(self):
        saved=self.store.capture(self.req)
        self.assertEqual(saved,self.store.capture(self.req))
        with self.assertRaises(ValueError):
            self.store.capture(dict(self.req,body='changed'))
        pending=self.store.capture(dict(self.req,submit=True))
        self.assertEqual('PENDING',pending['status'])
        self.assertEqual(len(self.store.list()),1)
        run=Mock(return_value='計畫')
        action=dict(action='run',id=pending['id'],version=pending['version'])
        with self.assertRaises(PermissionError):
            self.store.admin(action,run)
        run.assert_not_called()
        done=self.store.admin(dict(action,confirmed=True),run)
        self.assertEqual(done['result'],'計畫')
        with self.assertRaises(ValueError):
            self.store.admin(dict(action,confirmed=True),run)
        self.assertEqual(run.call_count,1)
        revised=self.store.admin(dict(action,action='save',version=done['version'],result='定稿'),run)
        self.assertEqual(self.store.get(done['id'],done['version']),done)
        self.assertEqual(self.store.list(),[revised])

    def test_private_phone_summaries(self):
        import json
        for n in range(14):
            row=self.store.capture(dict(self.req,id=f'{n:032x}'))
            self.store.dispatch(dict(action='save',id=row['id'],version=row['version'],result='字'*200000))
        encoded=lambda data:len(json.dumps(data,ensure_ascii=False).encode())
        self.assertGreater(encoded(self.store.list()),8000000)
        rows=self.store.list(summary=True)
        self.assertLess(encoded(rows),16000)
        self.assertEqual(len(rows),14)
        self.assertEqual(set(rows[0]),{'id','version','status','kind','title'})
        detail=self.store.get(rows[-1]['id'])
        self.assertEqual(detail['result'],'字'*200000)
        self.assertEqual({k:detail[k] for k in rows[-1]},rows[-1])
        self.assertFalse(self.store.list(20,summary=True))

    def test_unknown(self):
        item=self.store.capture(dict(self.req,submit=True))
        act=dict(action='run',id=item['id'],version=item['version'],confirmed=True)
        run=Mock(side_effect=TimeoutError())
        self.assertEqual(self.store.admin(act,run)['status'],'UNKNOWN')
        with self.assertRaises(ValueError):
            self.store.admin(act,run)
        self.assertEqual(run.call_count,1)

    @unittest.skipUnless(inbox.os.name=='posix','Mac adapter only')
    def test_live_worker_blocks_new_reader(self):
        item=self.store.capture(self.req)
        hits=[]
        def block(row):
            hits.append(row['id'])
            reader=inbox.Inbox(self.store.studio)
            current=reader.get(row['id'])
            for action in ('retry','save'):
                with self.assertRaisesRegex(ValueError,'busy'):
                    reader.admin(dict(action=action,version=current['version'],id=row['id'],
                                      confirmed=True,result='wrong'),lambda _:hits.append('duplicate'))
            return 'original'
        result=self.store.admin(dict(id=item['id'],version=1,action='run',confirmed=True),block)
        self.assertEqual(hits,[item['id']])
        self.assertEqual(result['result'],'original')

    def test_index_pages(self):
        keys=[f'{i:032x}' for i in range(857)]
        self.store.call(inbox.INDEX,body=inbox.pack(keys),version=0)
        saved=self.store.capture(self.req)
        self.assertEqual(self.store.capture(self.req),saved)
        pages=list(self.store.pages())
        self.assertEqual([x[1] for x in pages],[[saved['id']],keys])

    @unittest.mock.patch('inbox.http.client.HTTPConnection')
    def test_no_route_no_body(self,client):
        api=client.return_value
        api.getresponse.return_value.status=200
        api.getresponse.return_value.read.return_value=b'{"data":[]}'
        with self.assertRaisesRegex(RuntimeError,'DISABLED'):
            inbox.execute(self.req)
        api.request.assert_called_once_with('GET','/v1/models')

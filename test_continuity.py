import concurrent.futures
import os
import tempfile
import unittest
from unittest.mock import patch
import hub
import dispatch
import continuity as c


class Continuity(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, DOCK_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_legacy_inbox_mapping_and_similar_topics(self):
        import inbox
        with hub.ledger() as db:
            old='c'*32
            db.execute('INSERT INTO conversations VALUES(?,?,?)',(old,inbox.INDEX,inbox.INDEX))
            for title in [inbox.INDEX,'mnemedock.QR2/Inbox','MnemeDock.QR20/Inbox']:
                hub.studio.plan(db,dict(topic=title,version=0,body='[]'))
            ordinary=c.create(db,inbox.INDEX,'d'*32)
            self.assertEqual(c.storage(db,ordinary),'@'+ordinary)
            self.assertEqual({r['name'] for r in c.directory(db)},
                             {inbox.INDEX,'mnemedock.QR2/Inbox','MnemeDock.QR20/Inbox'})
            self.assertNotIn(old,{r['id'] for r in c.directory(db)})
            with self.assertRaises(ValueError):
                c.storage(db,old)
            # An actual historical chat at the reserved topic remains readable.
            db.execute("INSERT INTO turns(id,topic,question,result) VALUES(?,?,?,'{}')",
                       ('legacy',inbox.INDEX,'舊對話'))
            self.assertIn(old,{r['id'] for r in c.directory(db)})
            self.assertEqual(c.page(db,'history',old)['items'][0]['question'],'舊對話')

    def test_inbox_index_items_and_parts_stay_out_of_directory(self):
        import inbox
        with hub.ledger() as db:
            book=inbox.Inbox(lambda obj: hub.studio.plan(db,obj))
            item=book.capture(dict(id='a'*32,kind='note',title='筆記',body='正文',submit=False))
            result='稿'*40000
            book.dispatch(dict(action='save',id=item['id'],version=item['version'],result=result))
            self.assertGreater(db.execute('SELECT count(*) FROM projects').fetchone()[0],2)
            self.assertEqual(c.directory(db),[])
            self.assertEqual(db.execute('SELECT count(*) FROM conversations').fetchone()[0],0)
            self.assertEqual(book.list()[0]['result'],result)

    def test_pages(self):
        with hub.ledger() as db:
            a,b = [c.create(db,'同名',x*32) for x in 'ab']
            self.assertNotEqual(a,b)
            key=c.storage(db,a)
            db.executemany("INSERT INTO turns(id,topic,question,result) VALUES(?,?,?,'{}')",
                           [(str(i),key,str(i)) for i in range(102)])
        for i in range(32):
            hub.prepare('example/demo','c'*40,'讀取',a,'%032x'%i)
        other=hub.prepare('example/demo','c'*40,'讀取',b,'f'*32)
        with self.assertRaises(ValueError):
            hub.prepare('example/demo','d'*40,'讀取',b,'f'*32)
        with hub.ledger() as db:
            for op,total in [('history',102),('jobs',32)]:
                page=c.page(db,op,a)
                rest=c.page(db,op,a,page['before'])
                self.assertEqual(len({r['id'] for r in page['items']+rest['items']}),total)
            self.assertEqual(c.page(db,'history',b)['items'],[])
            self.assertEqual(c.page(db,'jobs',b)['items'][0]['id'],other['id'])

    def test_races(self):
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            with patch.object(hub,'chat',return_value={'answer':'ok'}) as chat:
                list(pool.map(lambda _:hub.ask('舊','f'*32,'問題'),range(2)))
                self.assertEqual(chat.call_count,1)
            j=hub.prepare('example/demo','c'*40,'讀取')['id']
            hub.request_work(j)
            with hub.ledger() as db:
                ticket,code=dispatch.gate(db,j,{'id':j})
            def approve(_):
                with hub.ledger() as db:
                    return dispatch.decide(db,j,ticket,code)
            self.assertCountEqual(pool.map(approve,range(2)),['APPROVED','STALE'])
            with hub.ledger() as db:
                self.assertFalse(dispatch.consume(db,j,ticket,{'id':'wrong'}))
            with hub.ledger() as db:
                dispatch.invalidate_pending(db)
            with hub.ledger() as db:
                self.assertFalse(dispatch.consume(db,j,ticket,{'id':j}))
                self.assertEqual(c.page(db,'jobs',None)['items'][0]['id'],j)

    def test_retry_once(self):
        with patch.object(hub,'chat',side_effect=[TimeoutError(),{'answer':'ok'}]) as model:
            self.assertEqual(hub.ask('a','1'*32,'q')['status'],'UNKNOWN')
            with self.assertRaises(ValueError):
                hub.ask('b','2'*32,'q',retry_of='1'*32)
            hub.ask('a','2'*32,'q',retry_of='1'*32)
            self.assertEqual(hub.ask('a','3'*32,'q',retry_of='1'*32)['status'],'ALREADY_RETRIED')
            self.assertEqual(model.call_count,2)

    def test_changed_target(self):
        j=hub.prepare('example/demo','c'*40,'讀取')['id']
        hub.request_work(j)
        with hub.ledger() as db:
            ticket,code=dispatch.gate(db,j,{})
            db.execute("UPDATE jobs SET payload='{}'")
        with hub.ledger() as db:
            self.assertEqual(dispatch.decide(db,j,ticket,code),'STALE')

    def test_legacy_and_personal_export(self):
        import portable
        from pathlib import Path
        with patch.object(hub,'chat',return_value={'answer':'舊回答'}):
            hub.ask('同名','1'*32,'舊問題')
        with hub.ledger() as db:
            original=c.directory(db)[0]
            self.assertEqual(c.directory(db)[0],original)
            cid=c.create(db,'同名','2'*32)
            hub.studio.plan(db,dict(topic=c.storage(db,cid),version=0,body='企劃'))
        dest=Path(os.environ['DOCK_HOME'])/'export'
        portable.transfer(dest.parent/'orders.sqlite',dest)
        with patch.dict(os.environ,DOCK_HOME=str(dest)),hub.ledger() as db:
            self.assertEqual(len(c.directory(db)),2)
            self.assertEqual(c.page(db,'history',original['id'])['items'][0]['id'],'1'*32)
            self.assertEqual(hub.studio.plan(db,dict(topic=c.storage(db,cid)))['body'],'企劃')
            self.assertFalse(c.page(db,'jobs',None)['items'])

    def test_explicit_repeat_is_one_independent_draft(self):
        import json
        with hub.ledger() as db:
            cid=c.create(db,'同名','1'*32)
            other=c.create(db,'同名','2'*32)
        original=hub.prepare('demo/project','b'*40,'核對',cid,'3'*32)
        key=original['id']
        with self.assertRaises(ValueError):
            hub.repeat_draft(cid,key)
        with hub.ledger() as db:
            db.execute("UPDATE jobs SET state='REVIEW_PENDING',receipt='{}' WHERE id=?",(key,))
        with self.assertRaises(ValueError):
            hub.repeat_draft(other,key)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            first,again=pool.map(lambda _:hub.repeat_draft(cid,key),range(2))
        self.assertEqual(first,again)
        self.assertNotEqual(first['id'],key)
        self.assertEqual(first['state'],'DRAFT')
        self.assertIsNone(first['receipt'])
        old,new=[json.loads(r['payload']) for r in (original,first)]
        self.assertNotEqual(old.pop('operation'),new.pop('operation'))
        self.assertEqual(old,new)
        with hub.ledger() as db:
            self.assertFalse(dispatch.inspect(db,first['id'])['timeline'])
            self.assertEqual(len(c.page(db,'jobs',cid)['items']),2)
            self.assertEqual(c.page(db,'jobs',other)['items'],[])

    def test_another_device_rediscovers_draft_and_rejects_changed_inputs(self):
        with hub.ledger() as db:
            cid=c.create(db,'專案','1'*32)
        args=('example/demo','d'*40,'核對',cid)
        first=hub.prepare(*args,'a'*32,reuse=True)
        found=hub.prepare(*args,'b'*32,reuse=True)
        self.assertEqual(found['id'],first['id'])
        with self.assertRaises(ValueError):
            hub.prepare('example/other','d'*40,'核對',cid,'a'*32,reuse=True)
        with hub.ledger() as db:
            db.execute("UPDATE jobs SET state='UNKNOWN_EXTERNAL_STATE',receipt='{}'")
        with self.assertRaises(ValueError):
            hub.repeat_draft(cid,first['id'])
        with hub.ledger() as db:
            db.execute("UPDATE jobs SET state='REVIEW_PENDING',payload='{}'")
        with self.assertRaises(ValueError):
            hub.repeat_draft(cid,first['id'])

    def test_recovery_ignores_host_drift_but_repeat_rebinds(self):
        import json
        with hub.ledger() as db:
            cid=c.create(db,'舊版','2'*32)
            legacy=hub._insert_draft(db,dict(repo='demo/repo',base='a'*40,goal='read',
                worker='opencode',mode='local patch only',revision=1,conversation=cid,operation='3'*32))
            db.execute("UPDATE jobs SET state='COMPLETED',receipt='{}' WHERE id=?",(legacy['id'],))
        args=('demo/repo','a'*40,'read',cid)
        with patch.dict(os.environ,MAGPIE_BUILD_MODEL='approved/new',DOCK_AGENT='opencode'):
            self.assertEqual(hub.prepare(*args,'3'*32)['id'],legacy['id'])
            self.assertEqual(hub.prepare(*args,'4'*32,reuse=True)['id'],legacy['id'])
            new=hub.repeat_draft(cid,legacy['id'])
            self.assertEqual(json.loads(new['payload'])['build_route'],'approved/new')
            self.assertEqual((new['state'],new['receipt']),('DRAFT',None))
        with patch.dict(os.environ,MAGPIE_BUILD_MODEL='third'):
            self.assertEqual(hub.repeat_draft(cid,legacy['id']),new)
            with hub.ledger() as db:
                self.assertEqual(db.execute('select count(*) from jobs').fetchone()[0],2)

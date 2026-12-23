import unittest, tempfile, os, sqlite3, json
from pathlib import Path
from unittest.mock import patch
import capabilities
import workspace
import hub


class Studio(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        env=patch.dict(os.environ,DOCK_HOME=tmp.name,MAGPIE_MODEL='one',DOCK_MODELS='two,three',clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_easy_setup(self):
        import launch
        with patch('builtins.input',side_effect=['1','','group/test','','','','','','']):
            cfg=launch.setup()
        self.assertEqual(cfg['MAGPIE_BUILD_MODEL'],'group/test')
        self.assertEqual(cfg['DOCK_ALLOW_REVIEW'],'no')
        self.assertEqual(cfg['DOCK_SEARCH'],'free')

    def test_version(self):
        with hub.ledger() as db:
            args=dict(topic='movie',body='story',version=0)
            self.assertEqual(workspace.plan(db,args)['version'],1)
            self.assertEqual(workspace.plan(db,args)['status'],'CONFLICT')
            self.assertEqual(workspace.plan(db,dict(topic='movie'))['body'],'story')

    def test_model_boundary(self):
        with patch('hub.chat',return_value={'answer':'x'}) as chat:
            hub.ask('a','a'*32,'hello')
            hub.ask('a','b'*32,'new',selected='two')
            self.assertEqual(len(chat.call_args.args[0]),1)
            with self.assertRaises(ValueError):
                hub.ask('a','c'*32,'fail',selected='other')

    def test_vectors(self):
        src=self.root/'recall.db'
        with sqlite3.connect(src) as db:
            db.execute("create table messages(id,source,conv_id,step_index,content)")
            db.execute("insert into messages values(1,'test','a',0,'first camera meeting')")
        os.environ.update(DOCK_COLLECTION='notes',RECALL_DB=str(src),DOCK_LOCAL_VECTORS='1')
        def request(url,body):
            if '6333' in url:
                self.assertEqual(body['using'],'text_vec')
                return dict(result=dict(points=[dict(id=1,payload=dict(text='lens'),score=.9)]))
            return dict(embeddings=[[1.0]+[0]*767 for t in body['input']])
        with patch('workspace.local_post',side_effect=request) as calls:
            hits=hub.recall('攝影')['hits']
            self.assertEqual([h['origin'] for h in hits],['qdrant','recall-vec'])
            self.assertEqual(calls.call_count,3)
            hub.recall('攝影')
            self.assertEqual(calls.call_count,5)

    def test_partial_search(self):
        def get(name,q):
            if name=='GitHub':
                raise TimeoutError
            return [('title','desc','https://example.org/')]
        with patch('capabilities.engine',side_effect=get):
            result=capabilities.federated('q','free')
            self.assertEqual(result['errors'],['GitHub'])
            self.assertEqual(len(result['results']),1)

    def test_skills(self):
        self.assertIn('時碼',workspace.skill_context('影片企劃'))
        self.assertIn('行號',workspace.skill_context('code review'))

    def test_compact(self):
        with patch('hub.chat',return_value=dict(answer='reply')) as chat:
            for i in range(13):
                hub.ask('a',f'{i:032x}','q'+str(i))
            msgs=chat.call_args.args[0]
            self.assertEqual(len(msgs),21)
            self.assertIn('user q0',msgs[-1]['content'])

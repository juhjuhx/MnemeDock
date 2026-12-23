import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import hub
import lab
import dispatch
import workspace


class Lab(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,DOCK_HOME=tmp.name,MAGPIE_MODEL='demo',WEB_SEARCH_ENABLED='1',
                       MAGPIE_BUILD_MODEL='build',DOCK_SEARCH='wiki',clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.key=hub.prepare('a/b','a'*40,'review docs')['id']
        hub.request_work(self.key)

    def test_research(self):
        data=dict(status='OK',results=[dict(url=u,title='title',snippet='s')
                   for u in ['https://example.org','http://localhost']])
        with patch('hub.chat',side_effect=[dict(answer='another'),dict(answer='wrong [2]')]) as chat,patch('capabilities.search_once',return_value=data) as search:
            r=hub.ask('t','a'*32,'q',mode='research')
            self.assertEqual(len(r['sources']),1)
            self.assertTrue(r['unverified_refs'])
            self.assertEqual(r['queries'],['q','another'])
            hub.ask('t','a'*32,'q',mode='research')
            self.assertEqual((search.call_count,chat.call_count),(2,2))
            with self.assertRaises(ValueError):
                hub.ask('t','a'*32,'q')

    def test_empty(self):
        with patch('capabilities.search_once',side_effect=TimeoutError),patch('hub.chat',return_value=dict(answer='alt')) as chat:
            self.assertEqual(hub.ask('t','b'*32,'q',mode='research')['status'],'NO_EVIDENCE')
            chat.assert_called_once()

    def test_media(self):
        image='data:image/png;base64,iVBORw0KGgo='
        with patch('hub.chat',return_value=dict(answer='caption')) as chat:
            r=hub.ask('t','c'*32,'caption',image=image)
            self.assertEqual(chat.call_args.kwargs['image'],image)
            with hub.ledger() as db:
                self.assertEqual(db.execute('SELECT data FROM media WHERE id=?',(r['media_id'],)).fetchone()[0],image)
            self.assertNotIn(image,str(hub.history('t')))
            with self.assertRaises(ValueError):
                lab.checked_image('data:image/png;base64,QUFB')
        self.assertEqual(lab.generate('x')['status'],'IMAGE_DISABLED')

    def test_generation(self):
        os.environ.update(DOCK_IMAGE_BASE='https://example.org/v1',DOCK_IMAGE_MODEL='demo',DOCK_ALLOW_IMAGES='yes')
        with patch('urllib.request.build_opener') as client:
            client.return_value.open.return_value.__enter__.return_value.read.return_value=b'{"data":[{"b64_json":"iVBORw0KGgo="}]}'
            for _ in range(2):
                self.assertIn('media_id',hub.ask('t','d'*32,'draw',mode='generate'))
            client.return_value.open.assert_called_once()

    def test_archived(self):
        src=os.environ['RECALL_DB']=os.path.join(os.environ['DOCK_HOME'],'db')
        os.environ['DOCK_LOCAL_VECTORS']='0'
        with sqlite3.connect(src) as s,hub.ledger() as db,patch('workspace.embed',side_effect=lambda texts:[[1.0]*768 for _ in texts]) as embed:
            s.execute('CREATE TABLE messages(conv_id,step_index,content)')
            s.execute("INSERT INTO messages VALUES('movie',0,?)",('a'*801,))
            s.commit()
            self.assertEqual(workspace.index_memory(db),2)
            workspace.index_memory(db)
            embed.assert_called_once()
            self.assertEqual(len(workspace.semantic('q',db)[0]),2)
            s.execute('DELETE FROM messages')
            s.commit()
            self.assertFalse(workspace.semantic('q',db)[0])

    def test_versions(self):
        with hub.ledger() as db:
            for v in range(2):
                workspace.plan(db,dict(topic='a',body=str(v),version=v))
            self.assertEqual(workspace.plan(db,dict(topic='a',restore=1))['body'],'0')
            self.assertEqual(workspace.plan(db,dict(topic='a'))['body'],'1')

    def test_gate(self):
        with hub.ledger() as db:
            t,c=dispatch.gate(db,self.key,{'model':'a'})
        with hub.ledger() as db:
            self.assertNotIn(c,str(dispatch.inspect(db,self.key)))
            self.assertEqual(dispatch.decide(db,self.key,t,c),'APPROVED')
        with hub.ledger() as db:
            self.assertFalse(dispatch.consume(db,self.key,t,{'model':'b'}))
        with hub.ledger() as db:
            self.assertTrue(dispatch.consume(db,self.key,t,{'model':'a'}))
        with hub.ledger() as db:
            self.assertFalse(dispatch.consume(db,self.key,t,{'model':'a'}))

    def test_expiry(self):
        with hub.ledger() as db,patch('dispatch.time.time',return_value=1):
            t,c=dispatch.gate(db,self.key,{})
        with hub.ledger() as db:
            self.assertEqual(dispatch.decide(db,self.key,t,c),'STALE')

    def test_withdraw(self):
        with hub.ledger() as db:
            t,c=dispatch.gate(db,self.key,{})
        hub.request_work(self.key,True)
        hub.request_work(self.key)
        with hub.ledger() as db:
            self.assertEqual(dispatch.decide(db,self.key,t,c),'STALE')

    def test_worker(self):
        os.environ['DOCK_MCP']='yes'
        def approve(_):
            with hub.ledger() as db:
                t=dispatch.inspect(db,self.key)['ticket']
                dispatch.decide(db,self.key,t,'abc123')
        with patch('dispatch.secrets.token_hex',side_effect=['ticket','abc123']),patch('dispatch.time.sleep',side_effect=approve),patch('hub.workspace',return_value='dock/demo'),patch('builtins.input',return_value=self.key),patch('hub.subprocess.run') as proc,patch('hub.run',return_value='1 file changed'):
            proc.return_value.returncode=0
            hub.launch(self.key,direct=True,armed=True)
            proc.assert_called_once()
            self.assertIn('dock_mcp.py',proc.call_args.kwargs['env']['OPENCODE_CONFIG_CONTENT'])
            with hub.ledger() as db:
                self.assertEqual(dispatch.inspect(db,self.key)['events'][0][0],'TURN_ENDED')

    def test_stdio(self):
        messages=[dict(id=1,method='initialize'),dict(id=2,method='tools/list'),dict(id=3,method='tools/call',params=dict(name='guide',arguments=dict(name='review')))]
        output=subprocess.check_output([sys.executable,'dock_mcp.py'],input=''.join(json.dumps(m)+'\n' for m in messages),text=True)
        init,tools,guide=[json.loads(x)['result'] for x in output.splitlines()]
        self.assertIn('tools',init['capabilities'])
        self.assertEqual(len(tools['tools']),1)
        self.assertIn('dock-review',guide['content'][0]['text'])

    def test_handoff(self):
        import handoff
        ref='refs/heads/'+handoff.BRANCH
        head='f'*40
        with patch('handoff.shutil.which',return_value='opencode'),patch('hub.run',side_effect=['https://github.com/'+handoff.REPO,head,head+' '+ref,'',handoff.BRANCH]),patch('handoff.subprocess.run') as cmd,patch('handoff.os.chdir'),patch('hub.launch') as start:
            handoff.start()
            self.assertEqual(cmd.call_args.args[0][:3],['git','worktree','add'])
            start.assert_called_once()
        with patch('handoff.shutil.which',return_value='opencode'),patch('hub.run',side_effect=['https://github.com/'+handoff.REPO,head,'other '+ref]),self.assertRaises(ValueError):
            handoff.start()

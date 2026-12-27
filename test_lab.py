import base64
import json
import struct
import zlib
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


def png(width=1, metadata=False):
    def chunk(tag, body):
        return struct.pack('>I',len(body))+tag+body+struct.pack('>I',zlib.crc32(tag+body))
    raw=(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,1,8,2,0,0,0))
         +(chunk(b'eXIf',b'GPS') if metadata else b'')
         +chunk(b'IDAT',zlib.compress(bytes(4)))+chunk(b'IEND',b''))
    return base64.b64encode(raw).decode()


def check_csv():
    """Manual Chromium check; no live host or network required."""
    import csv
    from pathlib import Path
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
        page=browser.new_page()
        page.route('**/*',lambda route:route.abort())
        page.set_content(Path('index.html').read_text(encoding='utf8'))
        cells=['=1','+2','-3','@demo','\u200b=1','＝1','a,"b"']
        page.evaluate("cells=>table(document.body,[cells])",cells)
        with page.expect_download() as dl:
            page.get_by_text('下載 CSV',exact=True).click()
        with dl.value.path().open(encoding='utf-8-sig',newline='') as f:
            assert list(csv.reader(f))==[["'"+x for x in cells[:-1]]+[cells[-1]]]
        browser.close()
        print('CSV download passed')


def benchmark_index():
    """Manual isolated measurement, outside the fast unittest suite."""
    import resource
    import time
    with tempfile.TemporaryDirectory() as root, patch.dict(os.environ,clear=True,DOCK_HOME=root,RECALL_DB=root+'/source'):
        with sqlite3.connect(os.environ['RECALL_DB']) as src:
            src.execute('CREATE TABLE messages(conv_id,step_index,content)')
            src.executemany("INSERT INTO messages VALUES('demo',?,?)",((i,f'synthetic {i}') for i in range(100000)))
        def fake(texts):
            return [[1.0]*768]*len(texts)
        with patch('workspace.embed',new=fake):
            start=time.perf_counter()
            with hub.ledger() as db:
                count=workspace.index_memory(db)
            built=time.perf_counter()
            with hub.ledger() as db:
                assert count==db.execute('SELECT count(*) FROM archive').fetchone()[0]==100000
                assert len(workspace.archived(db,fake(['q'])[0]))==6
            end=time.perf_counter()
            rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            print(sys.platform,count,'build_s',round(built-start,3),'verify_and_query_s',round(end-built,3),
                  'peak_MiB',round(rss/(1048576 if sys.platform=='darwin' else 1024),2))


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
        image='data:image/png;base64,'+png()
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
            client.return_value.open.return_value.__enter__.return_value.read.return_value=json.dumps({'data':[{'b64_json':png()}]}).encode()
            for _ in range(2):
                self.assertIn('media_id',hub.ask('t','d'*32,'draw',mode='generate'))
            client.return_value.open.assert_called_once()

    def test_metadata_and_size(self):
        prefix='data:image/png;base64,'
        self.assertEqual(lab.checked_image(prefix+png(metadata=True)),prefix+png())
        with patch('hub.chat',return_value=dict(answer='clean')) as chat:
            hub.ask('t','1'*32,'q',image=prefix+png(metadata=True))
            self.assertEqual(chat.call_args.kwargs['image'],prefix+png())
            with hub.ledger() as db:
                self.assertEqual(db.execute('SELECT data FROM media').fetchone()[0],prefix+png())
        for data in ('iVBORw0KGgo=',png(0),png(8193)):
            with self.assertRaises(ValueError):
                lab.checked_image(prefix+data)
        def jpeg(width):
            raw=(b'\xff\xd8\xff\xe1\x00\x0bExif\0\0GPS\xff\xc0\x00\x0b\x08\x00\x01'
                 +struct.pack('>H',width)+b'\x01\x01\x11\x00\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00x\xff\xd9')
            return 'data:image/jpeg;base64,'+base64.b64encode(raw).decode()
        self.assertNotIn(b'GPS',base64.b64decode(lab.checked_image(jpeg(1)).split(',')[1]))
        with self.assertRaises(ValueError):
            lab.checked_image(jpeg(9000))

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

    def test_index_rollback_and_switch(self):
        src=os.environ['RECALL_DB']=os.path.join(os.environ['DOCK_HOME'],'source')
        with sqlite3.connect(src) as s,hub.ledger() as db,patch('workspace.embed',side_effect=lambda texts:[[1.]*768]*len(texts)):
            s.execute('CREATE TABLE messages(conv_id,step_index,content)')
            s.execute("INSERT INTO messages VALUES('a',1,'old')")
            s.commit()
            workspace.index_memory(db)
            s.executemany("INSERT INTO messages VALUES('a',?,?)",((i,str(i)) for i in range(9)))
            s.commit()
            with patch('workspace.embed',side_effect=[[[1.]*768]*8,TimeoutError]),self.assertRaises(TimeoutError):
                workspace.index_memory(db)
            self.assertEqual(db.execute('SELECT count(*) FROM archive').fetchone()[0],1)
            self.assertEqual(workspace.archived(db,[1.]*768)[0]['excerpt'],'old')
            os.environ['RECALL_DB']=src+'2'
            with sqlite3.connect(src+'2') as other:
                other.execute('CREATE TABLE messages(conv_id,step_index,content)')
                other.execute("INSERT INTO messages VALUES('a',1,'new')")
            self.assertFalse(workspace.archived(db,[1.]*768))
            self.assertEqual(workspace.index_memory(db),1)
            self.assertEqual(workspace.archived(db,[1.]*768)[0]['excerpt'],'new')

    def test_versions(self):
        with hub.ledger() as db:
            for v in range(2):
                workspace.plan(db,dict(topic='a',body=str(v),version=v))
            self.assertEqual(workspace.plan(db,dict(topic='a',restore=1))['body'],'0')
            self.assertEqual(workspace.plan(db,dict(topic='a'))['body'],'1')
        with hub.ledger() as second:
            self.assertEqual(workspace.plan(second,dict(topic='a',version=1,body='stale'))['status'],'CONFLICT')
            old=workspace.plan(second,dict(topic='a',restore=1))
            self.assertEqual(workspace.plan(second,dict(topic='a',version=2,body=old['body'])),dict(version=3,body='0'))
            self.assertEqual(workspace.plan(second,dict(topic='a',restore=2))['body'],'1')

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

    @unittest.skipUnless(os.name=='posix','POSIX process groups')
    def test_timeout_stops_child(self):
        import socket
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0))
            listener.listen()
            listener.settimeout(3)
            child=("import socket,time; s=socket.create_connection("
                   +repr(listener.getsockname())+"); s.sendall(b'x'); time.sleep(8)")
            cli=[sys.executable,'-c',f'import subprocess,sys; subprocess.run([sys.executable,"-c",{child!r}])']
            with self.assertRaises(subprocess.TimeoutExpired):
                dispatch.DirectRunner.run(cli,env=dict(os.environ),timeout=1)
            with listener.accept()[0] as conn:
                conn.settimeout(2)
                self.assertEqual(conn.recv(1),b'x')
                self.assertEqual(conn.recv(1),b'')

    def test_restart_invalidates_ticket(self):
        for approved in (False,True):
            with hub.ledger() as db:
                ticket,code=dispatch.gate(db,self.key,{})
            if approved:
                with hub.ledger() as db:
                    self.assertEqual(dispatch.decide(db,self.key,ticket,code),'APPROVED')
            with patch.dict(os.environ,DOCK_TEST_PORT='0'),patch.object(hub.LocalHub,'serve_forever') as serve:
                hub.serve()
                serve.assert_called_once()
            with hub.ledger() as db:
                self.assertEqual(dispatch.decide(db,self.key,ticket,code),'STALE')
            with hub.ledger() as db:
                self.assertFalse(dispatch.consume(db,self.key,ticket,{}))
            self.assertEqual(hub.preview(self.key)['state'],'REQUESTED')

    def test_mcp_permissions(self):
        import dock_mcp
        def call(q):
            return dock_mcp.handle(dict(id=1,method='tools/call',params=dict(
                name='public_search',arguments=dict(query=q))))['result']
        with patch('capabilities.federated',return_value={}) as search:
            self.assertTrue(call('public')['isError'])
            os.environ['DOCK_MCP_SEARCH']='yes'
            self.assertTrue(call('public')['isError'])
            os.environ['DOCK_MCP']='yes'
            for q in (' ',['abc'],'a'*301):
                self.assertTrue(call(q)['isError'])
            search.assert_not_called()
            self.assertNotIn('isError',call('public'))
            search.assert_called_once_with('public','free')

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

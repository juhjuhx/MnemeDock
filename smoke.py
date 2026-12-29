"""Optional UI test. Uses temporary data and a loopback model double."""
import http.server
import os
import json
import threading
import tempfile
import subprocess
import sys
import urllib.request
import urllib.error
import base64
from pathlib import Path
from test_lab import png

seen=[]
class Model(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path!='/v1/models':
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.end_headers()
        self.wfile.write(b'{"data":[{"id":"demo"},{"id":"not-approved"}]}')

    def do_POST(self):
        seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        if seen[-1].get('model')=='stale-alias':
            return self.send_error(404)
        self.send_response(200)
        if self.path.endswith('/images/generations'):
            self.end_headers()
            self.wfile.write(json.dumps({'data':[{'b64_json':png()}]}).encode())
            return
        if seen[-1]['stream']:
            self.send_header('Content-Type','text/event-stream')
            self.end_headers()
            for chunk in ['demo ','answer']:
                self.wfile.write(('data: '+json.dumps(dict(model='demo',choices=[dict(delta=dict(content=chunk))]))+'\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
            return
        self.end_headers()
        prompt=seen[-1]['messages'][-1]['content']
        answer='demo answer'
        if prompt.startswith('為這個公開問題'):
            answer=prompt.splitlines()[-1]
        elif '證據：' in prompt:
            answer='wrong [99]'
        self.wfile.write(json.dumps(dict(choices=[dict(message=dict(content=answer))],model='demo')).encode())

fixture="""
import os, hub, capabilities, portal
portal.status=lambda:dict(processes=[],installed=[],ports={})
portal.config=lambda:dict(label='DemoHost',projects={'Studio':'example/demo'})
portal.progress=lambda repo,run:dict(repo=repo,latest=dict(sha='abcdef',date='today',title='demo update'),pulls=[],ci=[],errors=[])
from pathlib import Path
enabled=capabilities.search_enabled
capabilities.search_enabled=lambda: enabled() if Path(os.environ['DOCK_HOME'],'ready').exists() else capabilities.Capability('wiki',False,'Setup')
def search(query):
    rows=[] if query=='empty' else [dict(url='https://example.invalid',title='fixture',snippet='demo')]
    return dict(status='OK',results=rows)
capabilities.search_once=search
hub.serve()
"""
with tempfile.TemporaryDirectory() as d, http.server.HTTPServer(('127.0.0.1',0),Model) as mock:
    threading.Thread(target=mock.serve_forever,daemon=True).start()
    base=f'http://127.0.0.1:{mock.server_port}/v1'
    env={k:os.environ[k] for k in ('PATH','SYSTEMROOT','TEMP','TMP','LANG') if k in os.environ}
    entry=['hub.py'] if '--http-only' in sys.argv else ['-c',fixture]
    p=subprocess.Popen([sys.executable,'-B',*entry],stdout=subprocess.PIPE,text=True,
                       env=dict(env,DOCK_DRAFT_WORKERS='codex',DOCK_TEST_PORT="0",HOME=d,DOCK_HOME=d,DOCK_API_BASE=base,WEB_SEARCH_ENABLED="1",
                                DOCK_IMAGE_BASE=base,DOCK_ALLOW_IMAGES='yes',DOCK_IMAGE_MODEL='demo',MAGPIE_MODEL='demo',DOCK_MODELS='stale-alias'))
    try:
        address,_,token=p.stdout.readline().split()
        url=address.rstrip('/')
        if '--http-only' in sys.argv:
            def api(op, auth=token, **data):
                req=urllib.request.Request(url+'/api',json.dumps(dict(op=op,**data)).encode(),
                    {'Origin':url,'Authorization':auth,'Content-Type':'application/json'})
                with urllib.request.urlopen(req,timeout=5) as r:
                    return json.load(r)
            try:
                api('topics',auth='wrong')
                raise AssertionError('Unexpected access')
            except urllib.error.HTTPError as error:
                assert error.code==403
            assert api('routes')==dict(chat='demo',review=None,build=None)
            for i,msg in enumerate(['你好','繼續']):
                payload=dict(id=str(i)*32,topic='專案',question=msg)
                assert api('ask',**payload)['answer']=='demo answer'
                assert api('ask',**payload)['answer']=='demo answer'
            assert len(seen)==2 and len(seen[1]['messages'])==3
            assert len(api('history',topic='專案'))==2 and not api('history',topic='其他')
            job=api('draft',repo='owner/project',sha='c'*40,goal='check docs')
            assert api('jobs')[0]['id']==job['id']
            print('HTTP smoke passed')
            raise SystemExit(0)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
            page=browser.new_page(viewport={'width':360,'height':780})
            page.set_default_timeout(3000)
            page.goto(address)
            page.fill("#key","wrong")
            page.fill("#message","hello")
            page.click('form button')
            page.wait_for_selector('#note:has-text("連線失敗")')
            page.fill('#key',token)
            page.click('#monitor')
            page.wait_for_selector('#sources:has-text("DemoHost")')
            page.fill('#message','Studio 進度如何')
            page.click('form button')
            page.wait_for_selector('#sources:has-text("demo update")')
            assert not seen
            page.fill('#message','hello')
            page.click('#search')
            page.wait_for_selector('#note:has-text("Setup")')
            Path(d,'ready').touch()
            page.click('#edit')
            page.wait_for_selector('#script:visible')
            assert '分鏡表' in page.input_value('#script')
            page.click('#preview')
            page.wait_for_selector('#proof table')
            page.fill('#script','測試企劃')
            page.click('#save')
            page.wait_for_selector('#note:has-text("已儲存")')
            page.click('#close')
            page.click('#edit')
            page.wait_for_selector('#script:visible')
            assert page.input_value('#script')=='測試企劃'
            page.click('#close')
            page.click('#list')
            assert '待辦清單' in page.input_value('#message')
            page.click('text=記憶')
            page.fill('#message','private search')
            page.click('form button')
            page.wait_for_selector('pre:has-text("disabled")')
            page.get_by_role('button',name='聊天',exact=True).click()
            for msg in ['你好','繼續']:
                page.fill('#message',msg)
                page.click('form button')
                page.wait_for_selector('#note:has-text("demo")')
            assert len(seen[-1]['messages'])==3 and 'private search' not in str(seen)
            page.on('dialog',lambda d:d.accept())
            page.set_input_files('#upload',dict(name='demo.md',mimeType='text/markdown',buffer=b'file data'))
            page.fill('#message','read')
            page.click('form button')
            page.wait_for_selector('article:has-text("file data")')
            # The optimistic article precedes the provider reply.
            page.wait_for_function("() => !busy && !pending && !disconnected")
            assert 'file data' in seen[-1]['messages'][-1]['content']
            page.reload()
            page.fill("#key",token)
            page.click("#resume")
            page.wait_for_selector('article:has-text("繼續")')
            page.get_by_role('button',name='轉成草稿',exact=True).nth(1).click()
            assert page.input_value('#message')=='繼續'
            page.fill('#repo','owner/project')
            page.fill('#sha','c'*40)
            page.select_option('#builder','codex')
            assert '費用未確認' in page.inner_text('#builderCost')
            assert page.evaluate('document.body.scrollWidth<=360')
            if os.getenv('TEST_EVIDENCE'):
                page.locator('section').screenshot(path=Path(os.environ['TEST_EVIDENCE'])/'builder-360.png')
            page.fill('#message','check docs')
            page.click('form button')
            page.wait_for_selector('pre:has-text("DRAFT"):has-text("codex")')
            page.click('#queue')
            page.click('form button')
            page.wait_for_selector('article:has-text("DRAFT")')
            page.click('text=送到主機待辦')
            page.wait_for_selector('#note:has-text("REQUESTED")')
            page.click('form button')
            page.click('text=撤回請求')
            page.wait_for_selector('#note:has-text("DRAFT")')
            assert page.evaluate('document.body.scrollWidth<=360')
            page.set_viewport_size({'width':1440,'height':900})
            page.locator('#recent button').first.click()
            page.wait_for_selector('article:has-text("demo answer")')
            assert page.evaluate('document.body.scrollWidth<=1440')
            page.select_option('#mode','research')
            page.fill('#message','sources')
            page.click('form button')
            page.wait_for_selector('small:has-text("編號超出範圍")')
            page.fill('#message','empty')
            page.select_option('#mode','research')
            count=len(seen)
            page.click('form button')
            page.wait_for_selector('#note:has-text("NO_EVIDENCE")')
            assert len(seen)==count+1
            page.select_option('#mode','chat')
            page.set_input_files('#upload',dict(name='demo.png',mimeType='image/png',buffer=base64.b64decode(png(metadata=True))))
            page.fill('#message','caption')
            page.click('form button')
            page.wait_for_selector('button:has-text("顯示附件")')
            assert seen[-1]['messages'][-1]['content'][1]['image_url']['url'].endswith(png())
            page.select_option('#mode','generate')
            page.fill('#message','draw')
            ids=[]
            def disconnect(route):
                data=route.request.post_data_json
                if data['op']=='stream':
                    ids.append(data['id'])
                    if len(ids)==1:
                        route.fetch()
                        route.abort()
                        return
                route.continue_()
            page.route('**/api',disconnect)
            count=len(seen)
            page.click('form button')
            page.wait_for_selector('#note:has-text("連線失敗")')
            page.click('#resume')
            page.click('button:has-text("顯示生成圖")')
            assert len(seen)==count+1 and len(ids)==1 and page.locator('[data-turn]').last.get_attribute('data-turn')==ids[0]
            img=page.locator('article img').last
            img.evaluate('i=>i.decode()')
            assert img.evaluate('i=>i.naturalWidth')==1
            page.click('button:has-text("開啟大圖")')
            page.locator('dialog:visible img').evaluate('i=>i.decode()')
            page.click('button:has-text("關閉大圖")')
            with page.expect_download() as dl:
                page.click('a:has-text("下載圖片")')
            assert dl.value.path().read_bytes()==base64.b64decode(png())
            recovery=browser.new_page(viewport={'width':360,'height':780})
            recovery.set_default_timeout(5000)
            recovery.goto(address)
            recovery.fill('#key',token)
            recovery.click('#resume')
            recovery.wait_for_selector('#model option[value="stale-alias"]',state='attached')
            recovery.click('#new')
            recovery.fill('#topic','診斷測試')
            recovery.select_option('#model','stale-alias')
            recovery.fill('#message','only fixture')
            count=len(seen)
            recovery.click('form button')
            recovery.wait_for_selector('#out article:has-text("HTTP 404")')
            recovery.click('#out .checkModels')
            recovery.wait_for_selector('#note:has-text("未列出")')
            assert recovery.input_value('#model')=='stale-alias'
            assert 'not-approved' not in recovery.locator('#model').inner_text()
            recovery.click('#resume')
            recovery.wait_for_selector('#out article:has-text("HTTP 404")')
            assert [x['model'] for x in seen[count:]]==['stale-alias']
            recovery.select_option('#model','')
            recovery.once('dialog',lambda dialog:dialog.dismiss())
            recovery.get_by_text('確認重試',exact=True).click()
            assert len(seen)==count+1
            recovery.once('dialog',lambda dialog:dialog.accept())
            recovery.get_by_text('確認重試',exact=True).click()
            recovery.wait_for_selector('#out article:has-text("demo answer")')
            recovery.reload()
            recovery.fill('#key',token)
            recovery.click('#resume')
            recovery.wait_for_selector('#out article:has-text("demo answer")')
            assert recovery.locator('#out article[data-turn]').count()==2
            assert [x['model'] for x in seen[count:]]==['stale-alias','demo']
            assert recovery.get_by_text('確認重試',exact=True).count()==0
            print('404 / check catalog / explicit retry / reload calls 1/0/1/0 PASS')
            browser.close()
            print('Mobile smoke passed')
    finally:
        p.terminate()
        p.wait()
        mock.shutdown()

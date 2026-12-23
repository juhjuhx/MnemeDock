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

seen=[]
class Model(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        self.send_response(200)
        if seen[-1]['stream']:
            self.send_header('Content-Type','text/event-stream')
            self.end_headers()
            for chunk in ['demo ','answer']:
                self.wfile.write(('data: '+json.dumps(dict(model='demo',choices=[dict(delta=dict(content=chunk))]))+'\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
            return
        self.end_headers()
        self.wfile.write(b'{"choices":[{"message":{"content":"demo answer"}}],"model":"demo"}')

with tempfile.TemporaryDirectory() as d, http.server.HTTPServer(('127.0.0.1',3425),Model) as mock:
    threading.Thread(target=mock.serve_forever,daemon=True).start()
    p=subprocess.Popen([sys.executable,'hub.py'],stdout=subprocess.PIPE,text=True,
                       env=dict(os.environ,DOCK_HOME=d,DOCK_API_BASE="http://127.0.0.1:3425/v1",WEB_SEARCH_ENABLED="0",MAGPIE_MODEL='demo',MAGPIE_BUILD_MODEL='',MAGPIE_REVIEW_MODEL='',RECALL_DB='',MNEME_DB='',MAGPIE_KEY='',DOCK_REPO=''))
    try:
        token=p.stdout.readline().split()[-1]
        if '--http-only' in sys.argv:
            url='http://127.0.0.1:8435'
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
            page.goto('http://127.0.0.1:8435/')
            page.fill("#key","wrong")
            page.fill("#message","hello")
            page.click('form button')
            page.wait_for_selector('#note:has-text("連線失敗")')
            page.fill('#key',token)
            page.click('#search')
            page.wait_for_selector('#note:has-text("Setup")')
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
            assert 'file data' in seen[-1]['messages'][-1]['content']
            page.reload()
            page.fill("#key",token)
            page.click("#resume")
            page.wait_for_selector('article:has-text("繼續")')
            page.get_by_role('button',name='轉成草稿',exact=True).nth(1).click()
            assert page.input_value('#message')=='繼續'
            page.fill('#repo','owner/project')
            page.fill('#sha','c'*40)
            page.fill('#message','check docs')
            page.click('form button')
            page.wait_for_selector('pre:has-text("DRAFT")')
            page.get_by_role('button',name='工單',exact=True).click()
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
            browser.close()
            print('Mobile smoke passed')
    finally:
        p.terminate()
        p.wait()
        mock.shutdown()

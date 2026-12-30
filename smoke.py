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
slow=threading.Event()
class Model(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path!='/v1/models':
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.end_headers()
        ids=['demo','alpha/write','not-approved']
        if '--http-only' in sys.argv:
            ids.append('kilo/nvidia/nemotron-3.5-super-vl:free')
        if not any(x.get('model')=='stale-alias' for x in seen):
            ids.append('stale-alias')
        self.wfile.write(json.dumps(dict(data=[dict(id=m) for m in ids])).encode())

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
            if seen[-1]['messages'][-1]['content']=='延遲回傳':
                slow.wait(7)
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
                                DOCK_IMAGE_BASE=base,DOCK_ALLOW_IMAGES='yes',DOCK_IMAGE_MODEL='demo',MAGPIE_MODEL='demo',DOCK_MODELS='stale-alias',DOCK_OPERATOR_MODELS='alpha/write',DOCK_OPERATOR_ADMIN='yes',
                                DOCK_CHECK_MODEL='kilo/nvidia/nemotron-3.5-super-vl:free'))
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
            host=api('identity')['host']
            cid='2'*32
            api('create',conversation=cid,name='route')
            api('sources',host=host,action='refresh')
            assert api('edit_thread',host=host,conversation=cid,changes={'model':'alpha/write'},revision=0)['status']=='OK'
            args=dict(conversation=cid,host=host,id='3'*32,question='route',revision=1)
            assert api('ask',**args,expected_route='demo').get('status')=='CONFLICT'
            assert api('ask',**args)['requested']=='alpha/write'
            assert api('edit_thread',host=host,conversation=cid,changes={'model':None},revision=1)['status']=='OK'
            assert api('ask',**dict(args,id='5'*32,revision=2,model='alpha/write',
                                     expected_route='alpha/write'))['status']=='CONFLICT'
            assert len(seen)==3 and seen[-1]['model']=='alpha/write'
            check=dict(conversation=cid,host=host,operation='4'*32,confirmed=True)
            for bad in (dict(confirmed=False),dict(host=''),dict(host='wrong')):
                try:
                    api('check_draft',**dict(check,**bad))
                    raise AssertionError('Unexpected diagnostic access')
                except urllib.error.HTTPError as error:
                    assert error.code==403
            diagnostic=api('check_draft',**check)
            assert diagnostic['state']=='DRAFT' and diagnostic==api('check_draft',**check)
            assert len(seen)==3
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
            page.click('#menu')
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
            recovery.click('#menu')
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
            # R09: real HTTP Hub, separate browser contexts, synthetic provider.
            owner=browser.new_page(viewport={'width':1440,'height':900})
            owner.set_default_timeout(4500)
            errors=[]
            owner.on('pageerror',lambda e:errors.append(str(e)))
            def login(client):
                client.goto(address)
                client.fill('#key',token)
                client.click('#resume')
                client.wait_for_function('() => !busy')
                assert client.evaluate('!!host && !disconnected'), (client.inner_text('#note'),errors)
            def snap(client,name):
                if os.getenv('TEST_EVIDENCE'):
                    client.screenshot(path=Path(os.environ['TEST_EVIDENCE'])/(name+'.png'),
                                      mask_color='#d8e8df',mask=[client.locator('#key'),client.locator('#state')])
            def click(panel,name):
                panel.get_by_role('button',name=name,exact=True).click()
            login(owner)
            count=len(seen)
            owner.click('#new')
            owner.fill('#topic','靈感收件匣')
            owner.fill('#message','第一份草稿')
            owner.click('#pick')
            modal=owner.locator('#operatorModels')
            click(modal,'刷新目錄')
            row=modal.locator('.op-entry').filter(has_text='alpha/write')
            click(row,'選用')
            modal.wait_for(state='hidden')
            first=owner.evaluate('cid')
            assert first and owner.input_value('#message')=='第一份草稿'
            owner.reload()
            login(owner)
            assert owner.input_value('#model')=='alpha/write' and owner.input_value('#message')=='第一份草稿'
            owner.set_input_files('#upload',dict(name='one.md',mimeType='text/markdown',buffer=b'test'))
            owner.click('#pin')
            owner.wait_for_selector('#pin:has-text("取消置頂")')
            owner.click('#new')
            assert owner.input_value('#message')=='' and not owner.input_value('#upload')
            owner.fill('#topic','靈感收件匣')
            owner.fill('#message','未傳草稿')
            provisional=owner.evaluate('cid')
            assert provisional and provisional!=first
            owner.set_input_files('#upload',dict(name='draft.md',mimeType='text/markdown',buffer=b'draft'))
            owner.click('[data-thread="'+first+'"]')
            owner.wait_for_function('() => !busy')
            assert not owner.input_value('#upload')
            owner.click('[data-thread="'+provisional+'"]')
            owner.wait_for_function('() => !busy')
            assert owner.input_value('#message')=='未傳草稿'
            owner.select_option('#model','alpha/write')
            owner.wait_for_function("() => !busy && activeThread().model==='alpha/write'")
            owner.reload()
            login(owner)
            assert owner.input_value('#model')=='alpha/write'
            owner.fill('#message','第二份草稿')
            owner.click('#pick')
            click(modal.locator('.op-entry').filter(has_text='alpha/write'),'選用')
            modal.wait_for(state='hidden')
            second=owner.evaluate('cid')
            assert first!=second
            owner.click('#archive')
            owner.wait_for_selector('#archive:has-text("移回")')
            owner.click('[data-thread="'+first+'"]')
            owner.wait_for_function('() => !busy')
            assert owner.input_value('#message')=='第一份草稿' and not owner.input_value('#upload')
            owner.locator('#message').dispatch_event('keydown',dict(key='Enter',isComposing=True))
            assert len(seen)==count
            owner.fill('#message','請記住我的偏好：先列摘要')
            owner.once('dialog',lambda d:d.dismiss())
            owner.click('form button')
            owner.wait_for_selector('#note:has-text("已取消")')
            owner.once('dialog',lambda d:d.accept())
            owner.click('form button')
            owner.wait_for_selector('#note:has-text("候選已保存")')
            owner.click('#profile')
            profile=owner.locator('#profileDialog')
            def prompts(d):
                d.accept('輸出 Markdown' if d.message=='內容' else '格式')
            # Handle both prompts without accepting later confirmations implicitly.
            owner.on('dialog',prompts)
            click(profile,'新增候選')
            owner.remove_listener('dialog',prompts)
            owner.once('dialog',lambda d:d.accept())
            click(profile.locator('article:has-text("輸出 Markdown")'),'核准')
            profile.locator('article:has-text("APPROVED")').wait_for()
            click(profile,'取用預覽')
            click(profile,'加入輸入框')
            profile.wait_for(state='hidden')
            assert '輸出 Markdown' in owner.input_value('#message')
            assert len(seen)==count
            owner.locator('#message').press('Control+Enter')
            owner.wait_for_selector('#out article[data-turn]')
            owner.wait_for_function('() => !busy')
            assert len(seen)==count+1 and seen[-1]['model']=='alpha/write'
            snap(owner,'operator-desktop')
            owner.click('#connections')
            owner.locator('#operatorConnections .op-entry').first.wait_for()
            snap(owner,'operator-connections')
            owner.keyboard.press('Escape')
            owner.click('#workers')
            owner.locator('#operatorConnections .op-entry:has-text("paseo")').wait_for()
            owner.keyboard.press('Escape')
            for w in (360,390,412):
                phone=browser.new_page(viewport={'width':w,'height':810},has_touch=True,is_mobile=True)
                phone.set_default_timeout(4000)
                login(phone)
                phone.tap('#menu')
                phone.tap('[data-thread="'+first+'"]')
                phone.wait_for_selector('#out article[data-turn]')
                assert phone.evaluate('cid')==first and phone.input_value('#model')=='alpha/write'
                assert phone.evaluate('document.body.scrollWidth<=innerWidth && document.querySelector("#pick").offsetHeight>=48')
                assert phone.evaluate("Array.from(document.querySelectorAll('#bar button')).every(b=>b.scrollWidth<=b.clientWidth+1)")
                snap(phone,'operator-'+str(w))
                phone.tap('#mobileLink')
                phone.locator('#operatorConnections .op-entry').first.wait_for()
                snap(phone,'operator-sources-'+str(w))
                phone.keyboard.press('Escape')
                phone.evaluate("document.documentElement.style.fontSize='200%'; document.body.style.fontSize='200%'")
                assert phone.evaluate('document.body.scrollWidth<=innerWidth')
                phone.close()
            assert len(seen)==count+1 and not errors, errors
            print('R09 empty/pin/archive/draft/attachment/profile/IME/three touch sizes + readback 1/0 PASS')
            owner.click('#archived')
            owner.fill('#message','延遲回傳')
            owner.click('form button')
            owner.wait_for_function('() => !!streamGate')
            owner.click('[data-thread="'+second+'"]')
            owner.wait_for_function('() => !busy')
            assert owner.input_value('#message')=='第二份草稿'
            slow.set()
            owner.wait_for_function('''async id=>(await api("history",{conversation:id})).items.some(
                t=>t.question==="延遲回傳"&&t.reply.answer)''',arg=first)
            assert owner.evaluate('cid')==second and not owner.locator('#out article').count()
            owner.click('#archived')
            owner.click('[data-thread="'+first+'"]')
            owner.wait_for_selector('#out article:has-text("延遲回傳")')
            assert not owner.input_value('#message') and len(seen)==count+2
            print('Switch mid-stream, same receipt, no replay PASS')
            other=browser.new_page()
            login(other)
            other.click('[data-thread="'+first+'"]')
            other.wait_for_function("() => !busy && activeThread()?.model==='alpha/write'")
            other.on('dialog',lambda dialog:dialog.dismiss())
            other.select_option('#model','')
            other.wait_for_function("() => !busy && !activeThread().model")
            owner.click('#resume')
            owner.wait_for_function("() => !busy && !activeThread().model")
            assert owner.input_value('#model')=='' and owner.evaluate('currentChatRoute()')=='demo'
            assert len(seen)==count+2
            owner.fill('#message','新來源')
            owner.click('form button')
            owner.wait_for_function('() => !busy')
            assert len(seen)==count+3 and seen[-1]['model']=='demo'
            other.close()
            print('Cross-device default reset and next route PASS')
            browser.close()
            print('Mobile smoke passed')
    finally:
        p.terminate()
        p.wait()
        mock.shutdown()

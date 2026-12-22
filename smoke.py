"""Optional UI test. Uses temporary data and a loopback model double."""
import http.server
import os
import json
import threading
import tempfile
import subprocess
import sys
from playwright.sync_api import sync_playwright

seen=[]
class Model(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"choices":[{"message":{"content":"demo answer"}}],"model":"demo"}')

with tempfile.TemporaryDirectory() as d, http.server.HTTPServer(('127.0.0.1',3425),Model) as mock:
    threading.Thread(target=mock.serve_forever,daemon=True).start()
    p=subprocess.Popen([sys.executable,'hub.py'],stdout=subprocess.PIPE,text=True,
                       env=dict(os.environ,DOCK_HOME=d,MAGPIE_MODEL='demo',RECALL_DB='',MNEME_DB='',MAGPIE_KEY='',DOCK_REPO=''))
    try:
        token=p.stdout.readline().split()[-1]
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
            page=browser.new_page(viewport={'width':360,'height':780})
            page.set_default_timeout(3000)
            page.goto('http://127.0.0.1:8435/')
            page.fill('#key','wrong')
            page.click('form button')
            page.wait_for_selector('#note:has-text("連線失敗")')
            page.fill('#key',token)
            page.click('text=記憶')
            page.fill('textarea','private search')
            page.click('form button')
            page.wait_for_selector('pre:has-text("disabled")')
            page.click('text=聊天')
            for msg in ['你好','繼續']:
                page.fill('textarea',msg)
                page.click('form button')
                page.wait_for_selector('#note:has-text("demo")')
            assert len(seen[-1]['messages'])==3 and 'private search' not in str(seen)
            page.click('text=草稿')
            page.fill('#repo','owner/project')
            page.fill('#sha','c'*40)
            page.fill('textarea','check docs')
            page.click('form button')
            page.wait_for_selector('pre:has-text("DRAFT")')
            page.click('text=工單')
            page.click('form button')
            page.wait_for_selector('pre:has-text("DRAFT")')
            assert page.evaluate('document.body.scrollWidth<=360')
            browser.close()
            print('Mobile smoke passed')
    finally:
        p.terminate()
        p.wait()
        mock.shutdown()

"""Two Chromium contexts on a disposable Hub. No external requests."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_app import AppTest
from playwright.sync_api import sync_playwright,expect
import socket,os,tempfile
d=Path(sys.argv[1]).resolve()
d.mkdir(exist_ok=True,parents=True)
with tempfile.TemporaryDirectory() as home, sync_playwright() as pw:
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    with AppTest().managed(Path(home),port) as (instance,key):
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM'))
        def client(width):
            page=browser.new_page(viewport={'width':width,'height':820},has_touch=width<600,color_scheme="dark" if width<600 else "light")
            page.set_default_timeout(10000)
            page.goto(f'http://127.0.0.1:{port}/app/{instance}',wait_until='load')
            page.locator('#key').fill(key)
            page.locator('#openInbox').click()
            return page
        mobile=client(360)
        expect(mobile.locator('#qrStatus')).to_contain_text('還沒有')
        mobile.locator('#qrNew').tap()
        mobile.locator('#qrRows input').fill('社區換書')
        mobile.locator('#qrRows textarea').fill('週末換書志工招募')
        mobile.locator('#qrRows button').last.tap()
        expect(mobile.locator('#qrStatus')).to_contain_text('PENDING')
        token=mobile.locator('#qrStatus').inner_text().split()[-1]
        desktop=client(1380)
        desktop.locator('#qrRows button').first.click()
        expect(desktop.locator('#qrStatus')).to_contain_text(token)
        doc=d/'public/writing.md'
        body=doc.read_text() if doc.is_file() else '請志工攜帶兩本書參加交換。'
        style=desktop.locator('#qrRows pre').evaluate('(p)=>getComputedStyle(p).backgroundColor')
        assert style=='rgb(241, 245, 243)',style
        desktop.locator('#qrRows textarea').fill(body)
        desktop.get_by_text('儲存文件新版本',exact=True).click()
        expect(desktop.locator('#qrStatus')).to_contain_text('DONE')
        expect(desktop.locator('#qrIndex button[aria-current]')).to_have_count(1)
        desktop.locator('#qrIndex button').first.click()
        expect(desktop.locator('#qrRows textarea')).to_have_value(body)
        desktop.locator('#inboxDesk').screenshot(path=d/'desktop.png')
        mobile.locator('#qrRefresh').tap()
        mobile.locator('#qrRows button').first.tap()
        expect(mobile.locator('#qrRows textarea')).to_have_value(body)
        expect(mobile.locator('#qrStatus')).to_contain_text(token)
        expect(mobile.locator('#qrIndex')).not_to_be_visible()
        assert mobile.locator('#inboxDesk').evaluate('(e)=>e.scrollWidth<=e.clientWidth')
        mobile.locator('#inboxDesk').screenshot(path=d/'narrow.png')
        mobile.locator('#qrRows textarea').fill('未存的中文')
        mobile.once('dialog',lambda dialog:dialog.dismiss())
        mobile.keyboard.press('Escape')
        expect(mobile.locator('#qrRows textarea')).to_have_value('未存的中文')
        print('Both contexts read the same document',flush=True)
        desktop.bring_to_front()
        with desktop.expect_download(timeout=8000) as item:
            desktop.locator('#inboxDesk').get_by_text('下載 Markdown',exact=True).click()
        item.value.save_as(d/'document.md')
        assert body in (d/'document.md').read_text(encoding='utf8')
        desktop.get_by_text('讀取上一版',exact=True).click()
        expect(desktop.locator('#qrStatus')).to_contain_text('PENDING')
        print('Two browser contexts, same ID, document, download, prior version PASS',token)
        desktop.locator('#qrClose').click()
        with desktop.expect_response(lambda resp:resp.request.post_data_json.get('op')=='conversations'
                                     if resp.request.method=='POST' else False):
            desktop.locator('#resume').click()
        expect(desktop.locator('#topics option')).to_have_count(0)
        desktop.locator('#topic').fill('MnemeDock.QR2/Inbox')
        desktop.locator('#edit').click()
        desktop.locator('#script').fill('同名的一般企劃')
        desktop.locator('#save').click()
        expect(desktop.locator('#project')).to_contain_text('版本 1')
        desktop.locator('#close').click()
        desktop.locator('#openInbox').click()
        desktop.locator('#qrRows button').first.click()
        expect(desktop.locator('#qrStatus')).to_contain_text(token)
        expect(desktop.locator('#qrRows textarea')).to_have_value(body)
        print('Reserved inbox hidden; independent same-title studio save PASS')
        browser.close()

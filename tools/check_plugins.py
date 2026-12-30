"""Exercise the real connection dialog on loopback with disposable host grants."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
PROGRAM="""
import hub,continuity,dock_registry
with hub.ledger() as db:
    c=continuity.create(db,'fixture','f'*32)
def verified(*args):
    assert args==('gh','api','--hostname','github.com','repos/example/demo/commits/HEAD','--jq','.sha')
    return 'e'*40
hub.run=verified
hub.serve()
"""
dest=Path(sys.argv[1])
dest.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    env=dict(HOME=tmp,DOCK_HOME=tmp,DOCK_TEST_PORT='0',DOCK_OPERATOR_ADMIN='yes',
             DOCK_REPO='example/demo',DOCK_API_BASE='http://127.0.0.1:1/v1',PATH=os.defpath)
    p=subprocess.Popen([sys.executable,'-B','-c',PROGRAM],cwd=ROOT,env=env,stdout=subprocess.PIPE,text=True)
    try:
        url,_,token=p.stdout.readline().split()
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
        for width in [1440,1024,390]:
            page=browser.new_page(viewport=dict(width=width,height=850),has_touch=width==390)
            page.on('dialog',lambda d:d.accept())
            page.on('pageerror',lambda e:print(type(e).__name__,str(e)[:80]))
            page.set_default_timeout(4500)
            page.goto(url)
            def open_tab():
                page.fill('#key',token)
                page.click('#resume')
                page.wait_for_function('() => !busy && !!host')
                page.locator('#mobileLink' if width==390 else '#connections').click()
                page.get_by_role('button',name='宿主插件').press('Enter')
                expect(page.locator('.plugin-grid article')).to_have_count(5)
            open_tab()
            card=page.locator('.plugin-grid article[data-id=orca]')
            def action(label):
                b=card.get_by_role('button',name=label,exact=True)
                if width==390:b.tap()
                else:b.press('Enter')
            card.locator('summary').first.press('Enter')
            for label in ['登記專案','綁定對話']:
                field=card.get_by_label(label,exact=True)
                assert field.evaluate("e=>getComputedStyle(e.closest('label')).textDecorationLine")=='none'
            action('核對版本')
            expect(card).to_contain_text('e'*40)
            page.screenshot(path=str(dest/f'bind-{width}.png'),mask=[page.locator('#key')],mask_color='#eef0ed')
            action('初始化／綁定')
            expect(card).to_contain_text('已綁定')
            card.locator('summary').first.press('Enter')
            page.fill('#orca-host','bad')
            action('測試')
            expect(page.locator('#host-live')).to_have_text('主機不符')
            page.reload()
            open_tab()
            action('測試')
            expect(card).to_contain_text('待套用')
            action('套用')
            expect(card).to_contain_text('已套用')
            page.reload()
            open_tab()
            expect(card).to_contain_text('已套用')
            card.scroll_into_view_if_needed()
            assert page.locator('dialog[open]').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
            page.screenshot(path=str(dest/f'plugins-{width}.png'),mask=[page.locator('#key')],mask_color='#eef0ed')
            action('停用')
            expect(card).to_contain_text('已停用')
            action('回復')
            expect(card).to_contain_text('已套用')
            action('撤銷')
            expect(card).to_contain_text('已撤銷')
            page.close()
            print(width,'PASS')
        browser.close()
    finally:
        p.terminate()
        p.wait(timeout=6)

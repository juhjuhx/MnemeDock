"""僅向本機 Magpie 查詢一次目錄；不傳登入資料、模型訊息或文件。"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
# Restrict even the host test process to one local catalog request.
PROGRAM="""
import http.client,hub
request=http.client.HTTPConnection.request
calls=[]
def restricted(self,method,url,*args,**kw):
    if (self.host,self.port,method,url)!=('127.0.0.1',3425,'GET','/v1/models') or calls or args or kw:
        raise PermissionError('catalog only')
    calls.append(1)
    return request(self,method,url)
http.client.HTTPConnection.request=restricted
hub.serve()
"""


def check(model):
    if not re.fullmatch('[A-Za-z0-9._:/-]{1,120}',model):
        raise ValueError('指定一個已授權的公開模型 ID')
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(HOME=tmp,DOCK_TEST_PORT='0',DOCK_HOME=tmp,DOCK_OPERATOR_ADMIN='yes',
                 PATH=os.defpath,DOCK_AGENT='offline',DOCK_API_BASE='http://127.0.0.1:3425/v1',
                 MAGPIE_MODEL=model,LANG='en_US.UTF-8')
        p=subprocess.Popen([sys.executable,'-B','-c',PROGRAM],env=env,cwd=ROOT,
                           stdout=subprocess.PIPE,text=True)
        try:
            address,_,token=p.stdout.readline().split()
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
                page=browser.new_page()
                page.set_default_timeout(8000)
                page.goto(address)
                page.fill('#key',token)
                page.click('#resume')
                page.wait_for_function('() => !busy && !!host')
                page.click('#new')
                page.click('#pick')
                page.get_by_role('button',name='刷新目錄').click()
                page.locator('#operatorModels .op-info:has-text("HTTP 200")').wait_for()
                page.locator('#operatorModels .op-entry').filter(has_text=model).get_by_role(
                    'button',name='選用',exact=True).first.click()
                page.locator('#operatorModels').wait_for(state='hidden')
                page.reload()
                page.fill('#key',token)
                page.click('#resume')
                page.wait_for_function('() => !busy && !!host')
                assert page.evaluate('activeThread().model')==model
                assert page.evaluate('out.childElementCount')==0
                browser.close()
            print('PASS live catalog, saved choice, reload, generation=0')
        finally:
            p.terminate()
            p.wait(timeout=5)


if __name__=='__main__':
    check(sys.argv[1])

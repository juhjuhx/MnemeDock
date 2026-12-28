"""Run local checks at an exact checkout. Live public tests require explicit opt in."""
import argparse
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT)
parser=argparse.ArgumentParser()
parser.add_argument('target',choices='unit integration macos android windows linux ios e2e all'.split())
parser.add_argument('--live',action='store_true',help='使用公開查詢、GitHub CLI 與指定 Magpie 免費模型')
parser.add_argument('--output',type=Path)
args=parser.parse_args()
if args.live and (not args.output or args.target not in ('all','e2e')):
    parser.error('--live 需要 e2e 或 all 及工作樹外 --output')
if args.output and args.output.resolve().is_relative_to(ROOT):
    parser.error('測試輸出請放在工作樹外')
sha=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
print(sha,flush=True)
with tempfile.TemporaryDirectory() as home:
    env=dict(os.environ,DOCK_HOME=home,DOCK_API_BASE='http://127.0.0.1:1/v1')
    for key in ('DOCK_AGENT','OPENAI_API_KEY','MAGPIE_API_KEY','DOCK_API_KEY','DOCK_ALLOW_REVIEW','QR2_LIVE','TEST_PHONE'):
        env.pop(key,None)

    def run(*params,**extra):
        print('執行',params[0],flush=True)
        subprocess.run([sys.executable,*params],env=dict(env,**extra),check=True)

    def verify(target):
        if target=='unit':
            run('-m','unittest','-b')
        elif target=='integration':
            run('smoke.py','--http-only')
            run('smoke.py')
            run('tools/check_desk.py',str(args.output or Path(home)/'desk'))
        elif target=='e2e':
            if platform.system()=='Darwin':
                run('app/check_existing.py')
                if env.get('TEST_APK'):
                    run('app/check_existing.py',TEST_PHONE='1',QR2_LIVE='1' if args.live else '0')
                else:
                    print('Android 掃碼 NOT_EXECUTED · 未提供 TEST_APK')
            else:
                print('Mac 原生驗收 NOT_EXECUTED')
            if args.live:
                run('tools/real_work.py','--live','--output',str(args.output))
            else:
                print('真實外呼 NOT_EXECUTED')
        else:
            run('app/build.py',target)
            if target=='macos':
                run('app/build.py','verify')
            print('安裝及啟動證據請另對照同 SHA 的 Native client 工作流程')
    if args.target=='all':
        verify('unit')
        verify('integration')
        native={'Darwin':['macos'],'Linux':['linux'],'Windows':['windows']}.get(platform.system(),[])
        if env.get('ANDROID_HOME'):
            native.append('android')
        if platform.system()=='Darwin' and Path('/Applications/Xcode.app').exists():
            native.append('ios')
        for target in ('macos','windows','linux','android','ios'):
            if target in native:
                verify(target)
            else:
                print(target,'NOT_EXECUTED · 需要對應工具鏈')
        verify('e2e')
    else:
        verify(args.target)

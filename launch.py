"""MnemeDock single-user setup. Only non-secret choices persist."""
import getpass
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.parse
import webbrowser
import socket
import time
import shutil
import sqlite3

URL='http://127.0.0.1:8435/'
FIELDS=('DOCK_API_BASE','MAGPIE_MODEL','MAGPIE_REVIEW_MODEL','MAGPIE_BUILD_MODEL',
        'DOCK_PROVIDER','DOCK_AGENT','DOCK_REPO','DOCK_ALLOW_REVIEW','WEB_SEARCH_ENABLED','DOCK_SEARCH','DOCK_MODELS','DOCK_LOCAL_VECTORS','DOCK_COLLECTION','RECALL_DB','MNEME_DB')


def endpoint(base):
    u=urllib.parse.urlsplit(base)
    if (u.username is not None or u.password is not None or not u.hostname or u.query
            or u.fragment or '\\' in base or not base.isascii() or any(c.isspace() for c in base)
            or not (u.scheme=='https' or (u.scheme=='http' and u.hostname=='127.0.0.1'))):
        raise ValueError('API 只接受 HTTPS 或 http://127.0.0.1，不含密鑰或參數')
    return base.rstrip('/')+'/chat/completions'


def tunnel(host):
    if not re.fullmatch(r'[a-zA-Z0-9_][\w.-]*@[a-zA-Z0-9][\w.-]*',host,re.ASCII):
        raise ValueError('SSH 請填 user@host')
    return ['ssh','-N','-o','ExitOnForwardFailure=yes','-o','ServerAliveInterval=30',
            '-L','127.0.0.1:8435:127.0.0.1:8435',host]


def setup():
    if input('1 主機（預設） / 2 連回主機 > ').strip()=='2':
        host=input('SSH user@host > ').strip()
        tunnel(host)
        return {'ssh':host}
    base=input('聊天 API base [http://127.0.0.1:3425/v1] > ').strip() or 'http://127.0.0.1:3425/v1'
    endpoint(base)
    cfg={'DOCK_API_BASE':base}
    cfg['MAGPIE_MODEL']=input('聊天模型 ID（如 group/chat） > ').strip()
    cfg['DOCK_REPO']=input('可讀 GitHub owner/repo（選填） > ').strip()
    if cfg['MAGPIE_MODEL'] and input('沿用此模型給 OpenCode 和審查？[Y/n] ').lower()!='n':
        cfg.update(MAGPIE_REVIEW_MODEL=cfg['MAGPIE_MODEL'],MAGPIE_BUILD_MODEL=cfg['MAGPIE_MODEL'],
                   DOCK_AGENT='opencode',DOCK_PROVIDER='magpie')
    else:
        cfg['MAGPIE_REVIEW_MODEL']=input('審查模型 ID（選填） > ').strip()
        cfg['MAGPIE_BUILD_MODEL']=input('施工模型 ID，不含 provider（選填） > ').strip()
        cfg['DOCK_AGENT']='codex' if input('施工 CLI [opencode/codex] > ').strip()=='codex' else 'opencode'
        cfg['DOCK_PROVIDER']=input('OpenCode provider [magpie] > ').strip() or 'magpie'
    cfg['DOCK_ALLOW_REVIEW']='yes' if cfg['DOCK_REPO'] and cfg['MAGPIE_REVIEW_MODEL'] and input('允許逐次確認後傳送 PR 至上述 API？[y/N] ').lower()=='y' else 'no'
    cfg['DOCK_MODELS']=input('聊天可切換的其他模型 ID（逗號分隔，選填） > ').strip()
    search=input('搜尋 [Enter 免費多來源 / 1 維基 / 2 Brave / 3 本機 SearXNG / 0 關閉] > ').strip()
    cfg.update(WEB_SEARCH_ENABLED='0' if search=='0' else '1',
               DOCK_SEARCH={'1':'wiki','2':'brave','3':'searx'}.get(search,'free'))
    if input('連接既有本機記憶庫？[y/N] ').lower()=='y':
        cfg['RECALL_DB']=input('SymHost recall.db 路徑（選填） > ').strip()
        cfg['MNEME_DB']=input('Mnemosyne SQLite 路徑（選填） > ').strip()
        cfg['DOCK_COLLECTION']=input('Qdrant 集合名（選填，需本機 Ollama） > ').strip()
        cfg['DOCK_LOCAL_VECTORS']='1' if input('將近期 64 筆對話交給本機 Ollama 建向量？[y/N] ').lower()=='y' else '0'
    cfg['ask_key']=input('啟動時詢問 API 金鑰？[y/N] ').lower()=='y'
    return cfg


def status(folder,cfg):
    while True:
        print('\033[2J\033[HMnemeDock   '+time.strftime('%H:%M:%S')+'   Ctrl+C 離開')
        for name,port in [('UI',8435),('Magpie',3425),('Ollama',11434),('Qdrant',6333)]:
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.25):
                    state='listening'
            except OSError:
                state='offline'
            print(f'{name:10} {port:5}  {state}')
        print('CLI',*[name for name in ('opencode','codex','gh','ssh') if shutil.which(name)])
        if 'ssh' not in cfg:
            path=folder/'orders.sqlite'
            if path.is_file():
                from contextlib import closing
                with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
                    print('工單',dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state')))
                    print('對話輪數',db.execute('SELECT count(*) FROM turns').fetchone()[0])
        if '--status' in sys.argv:
            return
        time.sleep(3)


def main():
    if sys.version_info<(3,11):
        raise SystemExit('Python 3.11+ required')
    folder=Path(os.getenv('DOCK_HOME','~/.mneme-dock')).expanduser().resolve()
    if {'--export-personal','--import-personal'} & set(sys.argv[1:]):
        import portable
        try:
            return portable.main(folder,sys.argv[1:])
        except (ValueError,OSError,sqlite3.Error) as exc:
            raise SystemExit(f'資料未轉入，請核對來源與新目錄 ({exc})') from exc
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=folder/'profile.json'
    if {'--status','--watch'} & set(sys.argv):
        return status(folder,json.loads(path.read_text(encoding='utf8')) if path.exists() else {})
    if not path.exists() or '--setup' in sys.argv:
        cfg=setup()
        tmp=path.with_suffix('.new')
        tmp.write_text(json.dumps(cfg,indent=2),encoding='utf8')
        tmp.replace(path)
    cfg=json.loads(path.read_text(encoding='utf8'))
    if cfg.get('ssh'):
        cmd=tunnel(cfg['ssh'])
        print('登入 SSH 後開啟',URL,'登入碼見主機。關閉視窗即中斷。')
        with subprocess.Popen(cmd) as proc:
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                webbrowser.open(URL)
                proc.wait()
            raise SystemExit(proc.returncode)
    if '--enable-search' in sys.argv:
        cfg.update(WEB_SEARCH_ENABLED='1',DOCK_SEARCH='free')
        path.write_text(json.dumps(cfg,indent=2),encoding='utf8')
    for key in FIELDS:
        if key in cfg:
            os.environ[key]=cfg[key]
    endpoint(os.environ['DOCK_API_BASE'])
    if '--index-memory' in sys.argv:
        import hub
        if not any(os.getenv(k) for k in ('RECALL_DB','MNEME_DB')):
            raise ValueError('Set up a memory source first')
        print('全部已設定來源將切段送至本機 Ollama，向量保存在 orders.sqlite。')
        if input('輸入 INDEX 確認 > ')=='INDEX':
            with hub.ledger() as db:
                print(hub.studio.index_memory(db),'段')
        return
    if '--handoff' in sys.argv:
        os.environ["DOCK_HOME"]=str(folder)
        import handoff
        os.chdir(Path(__file__).resolve().parent)
        return handoff.start()
    # Never forward a previous local gateway secret to a replacement endpoint.
    if cfg.get('ask_key'):
        os.environ['MAGPIE_KEY']=getpass.getpass('本次 API key > ')
    elif os.environ['DOCK_API_BASE']!='http://127.0.0.1:3425/v1':
        os.environ.pop('MAGPIE_KEY',None)
    if cfg.get('DOCK_SEARCH')=='brave' and not os.getenv('BRAVE_SEARCH_KEY'):
        os.environ['BRAVE_SEARCH_KEY']=getpass.getpass('Brave Search API key > ')
    import hub
    if {'--work','--arm'} & set(sys.argv):
        with hub.ledger() as db:
            jobs=db.execute("SELECT id,payload FROM jobs WHERE state='REQUESTED' ORDER BY rowid LIMIT 20").fetchall()
        for i,(job_id,raw) in enumerate(jobs,1):
            job=json.loads(raw)
            print(i,job['repo'],job['base'][:10],json.dumps(job['goal'][:90],ensure_ascii=False))
        key=input('待處理序號或完整工單 ID > ').strip()
        queued=key.isdecimal() and len(key)<4 and 1<=int(key)<=len(jobs)
        if queued:
            key=jobs[int(key)-1][0]
        workspace=Path(input('獨立 dock/ 工作區的絕對路徑 > ').strip()).expanduser()
        if not workspace.is_absolute():
            raise ValueError('Expected absolute workspace')
        os.environ["DOCK_HOME"]=str(folder)
        os.chdir(workspace)
        return hub.launch(key,direct=True,queued=queued,armed='--arm' in sys.argv,
                          share_patch='--share-patch' in sys.argv)
    hub.serve(browser=True)


if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as err:
        print('啟動失敗',type(err).__name__, '請確認設定、SSH、工作區及 8435 埠。')
        input('Enter 結束')
        sys.exit(1)

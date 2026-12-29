"""MnemeDock single-user setup. Only non-secret choices persist."""
import getpass
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.parse
import webbrowser
import time
import sqlite3

URL='http://127.0.0.1:8435/'
FIELDS=('DOCK_API_BASE','MAGPIE_MODEL','MAGPIE_REVIEW_MODEL','MAGPIE_BUILD_MODEL',
        'DOCK_PROVIDER','DOCK_AGENT','DOCK_DRAFT_WORKERS','DOCK_REPO','DOCK_ALLOW_REVIEW','WEB_SEARCH_ENABLED','DOCK_SEARCH','DOCK_MODELS','DOCK_LOCAL_VECTORS','DOCK_COLLECTION','RECALL_DB','MNEME_DB')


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


def build_id():
    root=Path(__file__).resolve().parent
    stamp=root/'REVISION'
    if stamp.is_file():
        value=stamp.read_text().strip()
        if re.fullmatch('[a-f0-9]{40}',value):
            return value
    try:
        head=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],
                                     stderr=subprocess.DEVNULL,text=True,timeout=2).strip()
        if re.fullmatch('[a-f0-9]{40}',head):
            return head
    except (OSError,subprocess.SubprocessError):
        pass
    import hashlib
    return hashlib.sha256(b''.join((root/f).read_bytes() for f in
                          ('launch.py','hub.py','index.html'))).hexdigest()[:16]


def port_number():
    return int(os.environ.get('DOCK_TEST_PORT','8435'))


def probe(folder,port):
    """只讀隨機實例識別碼，不送登入碼或模型憑證。"""
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=1)
    try:
        conn.request('GET','/mneme-version')
        response=conn.getresponse()
        line=response.read(160).decode('ascii')
        if response.status==200 and re.fullmatch(r'MnemeDock/1 [0-9a-f]{16,40} [0-9a-f]{32}',line):
            _,version,instance=line.split()
            marker=folder/'.hub-instance'
            if marker.is_file() and not marker.is_symlink() and marker.read_text()==line:
                return 'ours',version,instance
            return 'other',version,None
    except ConnectionRefusedError:
        return 'offline',None,None
    except (OSError,UnicodeError,http.client.HTTPException):
        pass
    finally:
        conn.close()
    return 'occupied',None,None


def route_status(cfg):
    if cfg.get('DOCK_API_BASE','').rstrip('/')!='http://127.0.0.1:3425/v1':
        return '未探測（非本機預設路由）'
    conn=http.client.HTTPConnection('127.0.0.1',3425,timeout=1)
    try:
        conn.request('GET','/v1/models')
        response=conn.getresponse()
        if response.status in (401,403):
            return 'HTTP 可達，清單需授權'
        if response.status==200:
            rows=json.loads(response.read(2000000))['data']
            ids={r['id'] for r in rows}
            return '清單可讀，'+ '、'.join(
                label+('已列出' if cfg.get(key) in ids else '未確認')
                for label,key in [('聊天路由','MAGPIE_MODEL'),('施工路由','MAGPIE_BUILD_MODEL')])
        return 'HTTP '+str(response.status)+'，路由未確認'
    except (OSError,ValueError,TypeError,KeyError,http.client.HTTPException):
        return '未取得有效回應'
    finally:
        conn.close()


def manage(folder,stop=False):
    port=port_number()
    state,version,instance=probe(folder,port)
    if state=='offline':
        if stop:
            print('此入口未啟動')
        return stop
    if state!='ours':
        raise SystemExit(f'{port} 已由其他服務、舊版或其他資料目錄使用，未開頁、未停止任何程序。')
    if version!=build_id():
        raise SystemExit(f'執行中版本 {version} 與本入口不同，請使用原版入口管理。')
    if stop:
        # 本機私有目錄內的單次請求，不對 HTTP 或 SSH 開放停止 API。
        marker=folder/('.stop-'+instance)
        if not marker.exists():
            marker.touch(mode=0o600,exist_ok=False)
        for _ in range(50):
            time.sleep(.1)
            if not (folder/'.hub-instance').exists():
                print('已停止本 Hub，沒有停止模型閘道。')
                return True
        marker.unlink(missing_ok=True)
        raise SystemExit('尚未確認停止，請檢查原主機視窗。')
    print('沿用已啟動的 Hub',version,'登入碼請看原主機視窗。')
    webbrowser.open(f'http://127.0.0.1:{port}/')
    return True


def status(folder,cfg):
    port=port_number()
    while True:
        state,version,_=probe(folder,port)
        if state=='occupied' and port==8435 and legacy_page():
            version='104757c（首頁比對）'
            state='legacy'
        print('入口版本',build_id())
        print('Hub',port,{'legacy':'舊版','ours':'同一資料目錄','other':'其他資料目錄','offline':'離線',
                         'occupied':'其他服務或舊版，身分未確認'}[state],version or '')
        print('Magpie',route_status(cfg),'· 不代表真模型已生成或額度可用')
        if '--status' in sys.argv:
            return
        time.sleep(3)


def legacy_page():
    """只讀已知舊版首頁。未切換正式入口前，不替它啟動任何服務。"""
    import hashlib
    conn=http.client.HTTPConnection('127.0.0.1',8435,timeout=2)
    try:
        conn.request('GET','/')
        response=conn.getresponse()
        digest=hashlib.sha256(response.read(500000)).hexdigest()
        if response.status==200 and digest=='53241a89109b021345682673cee87a50042efef6069df325ec1dbb53f8d9870f':
            return True
    except (OSError,http.client.HTTPException):
        pass
    finally:
        conn.close()
    return False


def open_current():
    if legacy_page():
        print('已辨認現行版 104757c 首頁，請使用原主機視窗的登入碼。')
        webbrowser.open(URL)
        return
    raise SystemExit('8435 離線或不是預期的舊版，未開頁。請先確認埠和正式入口。')


def preview():
    if set(sys.argv[1:])-{'--preview','--stop','--status'}:
        raise SystemExit('隔離入口僅提供開啟、狀態與停止。')
    home=Path.home()/'.mneme-dock-preview'
    if home.is_symlink() or any((home/name).is_symlink() for name in ('orders.sqlite','.hub-lock','.hub-instance')):
        raise SystemExit('拒絕連結至其他資料目錄。')
    home.mkdir(mode=0o700,exist_ok=True)
    for name in list(os.environ):
        if name.startswith(('DOCK_','MAGPIE_')) or name in FIELDS:
            os.environ.pop(name,None)
    os.environ.update(DOCK_HOME=str(home),DOCK_TEST_PORT='18435',DOCK_READ_ONLY='yes',
                      DOCK_API_BASE='http://127.0.0.1:1/v1',MAGPIE_MODEL='合成資料 · 唯讀')
    print('隔離驗收 · 18435 · 唯讀 · 不呼叫模型或代理')
    if '--status' in sys.argv:
        return status(home,{})
    if not manage(home,'--stop' in sys.argv):
        import hub
        hub.serve(browser=True)


def main():
    if sys.version_info<(3,11):
        raise SystemExit('Python 3.11+ required')
    if '--preview' in sys.argv:
        return preview()
    if sys.argv[1:]==['--open-current']:
        return open_current()
    folder=Path(os.getenv('DOCK_HOME','~/.mneme-dock')).expanduser().resolve()
    if {'--export-personal','--import-personal'} & set(sys.argv[1:]):
        import portable
        try:
            return portable.main(folder,sys.argv[1:])
        except (ValueError,OSError,sqlite3.Error) as exc:
            raise SystemExit(f'資料未轉入，請核對來源與新目錄 ({exc})') from exc
    path=folder/'profile.json'
    if {'--status','--watch'} & set(sys.argv):
        return status(folder,json.loads(path.read_text(encoding='utf8')) if path.exists() else {})
    if '--stop' in sys.argv:
        manage(folder,True)
        return
    if not sys.argv[1:] and (not path.exists() or not json.loads(path.read_text()).get('ssh')):
        if manage(folder):
            return
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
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
    try:
        hub.serve(browser=True)
    except OSError as exc:
        import errno
        if exc.errno!=errno.EADDRINUSE or not manage(folder):
            raise


if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as err:
        print('啟動失敗',type(err).__name__, '請確認設定、SSH、工作區及 8435 埠。')
        input('Enter 結束')
        sys.exit(1)

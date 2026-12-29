"""One request on an OS-checked TCP connection. No credential in argv, files or logs."""
import hashlib
import re
import sqlite3
import socket
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import time

PYTHON = '/Library/Frameworks/Python.framework/Versions/3.14/Resources/Python.app/Contents/MacOS/Python'
# SHA256(concat(SHA256(module))) in MODULES order. R7 predates portal.
MODULES = 'hub launch capabilities ledger policy dispatch portal lab workspace'.split()
BUILDS = {
    '104757ca': ('15719143d16cd139d6835289001acf6928e99d67fe4c659e2ff97f6957e1dc43',
                 '53241a89109b021345682673cee87a50042efef6069df325ec1dbb53f8d9870f'),
    '1a9c9e48': ('a8dad85d32a9bebccbcf7873b49389644b8423af25db1ec206fb253f78bcab57',
                 'a785d2d3079ad1dc644148aed4a7a27af25aeaad801eee937169a4b9585daa52'),
}


def require(ok):
    if not ok:
        raise ValueError('untrusted host')


def lines(*cmd):
    return subprocess.check_output(cmd, text=True, timeout=3, stderr=subprocess.DEVNULL).splitlines()


class UnverifiedSSH(Exception):
    pass


class Host:
    def __init__(self, port=8435, directory=None):
        self.port = port
        self.address = f'127.0.0.1:{port}'
        self.fixture = directory is not None
        self.root = directory or Path.home()/'Desktop/MnemeDock-R7/deploy/mneme-host'

    def owner(self):
        fields = lines('/usr/sbin/lsof', '-nP', '-a', '-u', str(os.getuid()),
                       '-iTCP:'+str(self.port), '-sTCP:LISTEN', '-Fpcn')
        if 'cssh' in fields:
            raise UnverifiedSSH
        require([s for s in fields if s.startswith(('n','c'))] == ['cPython','n'+self.address])
        pid, = [s[1:] for s in fields if s.startswith('p')]
        require(pid.isdecimal() and int(pid)>1)
        paths = lines('/usr/sbin/lsof','-nP','-a','-p',pid,'-d','cwd,txt','-Fn')
        require(paths[:2]==['p'+pid,'fcwd'] and paths[3:5]==['ftxt','n'+PYTHON])
        cwd=paths[2][1:]
        require(cwd in (str(self.root),str(Path.home())))
        command,=lines('/bin/ps','-ww','-p',pid,'-o','command=')
        require(self.accepts(command,cwd))
        stamp, = lines('/bin/ps','-p',pid,'-o','lstart=')
        start = time.mktime(time.strptime(stamp.strip(),'%a %b %d %H:%M:%S %Y'))
        revision=self.verify_files(start,pid,stamp)
        self.identity=dict(pid=int(pid),started=stamp,command=command,cwd=cwd,revision=revision)
        return self.identity

    def accepts(self,command,cwd):
        if self.fixture:
            return cwd==str(self.root) and command==PYTHON+' -B fixture.py'
        if command==PYTHON+' -B hub.py':
            return cwd==str(self.root)
        return cwd in (str(Path.home()),str(self.root)) and command in {
            PYTHON+flags+str(self.root/'launch.py') for flags in (' ',' -B ',' -EsB ')}

    def verify_files(self,start,pid=None,stamp=None):
        require(self.root.resolve()==self.root and self.root.stat().st_uid==os.getuid())
        # Cache the verified revision only inside this process and only until
        # any source identity, inode, metadata or listener changes.
        paths=[self.root/(n+'.py') for n in MODULES]+[self.root/'index.html']
        def stamp_file(path):
            if not path.exists(): return None
            st=path.lstat()
            return (st.st_ino,st.st_size,st.st_ctime_ns,st.st_mtime_ns)
        snapshot=(pid,stamp,tuple(map(stamp_file,paths)))
        if getattr(self,'verified',None)==snapshot:
            return self.identity["revision"]
        digest = hashlib.sha256()
        for name in MODULES:
            path = self.root/(name+'.py')
            if name=='portal' and not path.exists():
                continue
            st = path.stat()
            require(not path.is_symlink() and st.st_uid==os.getuid() and st.st_size<2000000)
            require(self.fixture or max(st.st_mtime, st.st_ctime) < start)
            data = path.read_bytes()
            if self.fixture and name=='hub':
                data = data.replace(self.address.encode(),b'127.0.0.1:8435')
            digest.update(hashlib.sha256(data).digest())
        revision, = [r for r,(d,_) in BUILDS.items() if d==digest.hexdigest()]
        page = self.root/'index.html'
        require(page.stat().st_size<=150000 and not page.is_symlink())
        require(hashlib.sha256(page.read_bytes()).hexdigest()==BUILDS[revision][1])
        require(tuple(map(stamp_file,paths))==snapshot[2])
        if pid: self.verified=snapshot
        return revision

    def request(self, identity, path, body=None, key=None, read_only=False):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        try:
            conn.connect()
            # Authenticate this accepted socket, not a second connection to the same port.
            peer = 'n'+self.address+'->127.0.0.1:'+str(conn.sock.getsockname()[1])
            require(self.owner()==identity)
            require(peer in lines('/usr/sbin/lsof','-nP','-a','-p',str(identity['pid']),
                                  '-iTCP:'+str(self.port),'-sTCP:ESTABLISHED','-Fn'))
            conn.auto_open = 0
            conn.sock.settimeout(180 if key else 5)
            headers = {'Origin':'http://'+self.address,'Content-Type':'application/json'}
            if key:
                headers['Authorization'] = key
            conn.request('GET' if body is None else 'POST', path, body, headers)
            response = conn.getresponse()
            require(response.version==10 and response.status in (200,400,403))
            require(self.owner()==identity)
            kind = response.headers.get_content_type()
            if path=='/':
                require(response.status==200 and kind=='text/html')
                page = response.read(150001)
                require(hashlib.sha256(page).hexdigest()==BUILDS[identity['revision']][1])
                return page
            if not key:
                require(response.status==403 and kind=='text/html')
                return
            require(response.status!=200 or kind in ('application/json','application/x-ndjson'))
            if read_only:
                require(response.status==200 and kind=='application/json')
                data=response.read(8000001)
                require(len(data)<=8000000 and self.owner()==identity)
                return json.loads(data)
            print(response.status,kind,flush=True)
            while chunk := response.read1(65536):
                sys.stdout.buffer.write(chunk)
                sys.stdout.buffer.flush()
            require(self.owner()==identity)
        finally:
            conn.close()


def supervise(host):
    """Launch only an intact installed deployment. Reply exclusively over a private pipe."""
    import fcntl,select
    folder=Path.home()/'.mneme-dock'
    config=folder/'profile.json'
    database=folder/'orders.sqlite'
    if not all(p.is_file() and not p.is_symlink() for p in (config,database)):
        sys.exit(14)
    # Serialize starts across App instances, without a second store or daemon.
    with config.open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:
            host.verify_files(float('inf'))
        except (ValueError,OSError):
            sys.exit(15)
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            try:
                sock.bind(('127.0.0.1',host.port))
            except OSError:
                identity=host.owner()
                print(json.dumps([identity,None]))
                return
        cfg=json.load(lock)
        if cfg.get('ssh') or cfg.get('ask_key') or cfg.get('DOCK_SEARCH')=='brave':
            sys.exit(14)
        with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as db:
            if db.execute("SELECT 1 FROM jobs WHERE state LIKE '%RUN%' LIMIT 1").fetchone():
                sys.exit(16)
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='gates'").fetchone():
                if db.execute("SELECT 1 FROM gates WHERE phase IN ('WAITING','APPROVED') LIMIT 1").fetchone():
                    sys.exit(16)
        env=dict(HOME=str(Path.home()),DOCK_HOME=str(folder),BROWSER='/usr/bin/true %s',
                 PATH='/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin')
        child=subprocess.Popen(['/Library/Frameworks/Python.framework/Versions/3.14/bin/python3','-EsB',
                                host.root/'launch.py'],env=env,cwd=Path.home(),start_new_session=True,
                               stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        if not select.select([child.stdout],[],[],15)[0]:
            sys.exit(17)
        first=child.stdout.readline(256)
        match=re.fullmatch(rb'http://127[.]0[.]0[.]1:8435/ +Login: ([A-Za-z0-9_-]{32})\n',first)
        if not match: sys.exit(17)
        identity=host.owner()
        require(identity['pid']==child.pid)
        host.request(identity,'/')
        host.request(identity,'/api',b'{"op":"models"}')
        print(json.dumps([identity,match[1].decode()]))


def main():
    host = Host() if len(sys.argv)==1 else Host(int(sys.argv[1]),Path(sys.argv[2]))
    packet = json.load(sys.stdin.buffer)
    if packet=={'supervise':True} and not host.fixture:
        supervise(host)
        return
    identity = host.owner()
    if not packet:
        page = host.request(identity,'/')
        host.request(identity,'/api',b'{"op":"models"}')
        print(json.dumps(identity),flush=True)
        sys.stdout.buffer.write(page)
        return
    require(packet['identity']==identity)
    key, body = packet['request']
    require(isinstance(key,str) and key and isinstance(body,str) and 0<len(body.encode())<=3000000)
    obj=json.loads(body)
    if obj['op'] in ('studio','desk'):
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        import inbox
        # The deployed R7/R8 Studio uses raw topic names. Only the desk
        # adapter below may access the reserved project namespace.
        if obj['op']=='studio' and inbox.reserved(obj.get('topic')):
            print(403,'application/json',flush=True)
            sys.stdout.buffer.write(b'{}')
            return
    if obj['op']=='desk':
        def studio(query):
            return host.request(identity,'/api',inbox.pack(query).encode(),key,read_only=True)
        try:
            result=inbox.Inbox(studio).dispatch(obj,inbox.execute)
            code=200
        except (PermissionError,ValueError,KeyError,TypeError):
            result,code={},400
        print(code,'application/json',flush=True)
        sys.stdout.buffer.write(inbox.pack(result).encode())
        return
    if obj['op']=='models':
        host.request(identity,'/api',b'{"op":"models"}')
    host.request(identity,'/api',body.encode(),key)


if __name__=='__main__':
    try:
        main()
    except UnverifiedSSH:
        sys.exit(12)
    except Exception:
        sys.exit(13)

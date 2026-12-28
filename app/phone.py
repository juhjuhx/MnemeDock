"""Mac-only, session-bound, scoped adapter. Control messages use inherited pipes."""
import hashlib
import http.server
import json
import os
from pathlib import Path
import secrets
import ssl
import subprocess
import sys
import threading
import time


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Pairing:
    def __init__(self, root, read):
        root.mkdir(mode=0o700,parents=True,exist_ok=True)
        if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
            raise PermissionError()
        cert, key = root/'cert.pem',root/'key.pem'
        self.file=root/'device'
        for path in (self.file,cert,key):
            if path.is_symlink() or (path.exists() and (not path.is_file() or path.stat().st_uid!=os.getuid())):
                raise PermissionError()
            if path.exists():
                path.chmod(0o600)
        renew = not cert.exists() or not key.exists() or subprocess.run(
            ['/usr/bin/openssl','x509','-in',str(cert),'-checkend','60','-noout'],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=4).returncode!=0
        if renew:
            self.file.unlink(missing_ok=True)
            config = root/'tls.cnf'
            config.write_text('[req]\ndistinguished_name=dn\nx509_extensions=ext\n[dn]\n'
                              '[ext]\nsubjectAltName=IP:127.0.0.1\nbasicConstraints=critical,CA:FALSE\n'
                              'extendedKeyUsage=serverAuth\n')
            subprocess.run(['/usr/bin/openssl','req','-new','-x509','-nodes','-newkey','rsa:2048',
                            '-sha256','-days','365','-subj','/CN=MnemeDock','-config',str(config),
                            '-keyout',str(key),'-out',str(cert)],check=True,timeout=15,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            key.chmod(0o600)
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.context.load_cert_chain(cert,key)
        self.pin = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
        self.lock = threading.Lock()
        self.deadline = 0
        self.code = ''
        self.read = read

    def invite(self):
        with self.lock:
            self.code = secrets.token_hex(24)
            self.deadline = time.monotonic()+60
            return 'MD2:'+self.pin+':'+self.code

    def revoke(self):
        with self.lock:
            self.deadline = 0
            self.file.unlink(missing_ok=True)

    def handle(self,path,token,obj):
        with self.lock:
            if path=='/pair' and time.monotonic()<self.deadline and secrets.compare_digest(self.code,token):
                self.deadline = 0
                self.code = ''
                device = secrets.token_hex(32)
                temp = self.file.with_suffix('.new')
                temp.write_text('MD2:'+digest(device))
                temp.chmod(0o600)
                temp.replace(self.file)
                return {'device':device}
            if not self.file.exists() or not isinstance(obj,dict):
                raise PermissionError()
            saved=self.file.read_text()
            writable=secrets.compare_digest(saved,'MD2:'+digest(token))
            if not writable and not secrets.compare_digest(saved,digest(token)):
                raise PermissionError()
            if path=='/capture' and writable:
                from inbox import capture_fields
                return self.read(dict(op='capture',**capture_fields(obj)))
            if path!='/read':
                raise PermissionError()
            op = obj.get('op')
            if op=='inbox' and writable:
                return self.read(dict(op='inbox',before=obj.get('before',0)))
            if op not in ('topics','history','jobs'):
                raise PermissionError()
            query = {'op':op}
            if op=='history':
                if not isinstance(obj.get('topic'),str):
                    raise PermissionError()
                query['topic']=obj['topic']
            return self.read(query)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        try:
            length = int(self.headers.get('Content-Length',0))
            auth = self.headers.get('Authorization','')
            if not 0<length<=100000 or not auth.startswith('Bearer ') or self.headers.get('Origin'):
                raise PermissionError()
            result = self.server.pairing.handle(self.path,auth[7:],json.loads(self.rfile.read(length)))
            if self.path=="/pair" and self.server.notify:
                print("paired",flush=True)
            data = json.dumps(result,ensure_ascii=False).encode()
            self.send_response(200)
        except PermissionError:
            self.send_response(403)
            data = b'{}'
        except Exception:
            self.send_response(503)
            data = b'{}'
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Server(http.server.HTTPServer):
    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(5)
        return self.pairing.context.wrap_socket(sock,server_side=True),addr

    def handle_error(self,*args):
        pass


def serve(pairing,port=19436):
    server = Server(('127.0.0.1',port),Handler)
    server.notify = port==19436
    server.pairing = pairing
    return server


def main():
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import local_host, inbox
    os.umask(0o077)
    session=json.loads(sys.stdin.buffer.readline())
    host=local_host.Host() if len(sys.argv)==2 else local_host.Host(int(sys.argv[2]),Path(sys.argv[3]))
    identity=session['identity']
    local_host.require(identity==host.owner())

    def studio(obj):
        return host.request(identity,'/api',inbox.pack(obj).encode(),session['login'],read_only=True)
    book=inbox.Inbox(studio)
    def read(query):
        if query['op']=='inbox':
            return book.list(query['before'])
        if query['op']=='capture':
            return book.capture(query)
        result=host.request(identity,'/api',json.dumps(query).encode(),session['login'],read_only=True)
        if query['op']=='history':
            return [{'question':r['question'],'answer':r['reply'].get('answer') or r['reply'].get('status','')} for r in result]
        if query['op']=='jobs':
            rows=[]
            for r in result:
                receipt=json.loads(r['receipt'] or '{}')
                rows.append(dict(id=r['id'],state=r['state'],goal=json.loads(r['payload']).get('goal',''),
                                 receipt={k:receipt[k] for k in ('exit_code','duration_s','tracked_diff','status','result','summary') if k in receipt}))
            return rows
        return result

    state=Pairing(Path(sys.argv[1]),read)
    with serve(state) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        print('ready',flush=True)
        for line in sys.stdin.buffer:
            if line==b'invite\n':
                print(state.invite(),flush=True)
            elif line==b'cancel\n':
                with state.lock:
                    state.deadline=0


if __name__=='__main__':
    main()

"""Run on macOS from a checkout with R7/R8 history. No live service or credentials."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import build
import json
import local_host

SERVER = """
import socket,sys
from http.server import ThreadingHTTPServer
server=ThreadingHTTPServer(('127.0.0.1',int(__import__('os').environ.get('FIXTURE_PORT',0))),None)
port=server.server_port
assert port not in (3425,8435,19435)
from pathlib import Path
# Adapt only the fixed Host / Origin port, retaining the actual handler.
p=Path('hub.py')
p.write_text(p.read_text().replace('127.0.0.1:8435','127.0.0.1:'+str(port)))
import hub
def isolated(event,args):
    if event in ('socket.connect','subprocess.Popen','os.system'):
        raise PermissionError('offline test')
sys.addaudithook(isolated)
class Fixture(hub.UI):
    def do_POST(self):
        if Path('wrong-api').exists():
            return self.send('{}')
        return super().do_POST()
server.RequestHandlerClass=Fixture
server.key=b'synthetic'
with hub.ledger() as db:
    db.execute("INSERT INTO turns(id,topic,question,result) VALUES(?,?,?,?)",
               ('sample','test','probe','{"answer":"synthetic"}'))
print(port,flush=True)
server.serve_forever()
"""

def verify():
    original=build.run
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        def run(*args,**kwargs):
            if args[0]=='swiftc':
                args=(*args,'-D','EXISTING_TEST')
            if kwargs.get('timeout')!=90:
                return original(*args,**kwargs)
            for sha in ['1a9c9e483c5f25191253af6a788a062e11919ba2','104757caa266d0d66f6473255d2b14a2b5ee9858']:
                phone=os.getenv('TEST_PHONE')=='1'
                if phone and sha.startswith('1a9'): continue
                work=root/sha
                work.mkdir()
                files=subprocess.check_output(['git','ls-tree','--name-only',sha],text=True)
                for name in files.splitlines():
                    if name.endswith('.py') or name in ('index.html','dock.svg','app.webmanifest'):
                        (work/name).write_bytes(subprocess.check_output(['git','show',sha+':'+name]))
                env=dict(PATH=os.environ['PATH'],HOME=str(work),DOCK_HOME=str(work),DOCK_AGENT='offline')
                (work/'fixture.py').write_text(SERVER)
                env['TEST_ROOT']=str(work.resolve())
                with subprocess.Popen([sys.executable,'-B','fixture.py'],cwd=work,env=env,
                                      stdout=subprocess.PIPE,text=True) as proc:
                    try:
                        port=int(proc.stdout.readline())
                        if phone:
                            from check_phone import exercise
                            exercise(args,work,dict(env,TEST_PORT=str(port),TEST_REV=sha[:8],TEST_PHONE='1'))
                            return
                        subprocess.run(args,env=dict(env,TEST_PORT=str(port),TEST_REV=sha[:8],
                                                     TEST_EVIDENCE=os.getenv("TEST_EVIDENCE","")),check=True,timeout=65)
                        guard=local_host.Host(port,work.resolve())
                        old=guard.owner()
                        for name in ('wrong-api','hub.py'):
                            test=work/name
                            saved=test.read_bytes() if test.exists() else None
                            test.write_bytes((saved or b'')+b'\n#A')
                            bad=subprocess.run(args,env=dict(env,TEST_PORT=str(port),TEST_REV=sha[:8]),timeout=65)
                            assert bad.returncode==7,(name,bad.returncode)
                            if saved is None:
                                test.unlink()
                            else:
                                test.write_bytes(saved)
                            print(name,'blocked with original HTML')
                        page=(work/'index.html').read_bytes()
                        (work/'index.html').write_text('<html>wrong listener</html>')
                        bad=subprocess.run(args,env=dict(env,TEST_PORT=str(port),TEST_REV=sha[:8]),timeout=65)
                        assert bad.returncode==7, bad.returncode
                        print('mismatched page blocked')
                        (work/'index.html').write_bytes(page)
                        with sqlite3.connect(work/'orders.sqlite') as db:
                            assert db.execute("SELECT state,receipt FROM jobs").fetchall()==[('DRAFT',None)]
                            assert db.execute('SELECT count(*) FROM turns').fetchone()==(1,)
                        print(sha[:8],'single DB + one draft PASS')
                    finally:
                        proc.terminate()
                        proc.wait(timeout=4)
                # Bind a new process to the very same port, with the same source.
                env["FIXTURE_PORT"]=str(port)
                replacement = SERVER.replace("INSERT INTO turns","INSERT OR IGNORE INTO turns")
                (work/'fixture.py').write_text(replacement)
                with subprocess.Popen([sys.executable,'-B','fixture.py'],cwd=work,env=env,
                                      stdout=subprocess.PIPE,text=True) as proc:
                    try:
                        assert int(proc.stdout.readline())==port
                        assert guard.owner()['pid']!=old['pid']
                        packet = dict(identity=old,request=['synthetic','{"op":"models"}'])
                        result=subprocess.run([sys.executable,'-I','-S','-B',local_host.__file__,
                                               str(port),str(work.resolve())],
                                              input=json.dumps(packet),text=True,capture_output=True,timeout=10)
                        assert result.returncode==13 and not result.stdout
                        print('replaced listener blocked')
                    finally:
                        proc.terminate()
                        proc.wait(timeout=4)
        build.run=run
        try:
            build.mac(root,None,True)
        finally:
            build.run=original

if __name__=='__main__':
    verify()

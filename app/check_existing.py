"""Run on macOS from a checkout with R7/R8 history. No live service or credentials."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import build

SERVER = """
import socket,sys
from http.server import ThreadingHTTPServer
server=ThreadingHTTPServer(('127.0.0.1',0),None)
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
server.RequestHandlerClass=hub.UI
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
                work=root/sha
                work.mkdir()
                files=subprocess.check_output(['git','ls-tree','--name-only',sha],text=True)
                for name in files.splitlines():
                    if name.endswith('.py') or name in ('index.html','dock.svg','app.webmanifest'):
                        (work/name).write_bytes(subprocess.check_output(['git','show',sha+':'+name]))
                env=dict(PATH=os.environ['PATH'],HOME=str(work),DOCK_HOME=str(work),DOCK_AGENT='offline')
                with subprocess.Popen([sys.executable,'-B','-s','-c',SERVER],cwd=work,env=env,
                                      stdout=subprocess.PIPE,text=True) as proc:
                    try:
                        port=int(proc.stdout.readline())
                        subprocess.run(args,env=dict(env,TEST_PORT=str(port),TEST_REV=sha[:8],
                                                     TEST_EVIDENCE=os.getenv("TEST_EVIDENCE","")),check=True,timeout=35)
                        (work/'index.html').write_text('<html>wrong listener</html>')
                        bad=subprocess.run(args,env=dict(env,TEST_PORT=str(port),TEST_REV=sha[:8]),timeout=35)
                        assert bad.returncode==7, bad.returncode
                        print('mismatched page blocked')
                        with sqlite3.connect(work/'orders.sqlite') as db:
                            assert db.execute("SELECT state,receipt FROM jobs").fetchall()==[('DRAFT',None)]
                            assert db.execute('SELECT count(*) FROM turns').fetchone()==(1,)
                        print(sha[:8],'single DB + one draft PASS')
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

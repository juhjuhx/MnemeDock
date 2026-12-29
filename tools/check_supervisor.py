"""M1 only. Reserve the idle production port for disposable official-launcher copies."""
from pathlib import Path
import json, os, shutil, signal, socket, sqlite3, subprocess, sys, tempfile, time

root=Path.home()/'Desktop/MnemeDock-R7/deploy/mneme-host'
script=Path('app/local_host.py').resolve()
with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp).resolve()
    dest=home/'Desktop/MnemeDock-R7/deploy/mneme-host'
    dest.mkdir(parents=True)
    for f in list(root.glob('*.py'))+[root/'index.html']:
        shutil.copyfile(f,dest/f.name)
    folder=home/'.mneme-dock'
    folder.mkdir(mode=0o700)
    cfg=folder/'profile.json'
    shutil.copyfile(Path.home()/'.mneme-dock/profile.json',cfg)
    original=cfg.read_bytes()
    db=sqlite3.connect(folder/'orders.sqlite')
    db.execute('create table jobs(id TEXT PRIMARY KEY,payload TEXT,state TEXT,receipt TEXT)')
    db.execute('create table turns(id TEXT PRIMARY KEY,topic TEXT,question TEXT,result TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP)')
    db.execute("insert into turns(id,topic,question,result) values('1','test','synthetic','{}')")
    db.commit()

    def call(obj,code=0):
        p=subprocess.run([sys.executable,'-ISB',script],input=json.dumps(obj).encode(),capture_output=True,
                         timeout=22,env=dict(HOME=str(home),PATH='/usr/bin:/bin'))
        assert p.returncode==code,(p.returncode,code)
        return p.stdout

    start={'supervise':True}
    with socket.socket() as fake:
        fake.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        fake.bind(('127.0.0.1',8435))
        fake.listen()
        call(start,13)
    print('wrong listener rejected')
    for i in range(2):
        time.sleep(1.2)
        ident,secret=json.loads(call(start))
        assert ident['command'].endswith(str(dest/'launch.py')) and secret
        try:
            assert json.loads(call(start))==[ident,None]
            reply=call(dict(identity=ident,request=[secret,json.dumps(dict(op='history',topic='test'))]))
            assert b'synthetic' in reply and secret.encode() not in reply
            print('start, attach, readback',i+1)
        finally:
            os.kill(ident['pid'],signal.SIGTERM)
    (dest/'hub.py').write_text('changed')
    call(start,15)
    assert cfg.read_bytes()==original and db.execute('select count(*) from jobs').fetchone()==(0,)
    print('changed source refused, configuration identical, no jobs')

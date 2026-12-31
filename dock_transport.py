"""Local stdio companion. Authenticate the listener before disclosing task text."""
import hmac
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import stat

HOSTS = ('paseo','mirasim','orca','alma','magpie')


def home():
    root = Path(os.getenv('DOCK_HOME','~/.mneme-dock')).expanduser()
    st = root.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise PermissionError
    return root


def grant(name):
    if name not in HOSTS:
        raise ValueError
    path = home()/('plugin-'+name+'.json')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)) as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise PermissionError
        return json.load(f)


def sign(key, prefix, data):
    return hmac.digest(bytes.fromhex(key),prefix+data,'sha256').hex()


def call(name,args):
    host = json.loads(Path(__file__).with_name('pin.json').read_text())['host']
    g = grant(host)
    port = int(os.getenv('DOCK_BRIDGE_TEST_PORT','8435'))
    conn = http.client.HTTPConnection('127.0.0.1',port,timeout=4)
    nonce = secrets.token_hex(24)
    try:
        for payload in (None, [name,args]):
            raw = json.dumps([host,nonce,payload]).encode()
            conn.request('POST','/bridge/v1',raw,{'X-Dock':sign(g['key'],b'client',raw)})
            res = conn.getresponse()
            data = res.read(65537)
            if res.status != 200 or len(data)>65536 or not hmac.compare_digest(
                    sign(g['key'],nonce.encode(),data),res.getheader('X-Dock','')):
                raise PermissionError
            if not payload and (not conn.sock or res.will_close):
                raise PermissionError
            if payload is None:
                hello=json.loads(data)
                challenge=hello.get('challenge') if isinstance(hello,dict) else None
                if not isinstance(challenge,str) or not re.fullmatch('[0-9a-f]{48}',challenge):
                    raise PermissionError
                nonce=challenge
        return json.loads(data)
    finally:
        conn.close()

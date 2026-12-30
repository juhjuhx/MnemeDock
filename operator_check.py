"""主機端單次 OpenCode 合成驗收。不可接受使用者內容或一般派工。"""
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
import threading
import time

import dispatch
import operator_probe
import operator_sources
from operator_proof import validated_session

MODEL='kilo/nvidia/nemotron-3.5-super-vl:free'
PROMPT='Reply with exactly DOCK_ACK. No tools. No additional text.'


def preflight():
    if (os.getenv('DOCK_CHECK_MODEL')!=MODEL or os.getenv('DOCK_READ_ONLY')=='yes'
            or os.getenv('DOCK_API_BASE','http://127.0.0.1:3425/v1').rstrip('/')!='http://127.0.0.1:3425/v1'):
        raise ValueError('固定檢查模型與端點未核准')
    conn=http.client.HTTPConnection('127.0.0.1',3425,timeout=4)
    try:
        conn.request('GET','/v1/models')
        with conn.getresponse() as response:
            if response.status!=200:
                raise ValueError('無法核對模型目錄')
            data=json.loads(response.read(2_000_001))
        match=[x for x in data['data'] if x.get('id')==MODEL]
        if len(match)!=1 or any(str(match[0].get('pricing',{}).get(k)) not in ('0','0.0')
                                for k in ('completion','prompt')):
            raise ValueError('無法核對免費標示')
    finally:
        conn.close()
    binary=shutil.which('opencode')
    if not binary or not Path(binary).is_absolute():
        raise ValueError('缺少 OpenCode')
    return binary


class Once(BaseHTTPRequestHandler):
    """Only one inference request per operation, regardless of CLI retries."""
    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def log_message(self,*args):
        pass

    def do_POST(self):
        if self.path!='/v1/chat/completions' or self.headers.get('Authorization')!='Bearer '+self.server.key:
            return self.send_error(403)
        if self.server.calls:
            return self.send_error(409)
        self.connection.settimeout(8)
        try:
            size=int(self.headers.get('Content-Length',0))
            if not 0<size<1024*1024:
                raise ValueError
            body=json.loads(self.rfile.read(size))
            if body['model']!=MODEL or body.get('stream') is not True:
                raise ValueError
        except (TypeError,ValueError,KeyError):
            return self.send_error(400)
        # The diagnostic accepts no repository text, client-supplied context or tool definitions.
        payload=dict(model=MODEL,messages=[dict(role='user',content=PROMPT)],stream=True,max_tokens=128)
        peer=http.client.HTTPConnection('127.0.0.1',3425,timeout=75)
        self.server.calls+=1
        try:
            peer.request('POST','/v1/chat/completions',json.dumps(payload),{'Content-Type':'application/json'})
            with peer.getresponse() as response:
                self.server.http=response.status
                if response.status!=200:
                    return self.send_error(400)
                self.send_response(200)
                self.send_header('Content-Type','text/event-stream')
                self.end_headers()
                deadline=time.monotonic()+75
                for line in response:
                    if time.monotonic()>deadline:
                        return
                    if line.startswith(b'data:') and line[5:].strip()!=b'[DONE]':
                        reported=json.loads(line[5:]).get('model')
                        if reported:
                            self.server.models.add(reported)
                    self.wfile.write(line)
        except (OSError,ValueError,http.client.HTTPException):
            return
        finally:
            peer.close()


def invoke(binary):
    with tempfile.TemporaryDirectory() as home,HTTPServer(('127.0.0.1',0),Once) as server:
        server.calls=0
        server.http=None
        server.models=set()
        server.key=secrets.token_hex(24)
        url='http://127.0.0.1:%s/v1'%server.server_port
        provider=dict(npm='@ai-sdk/openai-compatible',name='Magpie',
                      options=dict(baseURL=url,apiKey=server.key),models={MODEL:dict(name=MODEL)})
        route='magpie/'+MODEL
        config=dict(provider=dict(magpie=provider),model=route,small_model=route,
                    enabled_providers=['magpie'],permission={'*':'deny'},autoupdate=False,share='disabled')
        env=dict(HOME=home,TMPDIR=home,PATH=os.defpath+':/opt/homebrew/bin',LANG='en_US.UTF-8',
                 OPENCODE_CONFIG_CONTENT=json.dumps(config),OPENCODE_DISABLE_AUTOUPDATE='1',
                 OPENCODE_DISABLE_DEFAULT_PLUGINS='1',OPENCODE_DISABLE_CLAUDE_CODE='1')
        # Bound the parent wait even if a client stalls before completing its headers.
        server.timeout=0.25
        done=threading.Event()
        def serve():
            while not done.is_set():
                server.handle_request()
        thread=threading.Thread(target=serve,daemon=True)
        thread.start()
        session=code=None
        try:
            result=subprocess.run([binary,'run','--standalone','--format','json','--model',route],
                                  input=PROMPT.encode(),cwd=home,env=env,stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL,timeout=100)
            code=result.returncode
            session=validated_session(result.stdout,code)
        except (OSError,subprocess.SubprocessError):
            pass
        finally:
            done.set()
            thread.join(6)
        ok=not thread.is_alive() and session and server.calls==1 and server.http==200 and server.models=={MODEL}
        return dict(adapter='opencode',status='VERIFIED' if ok else 'UNKNOWN',exit_code=code,
                    session=session,model=MODEL,model_match=server.models=={MODEL},http=server.http,
                    gateway_calls=server.calls,answer='DOCK_ACK' if ok else None)


def envelope(cid,operation):
    return dict(worker='opencode',diagnostic='fixed-ack-v1',goal=PROMPT,provider='magpie',
                build_route=MODEL,budget='一次免費標示路由',conversation=cid,operation=operation,
                repo='synthetic/empty',base='0'*40)


def submit(hub,cid,operation):
    with hub.ledger() as db:
        db.execute('BEGIN IMMEDIATE')
        hub.continuity.storage(db,cid)
        hub.continuity.validate(operation)
        if not operator_probe.enabled(db,'opencode') or not operator_sources.usable(db,MODEL):
            raise ValueError('已停用')
        return hub._insert_draft(db,envelope(cid,operation))


def run_approved(hub,key,approve):
    with hub.ledger() as db:
        row=dispatch.inspect(db,key)['job']
        if not row or not dispatch.intact(db,key):
            raise ValueError
        spec=json.loads(row['payload'])
        if spec!=envelope(spec['conversation'],spec['operation']):
            raise ValueError
        if row['state']!='DRAFT':
            return row
    binary=preflight()
    if approve(key,spec) is not True:
        return row
    with hub.ledger() as db:
        db.execute('BEGIN IMMEDIATE')
        if (not operator_probe.enabled(db,'opencode') or not operator_sources.usable(db,MODEL)
                or not dispatch.intact(db,key)):
            raise ValueError
        if not db.execute("""UPDATE jobs SET state='UNKNOWN_EXTERNAL_STATE'
                          WHERE id=? AND state='DRAFT' AND receipt IS NULL""",(key,)).rowcount:
            return dispatch.inspect(db,key)['job']
        dispatch.record(db,key,'APPROVED')
        dispatch.record(db,key,'LAUNCH_INTENT')
    receipt=invoke(binary)
    phase='TURN_ENDED' if receipt['status']=='VERIFIED' else 'UNKNOWN_EXTERNAL_STATE'
    with hub.ledger() as db:
        if db.execute("""UPDATE jobs SET state=?,receipt=? WHERE id=? AND receipt IS NULL
                     AND state='UNKNOWN_EXTERNAL_STATE'""",(phase,hub.pack(receipt),key)).rowcount:
            dispatch.record(db,key,phase)
        return dispatch.inspect(db,key)['job']

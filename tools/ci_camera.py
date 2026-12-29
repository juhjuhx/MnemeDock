"""Disposable CI camera. Activate a fresh 60-second invitation only when guest is ready."""
import os
import ipaddress
from pathlib import Path
import secrets
import sys
import tempfile
import time

import qrcode
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.phone import Pairing,serve

if os.environ.get('GITHUB_ACTIONS')!='true':
    sys.exit('CI emulator only')
base=Path(os.environ['RUNNER_TEMP'])
with tempfile.TemporaryDirectory() as folder:
    state=Pairing(Path(folder),lambda query:['CI-QR4'] if query=={'op':'topics'} else [])
    code=secrets.token_hex(24)
    camera=Image.new('RGB',(1280,960),'white')
    qr=qrcode.make('MD3:10.0.2.2:'+state.pin+':'+code).convert('RGB')
    camera.paste(qr.resize((310,310),Image.Resampling.NEAREST),(165,325))
    camera.save(base/'camera.png')
    (base/'camera-ready').touch()
    for _ in range(480):
        if (base/'activate').exists():
            break
        time.sleep(1)
    else:
        sys.exit('guest boot timeout')
    with serve(state) as server:
        # Emulator NAT maps 10.0.2.2 to this runner's loopback. No adb reverse.
        server.link=state.invited=ipaddress.IPv4Interface('127.0.0.1/8')
        state.code=code
        state.deadline=time.monotonic()+60
        server.serve_forever()

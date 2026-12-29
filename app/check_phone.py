"""Opt-in synthetic test with an isolated, disposable emulator and a QR image camera."""
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import time
import xml.etree.ElementTree as ET


def wait(condition, seconds=45):
    end = time.monotonic()+seconds
    while time.monotonic()<end:
        if condition():
            return
        time.sleep(.35)
    raise TimeoutError('emulator stage')


def exercise(args,work,env):
    sdk=Path(os.environ['ANDROID_SDK_ROOT'])
    apk=Path(os.environ['TEST_APK']).resolve(strict=True)
    serial='emulator-5580'
    package='io.github.juhjuhx.mnemedock.internalqa'
    def adb(*args):
        return subprocess.check_output(['adb','-s',serial,*args],timeout=15,stderr=None if args[0]=="install" else subprocess.DEVNULL)

    def ui():
        adb('shell','uiautomator','dump','/sdcard/qr.xml')
        return ET.fromstring(adb('exec-out','cat','/sdcard/qr.xml'))

    def find(title,tap=False):
        matches=[]
        def visible():
            # The first-use explanation also contains 設定. Only tap a live control.
            matches[:] = [node for node in ui().iter('node')
                          if title in node.get('text','') and
                          (not tap or (node.get('clickable')=='true' and node.get('enabled')=='true'))]
            return bool(matches)
        try:
            wait(visible,20)
        except TimeoutError:
            raise RuntimeError('Missing expected screen element: '+title) from None
        if tap:
            x,y,X,Y=map(int,re.findall(r'\d+',matches[0].get('bounds')))
            adb('shell','input','tap',str((x+X)//2),str((y+Y)//2))

    def launch():
        adb('shell','am','start','-W','-n',package+'/.Phone')
        time.sleep(1)

    assert serial.encode() not in subprocess.check_output(['adb','devices'])

    mac=None
    emu=None
    try:
        camera=work/'phone/camera.png'
        import numpy,cv2
        camera.parent.mkdir(mode=0o700)
        cv2.imwrite(str(camera),numpy.full((960,1280,3),255,dtype=numpy.uint8))
        avd=work/'devices'
        guest=avd/'qr.avd'
        guest.mkdir(parents=True)
        (avd/'qr.ini').write_text(f'path={guest}\ntarget=android-33\n')
        (guest/'config.ini').write_text('AvdId=qr\nabi.type=arm64-v8a\nhw.cpu.arch=arm64\nhw.cpu.ncore=2\n'
            'hw.gpu.enabled=yes\nhw.ramSize=2048\nhw.lcd.width=720\nhw.lcd.height=1280\nhw.lcd.density=320\n'
            'hw.camera.back=emulated\nhw.camera.front=none\nimage.sysdir.1=system-images/android-33/default/arm64-v8a/\ntag.id=default\n')
        cmd=[sdk/'emulator/emulator','-avd','qr','-port','5580','-no-window','-no-snapshot',
             '-no-audio','-gpu','swiftshader','-no-boot-anim','-camera-back','imagefile:'+str(camera)]
        emu=subprocess.Popen(cmd,env=dict(os.environ,ANDROID_HOME=str(sdk),ANDROID_AVD_HOME=str(avd)),
                             stdout=(work/"emulator.log").open("wb"),stderr=subprocess.STDOUT)
        def boot():
            if emu.poll() is not None: raise RuntimeError((work/"emulator.log").read_text()[-600:])
            try: return adb('shell','getprop','sys.boot_completed').strip()==b'1'
            except subprocess.CalledProcessError: return False
        wait(boot,140)
        print('AVD booted',flush=True)
        adb('shell','input','keyevent','82')
        assert not adb('reverse','--list').strip(), 'No test tunnels allowed'
        adb('install','-r','-g',str(apk))
        camera.unlink()
        mac=subprocess.Popen(args,env=env)
        wait(lambda: camera.exists() or mac.poll() is not None,80)
        if mac.poll() is not None: raise RuntimeError("Mac fixture failed")
        # The AVD camera rotates and crops the left part of a landscape image.
        started=time.monotonic()
        image=cv2.imread(str(camera))
        small=cv2.resize(image,(640,480),interpolation=cv2.INTER_NEAREST)
        image[:]=255
        image[240:720,:640]=small
        cv2.imwrite(str(camera),image)
        print('Synthetic QR ready',flush=True)
        launch()
        assert not any('隔離測試版' in n.get('text','') for n in ui().iter('node'))
        find('設定',True)
        find('進入隔離測試版')
        find('取消',True)
        find('掃描 Mac',True)
        print("scan time",int(time.monotonic()-started),flush=True)
        wait((work/'phone/device').exists,max(1,55-(time.monotonic()-started)))
        assert (work/'phone/device').read_text().startswith('MD3:')
        print('Direct private network, no reverse tunnel PASS',flush=True)
        camera.unlink()
        time.sleep(1)
        find('test',True)
        time.sleep(1)
        find('synthetic')
        print('camera scan and history PASS',flush=True)
        adb('shell','am','force-stop',package)
        launch()
        find('工單與回執',True)
        time.sleep(1)
        find('未批准 · DRAFT')
        find('synthetic only')
        with sqlite3.connect(work/'orders.sqlite') as db:
            (job,)=db.execute('SELECT id FROM jobs').fetchall()
            find(job[0])
            # Only the disposable fixture is changed. No approval or executor.
            db.execute('UPDATE jobs SET state=?,receipt=?',('DONE','{"summary":"fixture-complete"}'))
        find('重新整理',True)
        time.sleep(1)
        find('摘要　fixture-complete')
        find(job[0])
        print('Keystore reconnect, same ID, draft and synthetic receipt PASS',flush=True)
        with sqlite3.connect(work/'orders.sqlite') as db:
            db.execute("UPDATE jobs SET state='UNKNOWN_EXTERNAL_STATE',receipt=NULL WHERE id=?",job)
        find('重新整理',True)
        find('未知狀態，請勿重試')
        find(job[0])
        with sqlite3.connect(work/'orders.sqlite') as db:
            assert db.execute('SELECT id,state,receipt FROM jobs').fetchall()==[(job[0],'UNKNOWN_EXTERNAL_STATE',None)]
        print('UNKNOWN read-only refresh PASS',flush=True)
        adb('shell','am','start','-W','-a','android.intent.action.SEND','-t','text/plain',
            '--es','android.intent.extra.TEXT','CommunityBookExchange','-n',package+'/.Phone')
        time.sleep(2)
        # Only the disposable AVD. Rotation must retain the editor, not submit it.
        find('CommunityBookExchange')
        for angle in ('1','0'):
            adb('shell','wm','user-rotation','lock',angle)
            # Use the foreground UI rotation, not a version-specific dumpsys field.
            wait(lambda: ui().get('rotation')==angle,20)
            time.sleep(1)
            find('CommunityBookExchange')
        print('Unsent text retained through landscape and portrait PASS',flush=True)
        find('送交主機批准',True)
        find('確認送交',True)
        time.sleep(3)
        find('PENDING')
        import local_host,sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        import inbox
        host=local_host.Host(int(env['TEST_PORT']),work.resolve())
        owner=host.owner()
        book=inbox.Inbox(lambda obj:host.request(owner,'/api',inbox.pack(obj).encode(),'synthetic',read_only=True))
        item,=book.list()
        assert item['body']=='CommunityBookExchange' and item['status']=='PENDING'
        print('Phone capture → Mac Hub PASS',flush=True)
        adb('shell','am','force-stop',package)
        launch()
        find('收件匣',True)
        find('PENDING')
        find('CommunityBookExchange')
        find('重新整理',True)
        find('PENDING')
        again,=book.list()
        assert (again['id'],again['version'])==(item['id'],item['version'])
        print('Reopen + refresh: one pending item, same ID and version PASS',flush=True)
        if os.getenv('QR2_LIVE')=='1':
            assert item['kind']=='note'
            doc=book.admin(dict(action='run',id=item['id'],version=item['version'],confirmed=True),inbox.execute)
            assert doc['status']=='DONE' and len(doc['result'])>30,doc['status']
            find('重新整理',True)
            time.sleep(2)
            find('DONE',True)
            find(doc['result'].strip()[:12])
            print('Magpie free plan → Android readback PASS',flush=True)
            find('回到收件匣',True)
            time.sleep(2)
        # Populate only the disposable fixture. Exercise page navigation and
        # old-draft submission through the actual paired Android client.
        import workspace
        with sqlite3.connect(work/'orders.sqlite') as fixture:
            seed=inbox.Inbox(lambda query:workspace.plan(fixture,query))
            for n in range(22):
                saved=seed.capture(dict(id='%032x'%(n+1),kind='note',submit=False,
                                        title='Archive%02d'%n,body='archived note'))
                if n==0 or n>=8:
                    seed.dispatch(dict(action='save',id=saved['id'],version=saved['version'],
                                       result='earlier document' if n==0 else '字'*200000))
            assert len(seed.list())==20 and len(seed.list(20))==3
        find('重新整理',True)
        find('較早記錄',True)
        find('DONE · Archive00',True)
        find('earlier document')
        find('回到收件匣',True)
        find('DRAFT · Archive01',True)
        find('送交主機批准',True)
        find('確認送交',True)
        find('PENDING · Archive01')
        find('較新記錄',True)
        find('DONE · Archive21')
        with sqlite3.connect(work/'orders.sqlite') as fixture:
            seed=inbox.Inbox(lambda query:workspace.plan(fixture,query))
            previous=seed.list(20)
            assert len(previous)==3 and previous[0]['id']=='%032x'%2
            assert previous[0]['status']=='PENDING' and previous[1]['result']=='earlier document'
        print('Android inbox page 2: earlier result, same draft submitted once, page 1 PASS',flush=True)
        (work/'revoke').touch()
        wait(lambda: not (work/'phone/device').exists(),12)
        find('重新整理',True)
        time.sleep(1)
        wait(lambda: any('無法連線' in n.get('text','') for n in ui().iter('node')),30)
        print('Mac revocation PASS',flush=True)
        adb('uninstall',package)
    finally:
        if emu is not None and emu.poll() is None:
            try: adb('emu','kill')
            except subprocess.SubprocessError: emu.terminate()
            emu.wait(timeout=25)
        if mac and mac.poll() is None:
            mac.terminate()
            mac.wait(timeout=8)

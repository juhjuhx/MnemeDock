"""Build from a clean native checkout, without reading any user profile."""
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
APP = ROOT / 'app'
OUT = ROOT / 'dist'
VERSION = '0.5.1'
ID = 'io.github.juhjuhx.mnemedock.internalqa'
TOOLS = {}
SHA = subprocess.check_output(['git','rev-parse','HEAD'], text=True).strip()


def run(*cmd, **kwargs):
    try:
        subprocess.run(cmd, check=True, **kwargs)
    except FileNotFoundError as error:
        sys.exit(f'缺少 {error.filename}，請查看 docs/APP.md')


def tool(*cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, check=True)
    except OSError:
        sys.exit(f'缺少 {cmd[0]}，請查看 docs/APP.md')
    TOOLS[Path(cmd[0]).name] = (p.stdout or p.stderr).splitlines()[0]


def mac(tmp, output, qa):
    tool('swiftc','--version')
    tool('python3','--version')
    app = tmp / 'MnemeDock.app'
    contents = app / 'Contents'
    exe = contents / 'MacOS' / 'MnemeDock'
    exe.parent.mkdir(parents=True)
    res = contents / 'Resources'
    host = res / 'host'
    host.mkdir(parents=True)
    for name in ('hub launch dock_registry dock_bridge dock_transport capabilities ledger policy dispatch continuity portal lab workspace operator_sources operator_probe operator_capabilities operator_origin operator_check operator_proof operator_skills operator_notes personal_memory integration_ports dhc_bridge').split():
        shutil.copy(ROOT / (name+'.py'),host)
    shutil.copytree(ROOT/'integrations'/'dhc',host/'integrations'/'dhc')
    for name in ['index.html','app.webmanifest','dock.svg']:
        shutil.copy(ROOT/name,host)
    shutil.copy(APP/'host.py',host)
    (host/'REVISION').write_text(SHA)
    shutil.copy(APP/'connect.html',res)
    shutil.copy(APP/'local_host.py',res)
    shutil.copy(APP/'phone.py',res)
    for f in ('inbox.py','research.py','desk.html'):
        shutil.copy(ROOT/f,res)
    for f in ('inbox.py','desk.html'):
        shutil.copy(ROOT/f,host)
    shutil.copy('LICENSE',res)
    icons = tmp/'dock.iconset'
    icons.mkdir()
    for n in [16,32,128,256,512]:
        for scale in [1,2]:
            suffix = '@2x' if scale == 2 else ''
            run('sips','-z',str(n*scale),str(n*scale),APP/'dock.png','--out',
                icons/f'icon_{n}x{n}{suffix}.png',stdout=subprocess.DEVNULL)
    run('iconutil','-c','icns',icons,'-o',res/'dock.icns')
    with (contents/'Info.plist').open('wb') as f:
        plistlib.dump(dict(CFBundleIconFile='dock',CFBundleIdentifier=ID if qa else 'io.github.juhjuhx.mnemedock.daily',CFBundleVersion='8',CFBundleShortVersionString=VERSION,
            CFBundlePackageType='APPL',CFBundleExecutable='MnemeDock',CFBundleName='MnemeDock',
            NSLocalNetworkUsageDescription='讓已掃碼的手機在同一個私人網路讀取工作台與提交草稿。',
            NSBonjourServices=['_mnemedock._tcp'],
            NSAppTransportSecurity=dict(NSAllowsLocalNetworking=True),NSHighResolutionCapable=True),f)
    run('swiftc','-target','arm64-apple-macos13','-parse-as-library',
        *(['-D','QA','-Onone'] if qa else ['-O']),APP/'Client.swift',APP/'Existing.swift',APP/'Phone.swift',APP/'Verify.swift','-o',exe)
    run('codesign','-s','-','--force',app)
    run('codesign','--verify','--strict',app)
    if qa:
        run(exe,timeout=90)
    else:
        run('ditto','-ck','--keepParent',app,output)


def android(tmp, output):
    import secrets
    import zipfile
    sdk = Path(os.environ.get('ANDROID_HOME','/opt/homebrew/share/android-commandlinetools'))
    bt = sdk/'build-tools/35.0.0'
    jar = sdk/'platforms/android-35/android.jar'
    if not jar.is_file() or not bt.is_dir():
        sys.exit('需要 ANDROID_HOME、platforms;android-35 和 build-tools;35.0.0')
    tool('javac','-version')
    tool(bt/'aapt','version')
    TOOLS['sdk']='35 / 35.0.0'
    src = APP/'android'
    assets = tmp/'assets'
    assets.mkdir()
    shutil.copy('LICENSE',assets)
    shutil.copy(APP/'connect.html',assets)
    import urllib.request
    zxing = tmp/'core.jar'
    if os.getenv('ZXING_JAR'):
        shutil.copy(os.environ['ZXING_JAR'],zxing)
    else:
        urllib.request.urlretrieve('https://repo.maven.apache.org/maven2/com/google/zxing/core/3.5.3/core-3.5.3.jar',zxing)
    if hashlib.sha256(zxing.read_bytes()).hexdigest()!='8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82':
        sys.exit('ZXing 3.5.3 digest mismatch')
    shutil.copy(src/'LICENSE-ZXing',assets)
    raw = tmp/'raw.apk'
    run(bt/'aapt','package','-f','-M',src/'AndroidManifest.xml','-S',src/'res',
        '-A',assets,'-I',jar,'-F',raw)
    run('javac','--release','11','-encoding','UTF-8','-cp',os.pathsep.join(map(str,[jar,zxing])),'-d',tmp,*src.glob('*.java'))
    run(bt/'d8','--release','--min-api','28','--lib',jar,'--output',tmp,zxing,*tmp.rglob('*.class'))
    with zipfile.ZipFile(raw,'a') as z:
        z.write(tmp/'classes.dex','classes.dex')
    aligned = tmp/'aligned.apk'
    run(bt/'zipalign','-f','4',raw,aligned)
    key = tmp/'qa.p12'
    env = dict(os.environ, QA_PASS=secrets.token_hex(20))
    run('keytool','-genkeypair','-keystore',key,'-alias','internalqa','-keyalg','RSA',
        '-keysize','3072','-validity','90','-dname','CN=MnemeDock Internal QA',
        '-storepass:env','QA_PASS',env=env)
    run(bt/'apksigner','sign','--ks',key,'--ks-pass','env:QA_PASS','--out',output,aligned,env=env)
    run(bt/'apksigner','verify','--verbose',output)
    Path(str(output)+'.idsig').unlink(missing_ok=True)

def linux(tmp, output):
    tool('cc','--version')
    tool('pkg-config','--modversion','webkit2gtk-4.1')
    root = tmp/'pkg'
    data = root/'usr/share/mnemedock-qa'
    binary = root/'usr/bin/mnemedock-qa'
    desktop = root/'usr/share/applications'
    for folder in [root/'DEBIAN',binary.parent,data,desktop]:
        folder.mkdir(parents=True)
    for item in [APP/'connect.html',APP/'dock.png',ROOT/'LICENSE']:
        shutil.copy(item,data)
    flags = subprocess.check_output(['pkg-config','--libs','--cflags','webkit2gtk-4.1'],text=True)
    run('cc','-O2','-Wall',APP/'linux.c','-o',binary,*flags.split())
    (desktop/'mnemedock-qa.desktop').write_text("""[Desktop Entry]
Name=MnemeDock QA
Type=Application
Exec=mnemedock-qa
Icon=/usr/share/mnemedock-qa/dock.png
Categories=Office;
""")
    (root/'DEBIAN/control').write_text(f"""Package: mnemedock-qa
Version: {VERSION}
Architecture: amd64
Maintainer: MnemeDock <juhjuhx@users.noreply.github.com>
Depends: libwebkit2gtk-4.1-0, libgtk-3-0t64, libc6
Description: MnemeDock internal QA client for Ubuntu 24.04
""")
    run('dpkg-deb','--root-owner-group','--build',root,output)
    run('dpkg-deb','--info',output)


def windows(tmp, output):
    tool('dotnet','--version')
    nsis = shutil.which('makensis') or Path(os.environ['ProgramFiles(x86)'])/'NSIS/makensis.exe'
    tool(nsis,'/VERSION')
    src = tmp/'src'
    shutil.copytree(APP/'windows',src)
    pub = src/'publish'
    run('dotnet','publish',src/'MnemeDock.csproj','-c','Release','--self-contained','false','-o',pub)
    sdk = Path.home()/'.nuget/packages/microsoft.web.webview2/1.0.2903.40'
    for license_file in sdk.glob('*'):
        if license_file.is_file() and license_file.name.lower().startswith(('license','notice','thirdparty')):
            shutil.copy(license_file,pub/('WebView2-'+license_file.name))
    shutil.copy(APP/'connect.html',pub)
    shutil.copy(ROOT/'LICENSE',pub)
    entries = sorted(pub.rglob('*'),key=lambda p:len(p.parts),reverse=True)
    with (src/'uninstall.nsh').open('w',encoding='utf8') as f:
        for p in entries:
            verb = 'RMDir' if p.is_dir() else 'Delete'
            print(verb, '"$INSTDIR\\'+str(p.relative_to(pub))+'"',file=f)
    run(nsis,'setup.nsi',cwd=src)
    shutil.copy(src/'setup.exe',output)


def ios(tmp, output):
    tool('xcodebuild','-version')
    run('xcodebuild','-project',APP/'MnemeDock.xcodeproj','-target','MnemeDock',
        '-configuration','Release','-sdk','iphonesimulator','ARCHS=arm64',
        'CODE_SIGNING_ALLOWED=NO',f'SYMROOT={tmp}',f'OBJROOT={tmp}/obj')
    bundle = tmp/'Release-iphonesimulator/MnemeDock.app'
    run('codesign','-s','-','--force',bundle)
    run('ditto','-ck','--keepParent',bundle,output)


TARGETS = {
    'macos': ('arm64','app.zip','ad hoc, not notarized', '拖出 .app，停止隔離 Hub 後移除'),
    'android': ('arm64','apk','ephemeral QA key, universal bytecode','核對簽章後側載，移除 QA 包後才換鍵'),
    'ios': ('arm64','app.zip','simulator ad hoc only','解壓後用 simctl install，simctl uninstall 移除'),
    'windows': ('x64','setup.exe','unsigned','執行安裝，從「已安裝的應用程式」移除'),
    'linux': ('x86_64','deb','unsigned','apt install ./檔名.deb，apt remove mnemedock-qa'),
}


def main(target):
    if target == 'verify':
        with tempfile.TemporaryDirectory() as d:
            mac(Path(d),None,True)
        return
    if target not in TARGETS:
        sys.exit('選擇 macos / android / ios / windows / linux / verify')
    arch, ext, signing, install = TARGETS[target]
    if target != 'android' and platform.machine().lower() not in (arch,'amd64' if arch=='x64' else arch):
        sys.exit('需要 '+arch+' 原生 runner')
    if subprocess.check_output(['git','status','--porcelain']).strip():
        sys.exit('請使用乾淨工作樹，以便核對來源')
    variant = 'simulator' if target == 'ios' else 'internalQA'
    name = f'MnemeDock-{VERSION}-{SHA[:8]}-{target}-{arch}-{variant}'
    OUT.mkdir(exist_ok=True)
    output = OUT/(name+'.'+ext)
    with tempfile.TemporaryDirectory() as d:
        if target == 'macos':
            mac(Path(d),output,False)
        else:
            {'linux':linux,'android':android,'ios':ios,'windows':windows}[target](Path(d),output)
    manifest = dict(source=SHA,version=VERSION,platform=target,arch=arch,variant=variant,
        tools=TOOLS,signing=signing,file=output.name,size=output.stat().st_size,
        sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
        package='mnemedock-qa' if target=='linux' else 'io.github.juhjuhx.mnemedock.daily' if target=='macos' else ID,install_remove=install,
        rollback='移除 QA 客戶端，重新安裝已核對的前版。保留 Hub，禁止覆蓋資料庫。')
    (OUT/(name+'.json')).write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
    print(output.name,manifest['sha256'])


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv)==2 else '')

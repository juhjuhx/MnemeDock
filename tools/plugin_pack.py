"""Build the five offline archives from an explicit source allowlist."""
from pathlib import Path
import hashlib
import json
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
NATIVE={'paseo':['paseo-plugin.json','index.client.tsx','index.server.ts','shared/dock.ts'],
        'mira':['.claude-plugin/plugin.json'],'orca':['orca-plugin.json'],
        'alma':['manifest.json','main.js'],'magpie':[]}


def build(output):
    output.mkdir(parents=True,exist_ok=True)
    manifest={}
    sums=[]
    for host,names in NATIVE.items():
        path=output/(host+'.zip')
        with zipfile.ZipFile(path,'w') as z:
            for name in ['dock_bridge.py','dock_transport.py','skills/mnemedock/SKILL.md']:
                z.writestr(zipfile.ZipInfo(name),(ROOT/name).read_bytes())
            for name in ['pin.json','.mcp.json',*names]:
                z.writestr(zipfile.ZipInfo(name),(ROOT/'integrations'/host/name).read_bytes())
            z.writestr(zipfile.ZipInfo('README.md'),(ROOT/'docs/R09-FINAL.md').read_bytes())
            z.writestr(zipfile.ZipInfo('install.py'),(ROOT/'tools/plugin_install.py').read_bytes())
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        manifest[host]=dict(file=path.name,sha256=digest,source=json.loads((ROOT/'integrations'/host/'pin.json').read_text()))
        sums.append(digest+'  '+path.name)
    index=output/'manifest.json'
    index.write_text(json.dumps(manifest,indent=2)+'\n')
    sums.append(hashlib.sha256(index.read_bytes()).hexdigest()+'  manifest.json')
    (output/'SHA256SUMS').write_text('\n'.join(sums)+'\n')


if __name__=='__main__':
    build(Path(sys.argv[1]))

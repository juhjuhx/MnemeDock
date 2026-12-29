"""Validate a single native package and emit non-sensitive per-run evidence."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

folder = Path(os.environ['RUNNER_TEMP']) / 'evidence'
folder.mkdir(exist_ok=True)
source = os.environ['SOURCE']
target = os.environ['TARGET']
receipt = folder/'results.json'
stages = ['build','package','install','launch','smoke','remove']
results = {stage:'NOT_EXECUTED' for stage in stages}
if receipt.exists():
    prior = json.loads(receipt.read_text())
    if prior['source'] != source or prior['target'] != target:
        sys.exit('evidence does not match this run')
    results = prior['stages']


def save():
    receipt.write_text(json.dumps(dict(source=source,target=target,run=os.environ['GITHUB_RUN_ID'],
                                       stages=results),indent=2)+'\n')


def validate():
    if subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()!=source:
        sys.exit('source mismatch')
    manifest, = Path('dist').glob('*.json')
    info = json.loads(manifest.read_text(encoding='utf-8'))
    package = manifest.with_name(info['file'])
    if (info['platform']!=target or info['source']!=source or
        package.stat().st_size!=info['size'] or
        hashlib.sha256(package.read_bytes()).hexdigest()!=info['sha256']):
        sys.exit('package mismatch')
    print('Verified',package.name,info['sha256'])


action = sys.argv[1]
if action=='summary':
    for stage in stages:
        if results[stage]!='PASS':
            results[stage]='FAIL' if os.environ.get('JOB_STATUS')=='failure' else 'BLOCKED'
            break
    save()
    url=os.environ.get('ARTIFACT_URL','')
    with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf-8') as out:
        print(f"### {target} · `{source}`\n\n|階段|結果|\n|---|---|",file=out)
        for name,status in results.items():
            print(f"|{name}|{status}|", file=out)
        print(f"\n[下載同版測試包]({url})" if url else '\n無測試包',file=out)
    print(json.dumps(results))
    if set(results.values())!={'PASS'} or not url:
        sys.exit('incomplete native verification')
else:
    if action not in stages or any(results[s]!='PASS' for s in stages[:stages.index(action)]):
        sys.exit('missing preceding stage')
    if action=='package':
        validate()
    results[action]='PASS'
    save()
    print(target,source,action,'PASS')

"""Local project registry and read-only status adapters. No model dependencies."""
import csv
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time

AGENTS=('opencode','codex','claude','gemini','dsh','orca','devin')
REPO=r'[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+'

def config():
    path=Path(os.getenv('DOCK_HOME','~/.mneme-dock')).expanduser()/'portal.json'
    return json.loads(path.read_text(encoding='utf8')) if path.exists() else {}

def projects():
    result={}
    default=os.getenv('DOCK_REPO')
    if default and re.fullmatch(REPO,default):
        result[default]=default
    for alias,repo in config().get('projects',{}).items():
        if not alias.strip() or len(alias)>80 or not re.fullmatch(REPO,repo) or repo.split('/')[-1] in ('.','..'):
            raise ValueError('Invalid local registry')
        result[alias]=repo
    return result

def allowed(repo,send=False):
    if not isinstance(repo,str) or not repo or repo not in projects().values():
        return False
    if not send:
        return True
    return os.getenv('DOCK_ALLOW_REVIEW')=='yes' and (
        repo==os.getenv('DOCK_REPO') or repo in config().get('review',[]))

def targets_for(text):
    names=projects()
    text=text.casefold()
    # Prefer a specific alias such as "DHC Rust" over the shorter "DHC".
    matches=[]
    for alias,repo in names.items():
        for key in (alias.casefold(),repo.casefold()):
            for match in re.finditer(r'(?<![a-z0-9])'+re.escape(key)+r'(?![a-z0-9])',text):
                matches.append((*match.span(),repo))
    targets={r for a,b,r in matches if not any(c<=a and d>=b and d-c>b-a for c,d,_ in matches)}
    return targets


def resolve(text):
    targets=targets_for(text)
    return next(iter(targets)) if len(targets)==1 else None

def progress(repo,run):
    if not allowed(repo):
        return {'status':'NOT_ALLOWED'}
    def get(suffix):
        return json.loads(run('gh','api','--hostname','github.com','repos/'+repo+suffix))
    result={'repo':repo,'at':int(time.time()),'errors':[]}
    for key,path in [('latest','/commits?per_page=1'),('pulls','/pulls?state=open&sort=updated&per_page=10'),
                     ('ci','/actions/runs?per_page=3')]:
        try:
            data=get(path)
            if key=='latest':
                row=data[0]
                result[key]=dict(sha=row['sha'],title=row['commit']['message'].splitlines()[0][:140],
                                 date=row['commit']['committer']['date'])
            elif key=='pulls':
                result[key]=[dict(number=x['number'],title=x['title'][:140],head=x['head']['sha'][:10],
                                  updated=x['updated_at']) for x in data]
            else:
                result[key]=[dict(name=x['name'],branch=x.get('head_branch'),at=x.get('updated_at'),head=x['head_sha'],state=x['conclusion'] or x['status'])
                             for x in data['workflow_runs']]
        except (OSError,subprocess.SubprocessError,KeyError,IndexError,TypeError,ValueError):
            result['errors'].append(key)
    return result

def running():
    win=os.name=='nt'
    cmd=['tasklist','/FO','CSV','/NH'] if win else ['ps','-A','-o','comm=']
    data=subprocess.check_output(cmd,timeout=4,stderr=subprocess.DEVNULL,text=True,errors='replace')
    names=[x[0] for x in csv.reader(data.splitlines()) if x] if win else data.splitlines()
    return sorted({Path(x.strip()).name.lower().removesuffix('.exe') for x in names}&set(AGENTS))

def status():
    try:
        active=running()
    except (OSError,subprocess.SubprocessError):
        active=None
    ports={}
    for label,port in [('Web',8435),('Magpie',3425),('Ollama',11434),('Qdrant',6333)]:
        try:
            with socket.create_connection(('127.0.0.1',port),timeout=.25):
                ports[label]=True
        except OSError:
            ports[label]=False
    return dict(processes=active,installed=[x for x in AGENTS if shutil.which(x)],ports=ports)

def dashboard():
    cfg=config()
    nodes=[dict(label=cfg.get('label','目前主機'),**status())]
    peer=cfg.get('peer')
    if peer and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]{0,62}',peer):
        try:
            raw=subprocess.check_output(['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
                 '-o','ClearAllForwardings=yes','-o','ForwardAgent=no','-o','ConnectTimeout=4',
                 peer,'mneme-status'],stderr=subprocess.DEVNULL,timeout=8)
            remote=json.loads(raw)
            nodes.append(dict(label=peer,processes=[x for x in AGENTS if x in remote['processes']],
                installed=[x for x in AGENTS if x in remote['installed']],
                ports={k:remote['ports'][k] is True for k in nodes[0]['ports']}))
        except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
            nodes.append(dict(label=peer,offline=True))
    return dict(nodes=nodes,projects=projects(),at=int(time.time()))

if __name__=='__main__':
    print(json.dumps(status()))


def intent(text):
    explicit=bool(re.match(r'^/(repo|review)\s',text))
    if not explicit and not re.search(r'進度|进度|審查|审查|回審|查專案|查项目|PR\s*#?\d+',text,re.I):
        return dict(project=False)
    matches=targets_for(text)
    return dict(project=bool(matches or explicit),ambiguous=len(matches)>1)

"""Create a fresh local worktree for the documented OpenCode acceptance run."""
from pathlib import Path
import os
import shutil
import subprocess
import hub

REPO='juhjuhx/MnemeDock'
BRANCH='ptc/task/mobile-hub/r3'


def start():
    if os.getenv('DOCK_AGENT','opencode')!='opencode' or not shutil.which('opencode'):
        raise ValueError('Configure OpenCode first')
    url=hub.run('git','remote','get-url','origin').removesuffix('.git')
    if url not in ('https://github.com/'+REPO,'git@github.com:'+REPO):
        raise ValueError('Wrong origin')
    head=hub.run('git','rev-parse','HEAD')
    ref='refs/heads/'+BRANCH
    if hub.run('git','ls-remote','--exit-code','origin',ref).split()!=[head,ref]:
        raise ValueError('Local HEAD differs from PR branch')
    if hub.run('git','status','--porcelain') or hub.run('git','branch','--show-current')!=BRANCH:
        raise ValueError('Need a clean checkout of '+BRANCH)
    path=Path.cwd().parent/('MnemeDock-accept-'+head[:10])
    branch='dock/accept-'+head[:10]
    goal=('Read docs/OPENCODE-R7.md and follow its R7 acceptance tasks in order. '
          'Review, implement and test locally. Write the private-data-free receipt to R7-RECEIPT.md. '
          'No external writes, no live service calls, no push or merge.')
    key=hub.prepare(REPO,head,goal)['id']
    if hub.preview(key)['state']!='DRAFT' or path.exists():
        raise ValueError('Existing run or worktree. Inspect before any retry.')
    print('Worktree',path)
    subprocess.run(['git','worktree','add','-b',branch,str(path),head],check=True)
    os.chdir(path)
    print('Resume this draft with --work if interrupted. Do not start a second run.')
    hub.launch(key,direct=True)

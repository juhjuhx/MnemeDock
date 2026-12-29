"""Per-user setup for a stable checkout. No downloads, network calls or service changes."""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
import launch


def profile(model=None, target=None):
    if target:
        launch.tunnel(target)
        return {'ssh':target}
    if not model or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_./:-]{0,199}',model) or model.startswith('magpie/'):
        raise ValueError('Expected a Magpie model ID without the provider prefix')
    return dict(DOCK_API_BASE='http://127.0.0.1:3425/v1',MAGPIE_MODEL=model,
                MAGPIE_BUILD_MODEL=model,MAGPIE_REVIEW_MODEL=model,DOCK_AGENT='opencode',
                DOCK_PROVIDER='magpie',WEB_SEARCH_ENABLED='1',DOCK_SEARCH='free',
                DOCK_ALLOW_REVIEW='no',DOCK_REPO='',DOCK_MODELS='',ask_key=False)


def write_new(path, content, mode):
    if path.is_symlink():
        raise ValueError('Refusing a symlink')
    if path.exists():
        if path.read_text(encoding='utf8')!=content:
            raise ValueError('Existing file differs. Keep it or choose another location.')
        return
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,mode)
    with os.fdopen(fd,'w',encoding='utf8') as f:
        f.write(content)


def install(home, folder, cfg):
    if not folder.is_dir():
        raise ValueError('Choose an existing shortcut directory')
    if home.is_symlink():
        raise ValueError('Select the real data directory')
    root=Path(__file__).resolve().parent
    if home.is_relative_to(root):
        raise ValueError('Keep data outside the checkout')
    home.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=home/'profile.json'
    if cfg is None:
        if path.is_symlink() or not path.is_file():
            raise ValueError('No existing profile')
        old=json.loads(path.read_text(encoding='utf8'))
        if old.get('ssh'):
            launch.tunnel(old['ssh'])
        else:
            launch.endpoint(old['DOCK_API_BASE'])
    else:
        write_new(path,json.dumps(cfg,indent=2),0o600)
    if os.name=='nt':
        if any(c in str(home)+str(root)+sys.executable for c in '%"\r\n'):
            raise ValueError('Unsupported Windows path')
        name='MnemeDock.cmd'
        body=f'@echo off\nchcp 65001 >nul\nsetlocal DisableDelayedExpansion\nset "DOCK_HOME={home}"\n"{sys.executable}" -X utf8 "{root / "launch.py"}"\n'
    else:
        name='MnemeDock.command' if sys.platform=='darwin' else 'mneme'
        body='#!/bin/sh\nexport DOCK_HOME='+shlex.quote(str(home))+'\nexec '+shlex.join([sys.executable,str(root/'launch.py')])+' "$@"\n'
    write_new(folder/name,body,0o700)
    return folder/name


def main():
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--host-model')
    mode.add_argument('--client')
    mode.add_argument('--reuse',action='store_true')
    parser.add_argument('--shortcuts',type=Path,default=Path.home()/'Desktop')
    args=parser.parse_args()
    if sys.version_info<(3,11):
        parser.error('Python 3.11+ required')
    if args.client and not shutil.which('ssh'):
        parser.error('Install OpenSSH client first')
    home=Path(os.getenv('DOCK_HOME') or '~/.mneme-dock').expanduser().absolute()
    try:
        cfg=None if args.reuse else profile(args.host_model,args.client)
        link=install(home,args.shortcuts.expanduser().resolve(),cfg)
    except (OSError,ValueError,KeyError) as error:
        parser.error(str(error))
    print('Shortcut:',link)
    print('No services started. Keep the checkout in place.')


if __name__=='__main__':
    main()

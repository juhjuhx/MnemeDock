"""Mira 0.6.2 JSON 協定替身。無實際 CLI、網路、模型及任意命令輸入。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE='703056b7469631beebde3018ff0dba9593bc0e95'
FIXTURE="""import json,sys,time
from pathlib import Path
if sys.platform!='win32':
    import resource
    resource.setrlimit(resource.RLIMIT_CPU,(1,1))
    resource.setrlimit(resource.RLIMIT_FSIZE,(8192,8192))
mode=sys.argv[1]
if mode=='timeout':time.sleep(10)
if mode=='error':sys.exit(3)
if mode=='empty':sys.exit(0)
line=Path('README.md').read_text(encoding='utf8').splitlines()[0]
print(json.dumps(dict(type='result',subtype='success',is_error=False,
      permission_denials=[],session_id='omit',result='README.md:1 '+line)))
"""


def read_fixture(job,mode='ok'):
    if mode=='cancel':
        return {'status':'CANCELLED'}
    with tempfile.TemporaryDirectory() as tmp:
        home=Path(tmp)
        repo=home/'repo'
        repo.mkdir()
        source=repo/'README.md'
        source.write_text('合成驗收完成\n',encoding='utf8')
        source.chmod(0o400)
        env=dict(HOME=tmp,XDG_CONFIG_HOME=tmp,XDG_DATA_HOME=tmp,XDG_STATE_HOME=tmp)
        if os.name=='nt':
            env['SYSTEMROOT']=os.environ['SYSTEMROOT']
        with tempfile.TemporaryFile() as out:
            try:
                proc=subprocess.run([sys.executable,'-I','-S','-c',FIXTURE,mode],
                    cwd=repo,env=env,stdin=subprocess.DEVNULL,stdout=out,
                    stderr=subprocess.DEVNULL,timeout=0.2 if mode=='timeout' else 3)
                out.seek(0)
                data=json.loads(out.read(8193))
                if (proc.returncode==0 and data['type']=='result' and data['subtype']=='success'
                        and data['is_error'] is False and not data['permission_denials']
                        and data['result']=='README.md:1 合成驗收完成'):
                    return dict(job_id=job,status='REVIEW_PENDING',result=data['result'],adapter='fixture')
            except (OSError,ValueError,KeyError,subprocess.TimeoutExpired):
                pass
    return {'status':'UNKNOWN_EXTERNAL_STATE'}


class Protocol(unittest.TestCase):
    def test_fail_closed(self):
        for mode in ('error','empty','timeout','cancel'):
            with self.subTest(mode=mode):
                self.assertNotIn('result',read_fixture('demo',mode))
        self.assertEqual(read_fixture('demo'),dict(job_id='demo',status='REVIEW_PENDING',
                         result='README.md:1 合成驗收完成',adapter='fixture'))

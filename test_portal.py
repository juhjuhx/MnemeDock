import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest
import portal


class Portal(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env=patch.dict(os.environ,DOCK_HOME=tmp.name,DOCK_REPO='',DOCK_ALLOW_REVIEW='no')
        env.start()
        self.addCleanup(env.stop)
        (Path(tmp.name)/'portal.json').write_text(json.dumps(dict(projects={
            'Studio':'org/s','Studio Rust':'org/r','Film':'org/f'},review=['org/r'])))

    def test_resolution(self):
        self.assertEqual(portal.resolve('查 Studio Rust 進度'),'org/r')
        self.assertIsNone(portal.resolve('Studio 和 Film 進度'))
        self.assertIsNone(portal.resolve('studios'))
        self.assertEqual(portal.resolve('審查Film PR #2'),'org/f')

    def test_send_is_separate(self):
        self.assertTrue(portal.allowed('org/s'))
        self.assertFalse(portal.allowed('org/r',True))
        os.environ['DOCK_ALLOW_REVIEW']='yes'
        self.assertTrue(portal.allowed('org/r',True))
        self.assertFalse(portal.allowed('org/s',True))

    def test_progress(self):
        def get(*cmd):
            if '/pulls?' in cmd[-1]:
                return '[]'
            if '/actions/' in cmd[-1]:
                raise OSError()
            return json.dumps([dict(sha='c'*40,commit=dict(message='ok',committer=dict(date='today')))])
        self.assertEqual(portal.progress('other/private',self.fail)['status'],'NOT_ALLOWED')
        self.assertEqual(portal.progress('org/s',get)['errors'],['ci'])

    def test_no_command_lines(self):
        with patch('portal.subprocess.check_output',return_value='opencode\nnot-a-tool --key X\n'):
            self.assertEqual(portal.running(),['opencode'])

    def test_unreachable(self):
        with patch('portal.config',return_value={'peer':'desk'}),patch('portal.status',return_value={'ports':{}}),patch('portal.subprocess.check_output',side_effect=OSError):
            self.assertTrue(portal.dashboard()['nodes'][1]['offline'])

    @unittest.skipUnless(os.name=='posix','bash transport')
    def test_widget(self):
        import subprocess
        import sys
        import shutil
        h=Path(os.environ['DOCK_HOME'])
        bin=h/'bin'
        bin.mkdir()
        (bin/'bash').symlink_to(shutil.which('bash'))
        client=h/'Connect.command'
        shutil.copyfile('Connect.command',client)
        (h/'REVISION').write_text('a'*40)
        for name,body in [('curl','echo MnemeDock/1 '+'a'*40+' test'),('ssh','echo "$@" >> "$HOME/calls"'),('termux-open-url','echo "$1" > "$HOME/url"')]:
            tool=bin/name
            tool.write_text('#!/bin/sh\n'+body+'\n')
            tool.chmod(0o700)
        env=dict(os.environ,HOME=str(h),PREFIX=str(h),PATH=str(bin)+':'+os.environ['PATH'])
        def call(*cmd,data=''):
            return subprocess.run(cmd,env=env,input=data,text=True,timeout=10,capture_output=True)
        self.assertEqual(call('bash',str(client),'--install',data='me@mac\n').returncode,0)
        self.assertEqual((h/'url').read_text().strip(),'http://127.0.0.1:8435/')
        self.assertIn('127.0.0.1:8435:127.0.0.1:8435',(h/'calls').read_text())
        self.assertEqual(call('mneme').returncode,0)
        self.assertNotEqual(call('mneme','--setup',data='bad value\n').returncode,0)
        self.assertEqual(call('mneme','a770',data='me@desk\n').returncode,0)
        self.assertIn('me@desk',(h/'calls').read_text())
        (h/'url').unlink()
        (bin/'curl').write_text('#!/bin/sh\necho other\n')
        self.assertNotEqual(call('mneme').returncode,0)
        self.assertFalse((h/'url').exists())
        self.assertEqual(call('mneme','--stop').returncode,0)
        self.assertIn('-O exit',(h/'calls').read_text())

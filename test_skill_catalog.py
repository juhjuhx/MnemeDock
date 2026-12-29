"""合成技能，無須安裝 CLI、登入或讀取家目錄。"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import continuity
import dock_mcp
import hub
from catalog_io import read_bytes
from skill_catalog import Catalog, route
from scoped_read import Session


@unittest.skipUnless(os.name == 'posix', 'POSIX local catalog only')
class CatalogTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        env = patch.dict(os.environ, DOCK_HOME=str(self.root/'home'), DOCK_AGENT='opencode',
                         DOCK_PROVIDER='magpie', MAGPIE_BUILD_MODEL='fixture')
        env.start()
        self.addCleanup(env.stop)
        self.items = []
        for i in (1, 2):
            item = dict(skill_id=f'qa-{i}', display_name='相同名稱', version=f'{i}.0',
                        required_capabilities=['text.local'], origin='fixture', status='enabled')
            for part in ('source', 'wrapper'):
                name = f'source-{i}.md' if part == 'source' else f'.agents/skills/qa-{i}/SKILL.md'
                (self.root/name).parent.mkdir(parents=True, exist_ok=True)
                data = f'private fixture {name}'.encode()
                (self.root/name).write_bytes(data)
                item[part+'_relative_path'] = name
                item[part+'_sha256'] = hashlib.sha256(data).hexdigest()
            self.items.append(item)
        self.save()
        cwd = patch('hub.Path.cwd', return_value=self.root)
        cwd.start()
        self.addCleanup(cwd.stop)
        self.cat = Catalog(self.root, {('text.local', 'builtin')})
        self.picks = [(r['skill_id'], r['version']) for r in self.items]

    def save(self):
        (self.root/'catalog.json').write_text(json.dumps(self.items))

    def test_paths_and_limits(self):
        (self.root/'link').symlink_to(self.root)
        (self.root/'file').symlink_to(self.root/'source-1.md')
        os.mkfifo(self.root/'pipe')
        for name in ('', 'file', 'link/source-1.md', 'pipe', '.', '..', '../x', 'a//b',
                     '/etc', 'c:/x', 'a\\b', 'home/', 'bad\0name', 'not-found'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                read_bytes(self.root, name, 128)
        with self.assertRaises(ValueError):
            read_bytes(self.root/'link', 'source-1.md', 128)
        with self.assertRaises(ValueError):
            read_bytes(self.root, 'source-1.md', 3)

    def test_validation(self):
        original = self.items
        for extra in (dict(skill_id='qa-1'), dict(version=''), dict(wrapper_sha256='b'*64),
                      dict(source_relative_path='../file'), dict(status='disabled'),
                      dict(required_capabilities=['shell']), dict(secret=True)):
            self.items = [original[0], dict(original[1], **extra)]
            self.save()
            with self.assertRaises(ValueError):
                self.cat.list()
        self.items = original*260
        self.save()
        with self.assertRaises(ValueError):
            self.cat.list()

    def test_capabilities(self):
        for names in ('github.read', ['unknown'], ['text.local']*2, ['github.read']):
            with self.assertRaises(ValueError):
                route(names, {('github.read','paid'), ('text.local','builtin')})
        self.assertEqual(route(['github.read'], {('github.read','gh')}), {'github.read':'gh'})

    def test_discovery(self):
        first = self.cat.list('相同', 1)
        second = self.cat.list('text.local', 1, first['next'])
        self.assertEqual([p['items'][0]['skill_id'] for p in (first, second)], ['qa-1','qa-2'])
        self.assertIsNone(second['next'])
        self.assertFalse((self.root/'home').exists())
        for bad in (True, 0, 21, '2'):
            with self.assertRaises(ValueError):
                self.cat.list(limit=bad)
        with self.assertRaises(ValueError):
            self.cat.resolve('qa-1','2.0')
        with self.assertRaises(ValueError):
            self.cat.freeze(self.picks*2)

    def draft(self):
        with hub.ledger() as db:
            self.host = db.execute('SELECT host FROM identity').fetchone()[0]
            self.cid = continuity.create(db, '測試', 'a'*32)
        return hub.prepare('qa/demo', 'a'*40, '測試', self.cid, 'b'*32,
                           catalog=self.cat, skills=self.picks)

    def test_operation_is_bound_to_selection(self):
        job = self.draft()
        def submit(picks):
            return hub.prepare('qa/demo', 'a'*40, '測試', self.cid, 'b'*32,
                               catalog=self.cat, skills=picks)
        self.assertEqual(submit(self.picks[::-1])['id'], job['id'])
        with self.assertRaises(ValueError):
            submit(self.picks[:1])
        with self.assertRaises(ValueError):
            hub.launch(job['id'], direct=True, armed=True, catalog=self.cat)
        with self.assertRaises(ValueError):
            hub.launch(job['id'], catalog=self.cat)
        with hub.ledger() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0], 1)
            self.assertFalse(db.execute('SELECT * FROM gates').fetchall())

    def test_changed_content_same_version(self):
        job = self.draft()
        data = b'changed fixture'
        (self.root/'source-2.md').write_bytes(data)
        self.items[1]['source_sha256'] = hashlib.sha256(data).hexdigest()
        self.save()
        with self.assertRaises(ValueError):
            hub.launch(job['id'], direct=True, catalog=self.cat)

    def test_bound_read(self):
        job = self.draft()
        s = Session(hub.ledger, host=self.host, session='x', repo='qa/demo', conversation=self.cid,
                    job=job['id'], current_session=lambda:'x', catalog=self.cat)
        self.assertIn('skill_list', [t['name'] for t in s.tools()])
        def rpc(n, args):
            msg = dict(id=n, method='tools/call', params=dict(name='skill_resolve', arguments=args))
            return dock_mcp.handle(msg, s)['result']
        args = dict(skill_id='qa-1', version='1.0')
        result = str(rpc(1,args))
        self.assertIn('qa-1',result)
        for hidden in ('relative_path', '.md', 'private fixture', str(self.root)):
            self.assertNotIn(hidden, result+job['payload'])
        self.assertTrue(rpc(2,dict(args, root='/'))['isError'])
        s.revoke()
        self.assertTrue(rpc(3,args)['isError'])
        with hub.ledger() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM jobs').fetchone()[0], 1)
            self.assertFalse(db.execute('SELECT * FROM gates').fetchall())

    @patch('hub.run', return_value='')
    @patch('hub.workspace', return_value='dock/qa')
    @patch('hub.subprocess.run', return_value=subprocess.CompletedProcess([], 0))
    def test_approval(self, execute, *_):
        job = self.draft()
        key = job['id']
        self.assertEqual(len(json.loads(job['payload'])['selected_skill_refs']), 2)
        def launch():
            hub.launch(key, direct=True, catalog=self.cat)
        with self.assertRaises(ValueError):
            hub.launch(key, direct=True)
        with patch('builtins.input', return_value=''):
            launch()
        with patch.dict(os.environ, MAGPIE_BUILD_MODEL='changed'), self.assertRaises(ValueError):
            launch()
        with patch('hub.Path.cwd', return_value=self.root/'other'), self.assertRaises(ValueError):
            launch()
        def drift(*_):
            self.items[0]['version']='1.1'
            self.save()
            return key
        with patch('builtins.input', side_effect=drift), self.assertRaises(ValueError):
            launch()
        self.items[0]['version']='1.0'
        self.save()
        execute.assert_not_called()
        with patch('builtins.input', return_value=key):
            launch()
            with self.assertRaises(ValueError):
                launch()
        reader = Session(hub.ledger, host=self.host, session='x', repo='qa/demo',
                         conversation=self.cid, job=key, current_session=lambda:'x')
        try:
            for i in range(3):
                self.assertEqual(reader.call(i, {'name':'receipt.read'})['job_id'], key)
        finally:
            reader.revoke()
        execute.assert_called_once()
        self.assertIn('qa-1', execute.call_args.args[0][-1])
        self.assertNotIn('private fixture', execute.call_args.args[0][-1])
        with hub.ledger() as db:
            row = db.execute('SELECT state,receipt FROM jobs WHERE id=?',(key,)).fetchone()
            self.assertEqual(row[0],'TURN_ENDED')
            self.assertEqual(json.loads(row[1])['selected_skill_refs'],
                             json.loads(job['payload'])['selected_skill_refs'])
        (self.root/self.items[0]['wrapper_relative_path']).write_text('changed')
        with self.assertRaises(ValueError):
            hub.repeat_draft(self.cid,key,catalog=self.cat)

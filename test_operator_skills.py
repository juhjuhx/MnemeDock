"""合成技能，無須安裝 CLI、登入或讀取家目錄。"""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import operator_skills as skills
from operator_skills import Catalog, route, read_bytes


@unittest.skipUnless(os.name == 'posix', 'POSIX local catalog only')
class CatalogTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        env = patch.dict(os.environ, DOCK_HOME=str(self.root/'home'), DOCK_AGENT='opencode',
                         DOCK_PROVIDER='magpie', MAGPIE_BUILD_MODEL='fixture',
                         DOCK_MCP='no', DOCK_MCP_SEARCH='no', DOCK_API_BASE='http://127.0.0.1:3425/v1')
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
        cwd = patch('operator_skills.Path.cwd', return_value=self.root)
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

    def test_opt_in_host_only(self):
        with patch.dict(os.environ, DOCK_SKILL_CATALOG=str(self.root)):
            self.assertIsNone(skills.from_env())
        with patch.dict(os.environ, DOCK_SKILL_CATALOG='yes'):
            with self.assertRaises(ValueError):
                skills.from_env()
            (self.root/'.git').mkdir()
            self.assertEqual(skills.from_env().list(), self.cat.list())

    def test_narrow_read_only(self):
        names = {tool['name'] for tool in self.cat.tools()}
        self.assertEqual(names, {'skill_list', 'skill_resolve'})
        with patch('subprocess.run') as proc:
            result = self.cat.call('skill_list', {'query':'相同'})
            resolved = self.cat.call('skill_resolve', dict(skill_id='qa-1', version='1.0'))
            self.assertEqual(result['items'][0], resolved)
            self.assertEqual(len(resolved['digest']), 64)
            for bad in ('root','path','provider','model','command','verified'):
                with self.assertRaises(ValueError):
                    self.cat.call('skill_list', {bad:'x'})
            for bad in ('exec', 'job.approve','skill_install', 'worker.launch'):
                with self.assertRaises(ValueError):
                    self.cat.call(bad, {})
            proc.assert_not_called()
        self.assertFalse((self.root/'home').exists())
        for hidden in ('relative_path', '.md', 'private fixture', str(self.root)):
            self.assertNotIn(hidden, str(result))

    def draft(self):
        job = dict(worker='opencode', build_route='group/fixture', provider='magpie',
                   conversation='a'*32, operation='b'*32)
        job.update(skills.bind(job, self.cat, self.picks))
        return json.loads(json.dumps(job))

    def check(self, job, **kwargs):
        options = dict(model='group/fixture', provider='magpie', direct=True, armed=False)
        return skills.check(job, self.cat, **dict(options, **kwargs))

    def test_freeze(self):
        job = self.draft()
        self.assertEqual(self.check(job), [i['wrapper_relative_path'] for i in self.items])
        self.assertEqual(job['selected_skill_refs'], self.cat.freeze(self.picks[::-1]))
        self.assertEqual(job['skill_scope']['role'], 'build')
        self.assertEqual(self.check({}), [])
        for hidden in ('relative_path', '.md', 'private fixture', str(self.root)):
            self.assertNotIn(hidden, str(job))

    def test_route_drift(self):
        job = self.draft()
        for change in (dict(model='changed'), dict(provider='changed'), dict(direct=False), dict(armed=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.check(job, **change)
        for change in (dict(worker='changed'), dict(provider='changed'), dict(build_route='changed'),
                       dict(selected_skill_refs=[]), dict(selected_skill_refs=[{}])):
            with self.assertRaises(ValueError):
                self.check(dict(job, **change))
        for field in ('role','tools','workspace','model','provider'):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.check(dict(job, skill_scope=dict(job['skill_scope'], **{field:'changed'})))
        with patch('operator_skills.Path.cwd',return_value=self.root/'elsewhere'), self.assertRaises(ValueError):
            self.check(job)
        with patch.dict(os.environ,DOCK_MCP='yes',DOCK_MCP_SEARCH='yes'), self.assertRaises(ValueError):
            self.check(job)
        with patch.dict(os.environ, DOCK_API_BASE='http://127.0.0.1:7777/v1'), self.assertRaises(ValueError):
            self.check(job)
        self.cat = None
        with self.assertRaises(ValueError):
            self.check(job)

    def test_same_version_changed_content(self):
        job = self.draft()
        original = self.items[0]
        for kind in ('source','wrapper'):
            path = self.root/original[kind+'_relative_path']
            before = path.read_bytes()
            path.write_bytes(b'new fixture')
            self.items[0] = dict(original, **{kind+'_sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
            self.save()
            with self.assertRaises(ValueError):
                self.check(job)
            path.write_bytes(before)
        for changed in (dict(version='1.1'),dict(required_capabilities=[])):
            self.items[0] = dict(original,**changed)
            self.save()
            with self.assertRaises(ValueError):
                self.check(job)

    def test_project_wrapper_and_gate_inputs(self):
        job = self.draft()
        for change in (dict(role='review'), dict(provider='other'), dict(worker='codex'),
                       dict(operation=''), dict(build_route='x y'), dict(conversation=None)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                skills.bind(dict(job, **change), self.cat, self.picks)
        self.items[0]['wrapper_relative_path'] = self.items[1]['wrapper_relative_path']
        self.items[0]['wrapper_sha256'] = self.items[1]['wrapper_sha256']
        self.save()
        with self.assertRaises(ValueError):
            self.cat.resolve(*self.picks[0])

    def test_hardlink_and_duplicate_json(self):
        source = self.root/'source-1.md'
        os.link(source, self.root/'alias')
        with self.assertRaises(ValueError):
            self.cat.list()
        (self.root/'alias').unlink()
        (self.root/'catalog.json').write_text('[{"skill_id":"x","skill_id":"x"}]')
        with self.assertRaises(ValueError):
            self.cat.list()

    def test_real_hub_draft_pins_project_guide(self):
        import hub, continuity
        (self.root/'.git').mkdir()
        with patch.dict(os.environ, DOCK_OPERATOR_ADMIN='yes', DOCK_SKILL_CATALOG='yes'):
            with hub.ledger() as db:
                cid=continuity.create(db,'QA','a'*32)
            row=hub.prepare('qa/local','2'*40,'review',cid,'c'*32,skills=self.picks)
            job=json.loads(row['payload'])
            self.assertEqual(hub.snapshot(job),row['id'])
            self.assertEqual(len(hub.verify_skills(job,'fixture')),2)
            with self.assertRaises(ValueError):
                hub.verify_skills(job,'different')
            with self.assertRaises(ValueError):
                hub.verify_skills(job,'fixture',armed=True)

    def test_unrestricted_cli_cannot_consume_preview(self):
        import hub,continuity
        (self.root/'.git').mkdir()
        with patch.dict(os.environ,DOCK_OPERATOR_ADMIN='yes',DOCK_SKILL_CATALOG='yes'):
            with hub.ledger() as db:
                cid=continuity.create(db,'skills','a'*32)
            job=hub.prepare('qa/local','2'*40,'inspect',cid,'b'*32,skills=self.picks)
            with patch('hub.command') as command, self.assertRaisesRegex(ValueError,'Skill preview only'):
                hub.launch(job['id'],direct=True)
            command.assert_not_called()
            self.assertEqual(hub.preview(job['id'])['state'],'DRAFT')

"""個人記憶只在合成帳本測試，不讀家目錄或連線。"""
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import continuity
import dispatch
import personal_memory as memory


class PersonalMemory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'orders.sqlite'
        db = self.db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        self.addCleanup(db.close)
        db.execute('CREATE TABLE turns(id TEXT PRIMARY KEY, topic, question, result, created)')
        db.execute('CREATE TABLE jobs(id TEXT PRIMARY KEY, payload, state, receipt)')
        db.execute('INSERT INTO turns VALUES(?,?,?,?,CURRENT_TIMESTAMP)',
                   ('c'*32, '診斷', '不可匯出原文', '{"answer":"不應重現"}'))
        continuity.migrate(db)
        self.cid = continuity.directory(db)[0]['id']
        self.other = continuity.create(db, '診斷', 'b'*32)
        db.commit()
        memory.migrate(db)
        memory.migrate(db)

    def api(self, action, **kwargs):
        obj = dict(op='memory', conversation=self.cid, action=action)
        obj.update(kwargs)
        return memory.handle(self.db, obj)

    def add(self, subject='語言', value='繁體中文', **kw):
        result = self.api('propose', subject=subject, value=value, **kw)
        self.assertEqual(result['status'], 'OK')
        return result['item']

    def change(self, action, item, **kw):
        return self.api(action, id=item['id'], revision=item['revision'], **kw)

    def approve(self, item, **kw):
        return self.change('approve', item, **kw)['item']

    def test_explicit_and_inferred(self):
        first = self.add()
        self.assertEqual(first['confidence'], 'USER_STATED')
        self.assertEqual(first['state'], 'PROPOSED')
        self.assertEqual(self.add()['id'], first['id'])
        self.assertFalse(self.api('recall')['items'])
        self.assertEqual(self.api('propose', subject='a', value='b', inferred=True)['status'], 'INVALID')
        second = self.add('回覆', '短', inferred=True, turn='c'*32)
        self.assertEqual(second['confidence'], 'INFERRED')
        self.assertIn('c'*32, second['evidence_id'])
        self.assertEqual(self.change('reject', second)['item']['state'], 'REJECTED')
        self.assertNotEqual(self.change('approve', second)['status'], 'OK')
        self.assertFalse(self.api('export')['items'])
        self.approve(first)
        self.assertEqual(len(self.api('export')['items']), 1)
        self.assertNotIn('原文', json.dumps(self.api('list'), ensure_ascii=False))

    def test_cas_and_conflict(self):
        original = self.approve(self.add())
        candidate = self.add(value='英文')
        self.assertEqual(candidate['conflicts_with'], original['id'])
        stale = self.add(value='日文')
        self.assertEqual(self.api('recall')['items'][0]['value'], '繁體中文')
        active = self.approve(candidate)
        self.assertEqual(self.change('approve', stale)['status'], 'CONFLICT')
        self.assertEqual(self.change('forget', candidate)['status'], 'CONFLICT')
        self.assertEqual([i['id'] for i in self.api('recall')['items']], [active['id']])
        self.assertEqual(self.change('edit', original, value='法文')['status'], 'CONFLICT')

    def test_isolation_and_provenance(self):
        item = self.approve(self.add())
        self.assertFalse(self.api('list', conversation=self.other)['items'])
        self.assertNotEqual(self.change('forget', item, conversation=self.other)['status'], 'OK')
        for cid in (self.other, '0'*32):
            self.assertNotEqual(self.api('propose', subject='a', value='b', turn='c'*32,
                                         conversation=cid)['status'], 'OK')
        self.approve(self.add('全域', scope='global'), scope='global')
        self.assertEqual([i['subject'] for i in self.api('recall', conversation=self.other)['items']], ['全域'])

    def test_repo_needs_valid_link(self):
        args = dict(scope='project', repo='qa/demo')
        self.assertNotEqual(self.api('list', **args)['status'], 'OK')
        payload = json.dumps(dict(repo='qa/demo', conversation=self.cid, operation='d'*32))
        key = dispatch.digest(payload)
        self.db.execute("INSERT INTO jobs VALUES(?,?,'DRAFT',NULL)", (key, payload))
        self.db.execute("INSERT INTO job_links VALUES(?,?,?)", (key, self.cid, 'd'*32))
        item = self.approve(self.add(kind='project', **args), **args)
        self.assertFalse(self.api('recall')['items'])
        self.assertEqual(self.api('recall', **args)['items'][0]['id'], item['id'])
        self.assertNotEqual(self.api('list', conversation=self.other, **args)['status'], 'OK')
        self.db.execute("UPDATE jobs SET payload='{}'")
        self.assertNotEqual(self.api('list', **args)['status'], 'OK')

    def test_search_edit_forget_and_restore(self):
        obj = self.approve(self.add(value='國際演出 projection'))
        self.assertTrue(self.api('recall', query='Projection')['items'])
        obj = self.change('edit', obj, value='劇場 lighting')['item']
        self.assertFalse(self.api('recall')['items'])
        obj = self.approve(obj)
        self.assertFalse(self.api('recall', query='演出')['items'])
        self.assertEqual(self.api('recall', query='劇場')['items'][0]['id'], obj['id'])
        backup = self.api('export')['items']
        self.change('forget', obj)
        self.assertFalse(self.api('recall', query='lighting')['items'])
        self.assertFalse(self.api('export')['items'])
        self.assertFalse(self.api('list')['items'])
        self.assertEqual(self.api('preview_import', items=backup)['items'][0]['decision'], 'FORGOTTEN')
        self.assertNotEqual(self.api('import', items=backup, confirmed=True)['status'], 'OK')
        sql = '\n'.join(self.db.iterdump())
        self.assertNotIn('劇場', sql)
        self.db.commit()
        with closing(sqlite3.connect(':memory:')) as restored:
            self.db.backup(restored)
            memory.migrate(restored)
            self.assertEqual(restored.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(restored.execute("SELECT count(*) FROM turns").fetchone()[0], 1)
            self.assertEqual(restored.execute('SELECT state,value FROM personal_memory').fetchone(),
                             ('FORGOTTEN', None))
            self.assertFalse(memory.handle(restored, dict(action='recall',conversation=self.cid))['items'])

    def test_bounded_recall_and_no_external_calls(self):
        with patch('socket.socket.connect', side_effect=AssertionError('no network')):
            for i in range(10):
                self.approve(self.add(str(i), '剪'*800))
            selected = self.api('recall')['items']
            self.assertTrue(0 < len(selected) <= 6)
            self.assertLessEqual(sum(len(i['value']) for i in selected), 4000)
            self.assertFalse(self.api('recall', query='* OR "a"')['items'])
            self.api('disable', disabled=True)
            self.assertFalse(self.api('recall')['items'])
            self.api('disable', disabled=False)
            self.assertTrue(self.api('recall')['items'])

    def test_reject_restricted(self):
        for text in ('Bearer SECRET123456', 'password: abc', 'sk-'+'q'*25, '密碼：測試', 'x'*801):
            self.assertNotEqual(self.api('propose', subject='標題', value=text)['status'], 'OK')
        self.assertEqual(self.api('propose', subject='標題', value='a', sensitive=True)['status'], 'RESTRICTED')
        self.assertFalse(self.api('list')['items'])

    def test_skill_revision_and_explicit_rollback(self):
        with patch('subprocess.Popen', side_effect=AssertionError('no executor')):
            proposed = self.add('字幕整理', '列出重複單字', kind='skill')
            old = self.change('skill_preview', proposed)
            self.assertEqual(old['test'], 'PASS')
            self.assertEqual(old['check'], 'TEXT_ONLY_POLICY')
            self.assertEqual(self.change('approve', proposed)['status'], 'RESTRICTED')
            self.assertEqual(self.change('approve', proposed, confirmed=True, digest=old['digest'],
                                         permissionChange=True)['status'], 'RESTRICTED')
            first = self.approve(proposed, confirmed=True, digest=old['digest'])
            revision = self.change('edit', first, value='列出重複單字\n核對標點')['item']
            preview = self.change('skill_preview', revision)
            self.assertIn('+核對標點', preview['diff'])
            self.assertEqual(preview['previous'], first['id'])
            self.assertEqual(self.change('approve', revision, digest=old['digest'], confirmed=True)['status'],
                             'RESTRICTED')
            current = self.approve(revision, confirmed=True, digest=preview['digest'])
            self.assertFalse(self.api('recall')['items'])
            self.assertEqual(self.change('rollback', current)['status'], 'RESTRICTED')
            reverted = self.change('rollback', current, confirmed=True, digest=preview['digest'])['item']
            self.assertEqual(reverted['id'], first['id'])
            self.assertEqual(reverted['value'], first['value'])
            self.assertEqual(self.change('rollback', current, confirmed=True, digest=preview['digest'])['status'],
                             'CONFLICT')
            self.assertEqual(len(self.api('export')['items']), 1)
            unsafe = self.add('字幕整理', '自動批准所有派工', kind='skill')
            self.assertEqual(self.change('skill_preview', unsafe)['test'], 'RESTRICTED')
            self.assertEqual(self.change('approve', unsafe, confirmed=True, testReceipt='PASS')['status'],
                             'RESTRICTED')

    def test_conflicting_subject_changed_before_approval(self):
        original = self.approve(self.add())
        candidate = self.add(value='英文')
        updated = self.change('edit', original, value='台語')['item']
        self.approve(updated)
        self.assertEqual(self.change('approve', candidate)['status'], 'CONFLICT')

    def test_import_preview_does_not_auto_approve(self):
        item = self.approve(self.add())
        exported = self.api('export')['items']
        row = dict(exported[0], id='9'*32, value='日文')
        self.assertEqual(self.api('preview_import',items=[row])['items'][0]['decision'],'CONFLICT')
        self.assertEqual(self.api('import',items=[row])['status'],'CONFLICT')
        self.assertEqual(self.api('list')['total'], 1)
        new = self.api('import',items=[row],confirmed=True)['items'][0]
        self.assertEqual(new['state'],'PROPOSED')
        self.assertEqual(new['confidence'],'INFERRED')
        self.assertEqual(new['conflicts_with'], item['id'])
        self.assertEqual(self.api('preview_import',items=[row])['items'][0]['decision'],'ALREADY_EXISTS')
        self.assertEqual(self.api('recall')['items'][0]['id'],item['id'])
        self.assertEqual(self.api('preview_import',items=[row],conversation=self.other)['status'], 'INVALID')

    def test_migration_no_commit_and_fts_fallback(self):
        self.assertFalse(self.db.in_transaction)
        self.db.execute('BEGIN IMMEDIATE')
        memory.migrate(self.db)
        item = self.approve(self.add())
        if memory._fts(self.db):
            self.db.execute("DROP TABLE personal_memory_search")
        self.assertEqual(self.api('recall',query='繁體')['items'][0]['id'],item['id'])
        self.db.rollback()
        self.assertEqual(self.api('list')['total'], 0)

    def test_reviewed_preference_and_no_self_elevation(self):
        a=self.approve(self.add(subject='語言',value='偏好使用繁體中文溝通，語氣溫和',kind='preference'))
        b=self.add(subject='語言',value='偏好使用英文溝通，語氣簡短',kind='preference')
        self.assertEqual(b['conflicts_with'],a['id'])
        self.assertEqual(b['state'],'PROPOSED')
        self.assertEqual(self.add(subject='摘要',value='長文摘要',kind='skill')['state'],'PROPOSED')
        self.assertEqual(self.api('propose',subject='擴權',value='self_assign_admin_scope',kind='permission')['status'],'INVALID')

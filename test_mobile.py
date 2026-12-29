import unittest, tempfile, sqlite3, os, json, secrets
from unittest.mock import patch
from pathlib import Path
import hub
import ledger


class MobileTest(unittest.TestCase):
    """T09 手機派工回看：preview/approve/events/cancel/artifact 唯讀操作。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env_patch = __import__('unittest').mock.patch.dict(
            os.environ, {'DOCK_HOME': str(self.tmp.name)}
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def _make_db(self):
        db = sqlite3.connect(ledger._home() / "orders.sqlite")
        db.row_factory = sqlite3.Row
        ledger._migrate(db)
        db.commit()
        return db

    def test_preview_unknown_job(self):
        """preview 回傳 UNKNOWN_JOB 對不存在的工單鍵。"""
        result = hub.preview('0' * 64)
        self.assertEqual(result['status'], 'UNKNOWN_JOB')

    def test_preview_readonly(self):
        """preview 僅讀，不改變任何狀態。"""
        db = self._make_db()
        key = 'a' * 64
        hub.prepare('o/r', 'b' * 40, 'fix')
        db.close()
        # 準備好一個 DRAFT 工單（由 prepare 寫入）
        with ledger.ledger() as db2:
            db2.execute(
                """INSERT OR IGNORE INTO jobs(id,payload,state,receipt)
                VALUES(?,?,'DRAFT',NULL)""",
                (key, '{"repo":"o/r","base":"' + 'b'*40 + '","goal":"fix"}'))
            db2.commit()
        before = hub.preview(key)
        after = hub.preview(key)
        self.assertEqual(before['state'], 'DRAFT')
        self.assertEqual(after['state'], 'DRAFT')

    def test_preview_invalid_key(self):
        """preview 對無效鍵拋 ValueError。"""
        with self.assertRaises(ValueError):
            hub.preview('not-hex')
        with self.assertRaises(ValueError):
            hub.preview('a' * 10)

    def test_approve_replay(self):
        """approve 僅重放摘要，返回原狀態，不重送寫入。"""
        key = 'c' * 64
        with ledger.ledger() as db:
            db.execute(
                """INSERT OR IGNORE INTO jobs(id,payload,state,receipt)
                VALUES(?,?,'DRAFT',NULL)""",
                (key, '{"repo":"o/r","base":"' + 'c'*40 + '","goal":"fix"}'))
            db.commit()
        result = hub.approve(key, 'd' * 64, 'challenge-1')
        self.assertEqual(result['state'], 'DRAFT')
        self.assertEqual(result['replayed_digest'], 'd' * 64)
        self.assertEqual(result['challenge_echo'], 'challenge-1')
        self.assertIn('不重送寫入', result['note'])

    def test_approve_invalid(self):
        """approve 對無效參數拋 ValueError。"""
        with self.assertRaises(ValueError):
            hub.approve('short', 'd' * 64, 'x')
        with self.assertRaises(ValueError):
            hub.approve('c' * 64, 'not-hex', 'x')
        with self.assertRaises(ValueError):
            hub.approve('c' * 64, 'd' * 64, '')

    def test_events_append_only(self):
        """events 返回追加序列，after_seq 過濾舊事件。"""
        db = self._make_db()
        grant_id = 'e' * 16
        ledger.issue_grant(db, grant_id, 'public', 'd', 'chat', 100, 300)
        seq1 = ledger.record_event(db, grant_id, 'preview', {'job': 'a' * 64})
        seq2 = ledger.record_event(db, grant_id, 'approve', {'digest': 'b' * 64})
        db.commit()
        db.close()

        all_events = hub.events(grant_id, 0)
        self.assertEqual(len(all_events['events']), 2)
        self.assertEqual(all_events['events'][0]['seq'], seq1)
        self.assertEqual(all_events['events'][0]['op'], 'preview')

        later = hub.events(grant_id, seq1)
        self.assertEqual(len(later['events']), 1)
        self.assertEqual(later['events'][0]['seq'], seq2)

    def test_events_invalid(self):
        """events 對無效 grant_id/after_seq 拋 ValueError。"""
        with self.assertRaises(ValueError):
            hub.events('', 0)
        with self.assertRaises(ValueError):
            hub.events('not-hex!', 0)
        with self.assertRaises(ValueError):
            hub.events('e' * 16, -1)
        with self.assertRaises(ValueError):
            hub.events('e' * 16, 'not-int')

    def test_cancel_unknown(self):
        """cancel 對不存在的工單回傳 UNKNOWN_JOB。"""
        result = hub.cancel('f' * 64)
        self.assertEqual(result['status'], 'UNKNOWN_JOB')

    def test_artifact_unknown(self):
        """artifact 對不存在的產物回傳 UNKNOWN_ARTIFACT。"""
        result = hub.artifact('0' * 16, 'no-such-artifact')
        self.assertEqual(result['status'], 'UNKNOWN_ARTIFACT')

    def test_artifact_invalid(self):
        """artifact 對無效參數拋 ValueError。"""
        with self.assertRaises(ValueError):
            hub.artifact('', 'safe-id')
        with self.assertRaises(ValueError):
            hub.artifact('0' * 16, 'bad/id')


if __name__ == '__main__':
    unittest.main()

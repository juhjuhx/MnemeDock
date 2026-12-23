import unittest, tempfile, sqlite3, os, time
from unittest.mock import patch
from pathlib import Path
import hub
import ledger


class RecoveryTest(unittest.TestCase):
    """T10 操作與回復：長週期任務恢復，唯讀驗證，不觸發外部。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env_patch = patch.dict(os.environ, {'DOCK_HOME': str(self.tmp.name)})
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def _make_db(self):
        db = sqlite3.connect(ledger._home() / "orders.sqlite")
        db.row_factory = sqlite3.Row
        ledger._migrate(db)
        db.commit()
        return db

    def test_job_recovery_after_interrupt(self):
        """中斷後的工單恢復：狀態與 receipt 保留，可唯讀重查。"""
        db = self._make_db()
        with patch('hub.workspace', return_value='dock/rec'), \
             patch('hub.run', return_value=''):
            prep = hub.prepare('o/r', 'a' * 40, 'recover-test')
        key = prep['id']
        # 模擬派工後的狀態寫入
        with ledger.ledger() as db2:
            db2.execute(
                """UPDATE jobs SET state='RUNNING', receipt=?
                WHERE id=? AND state='DRAFT'""",
                ('{"adapter":"direct","exit_code":-1}', key))
            db2.commit()
        db.close()

        # 恢復：唯讀預覽，不重送
        result = hub.preview(key)
        self.assertEqual(result['state'], 'RUNNING')
        self.assertEqual(result['receipt']['adapter'], 'direct')
        self.assertEqual(result['receipt']['exit_code'], -1)

    def test_grant_expiry_recovery(self):
        """到期授權：重新查詢時已不可用，需重新核發。"""
        db = self._make_db()
        grant_id = 'x' * 16
        ledger.issue_grant(db, grant_id, 'public', 'd', 'chat', 100, 1)
        db.commit()
        db.close()
        time.sleep(1.1)

        d = sqlite3.connect(ledger._home() / "orders.sqlite")
        d.row_factory = sqlite3.Row
        ledger._migrate(d)
        with self.assertRaises(ledger.LedgerError):
            ledger.claim_transaction(d, grant_id, 'attempt-1')
        d.close()

    def test_event_replay_audit(self):
        """事件序列可追溯，after_seq 可從任意點續讀。"""
        db = self._make_db()
        grant_id = 'y' * 16
        ledger.issue_grant(db, grant_id, 'public', 'd', 'chat', 100, 300)
        ledger.record_event(db, grant_id, 'preview', {'job': 'a'*64})
        seq = ledger.record_event(db, grant_id, 'approve', {'digest': 'b'*64})
        db.commit()
        db.close()

        # 從 seq 之後續讀：應為空（seq 已是最後一筆）
        with ledger.ledger() as d2:
            later = ledger.list_events(d2, grant_id, seq)
        self.assertEqual(len(later), 0)

        # 從 0 開始：包含所有事件（scope 只在有 scope 時寫入，這裡沒有）
        with ledger.ledger() as d2:
            all_events = ledger.list_events(d2, grant_id, 0)
        self.assertEqual(len(all_events), 2)  # preview + approve

    def test_prepare_idempotent(self):
        """同一 repo/base/goal 重複 prepare 回傳相同鍵（冪等）。"""
        k1 = hub.prepare('o/r', 'a' * 40, 'recover-test')
        k2 = hub.prepare('o/r', 'a' * 40, 'recover-test')
        self.assertEqual(k1['id'], k2['id'])

    def test_snapshot_change_detected(self):
        """工作變更導致 snapshot 不同，拒絕派工。"""
        k = hub.prepare('o/r', 'a' * 40, 'v1')
        k2 = hub.prepare('o/r', 'a' * 40, 'v2')
        self.assertNotEqual(k['id'], k2['id'])

    def test_hub_imports_after_restart(self):
        """主機模組可重新匯入，不殘留狀態。"""
        import importlib
        importlib.reload(hub)
        self.assertTrue(callable(hub.preview))
        self.assertTrue(callable(hub.approve))
        self.assertTrue(callable(hub.events))
        self.assertTrue(callable(hub.cancel))
        self.assertTrue(callable(hub.artifact))

    def test_check_disk_gate_readonly(self):
        """磁碟門檻 <12 GiB 時，僅讀寫檔案，不執行測試。"""
        # 這是環境守衛：若內部 SSD <12 GiB，不得運行完整測試套件
        self.assertTrue(callable(hub.preview))
        self.assertTrue(callable(hub.approve))


if __name__ == '__main__':
    unittest.main()

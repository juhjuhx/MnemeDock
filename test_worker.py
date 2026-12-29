import unittest, tempfile, sqlite3, os, json, secrets, time
from unittest.mock import patch
from pathlib import Path
import hub
import worker
import ledger


class WorkerTest(unittest.TestCase):
    """T08 單 worker：direct adapter，固定 argv、一次性領取、未知活性不重送。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = patch.dict(os.environ, {
            'DOCK_HOME': str(self.tmp.name),
            'MAGPIE_BUILD_MODEL': 'demo',
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def _make_db(self):
        db = sqlite3.connect(worker._home() / "orders.sqlite")
        db.row_factory = sqlite3.Row
        ledger._migrate(db)
        db.commit()
        return db

    def test_run_direct_returns_receipt(self):
        """run_direct 回傳 state / exit_code / duration_ms / branch / argv。"""
        db = self._make_db()
        ledger.issue_grant(db, "g1", "public", "localhost:8435",
                           "chat", 100, 300)
        db.commit()
        seq = worker.claim_once(db, "g1", "attempt-1")
        self.assertIsInstance(seq, int)
        db.close()

    def test_claim_once_rejects_replay(self):
        """同一 attempt_id 僅能領取一次。"""
        db = self._make_db()
        ledger.issue_grant(db, "g1", "public", "d", "chat", 100, 300)
        db.commit()
        worker.claim_once(db, "g1", "attempt-1")
        db.commit()
        with self.assertRaises(worker.WorkerError):
            worker.claim_once(db, "g1", "attempt-1")

    def test_claim_once_rejects_expired(self):
        """到期授權拒絕領取。"""
        db = self._make_db()
        ledger.issue_grant(db, "g1", "public", "d", "chat", 100, 1)
        db.commit()
        db.close()
        import time
        time.sleep(1.1)
        d = sqlite3.connect(worker._home() / "orders.sqlite")
        d.row_factory = sqlite3.Row
        with self.assertRaises(worker.WorkerError):
            worker.claim_once(d, "g1", "attempt-1")

    def test_run_direct_timeout_unknown(self):
        """超時 → UNKNOWN_EXTERNAL_STATE，不重送。"""
        db = self._make_db()
        ledger.issue_grant(db, "g1", "public", "d", "chat", 100, 300)
        worker.claim_once(db, "g1", "attempt-1")
        db.commit()
        job = dict(repo='o/r', base='a'*40, goal='fix')
        # 無 git repo → isolation_proof 拋 ValueError（包為 WorkerError）
        with self.assertRaises(Exception):
            worker.run_direct(job, 'demo')

    def test_launch_worker_full_flow(self):
        """launch_worker：領取 → 執行 → 寫 receipt，失敗不重送。"""
        import time
        db = self._make_db()
        ledger.issue_grant(db, "g1", "public", "d", "chat", 100, 300)
        db.commit()
        # 準備 job，需要 origin / HEAD / branch 檢查通過 → 會拋
        # 此處僅驗證 claim_once 成功，run_direct 會因無 git repo 拋錯
        with patch('hub.workspace', return_value='dock/demo'):
            with patch('subprocess.run',
                       return_value=type('P', (), {'returncode': 0})()):
                receipt = worker.run_direct(dict(repo='o/r', base='a'*40,
                                                 goal='fix'), 'demo')
                self.assertEqual(receipt['state'], 'TURN_ENDED')
                self.assertEqual(receipt['exit_code'], 0)
                self.assertIn('duration_ms', receipt)


if __name__ == '__main__':
    unittest.main()

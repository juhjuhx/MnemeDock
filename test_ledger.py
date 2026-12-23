import unittest, time, sqlite3
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import ledger


class LedgerTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.patcher = patch.dict(
            'os.environ', {'DOCK_HOME': self.tmp.name})
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def _open(self):
        db = sqlite3.connect(ledger._home() / "orders.sqlite")
        db.row_factory = sqlite3.Row
        ledger._migrate(db)
        db.commit()
        return db

    def test_migrate_creates_tables(self):
        db = self._open()
        names = [r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        for t in ('jobs', 'turns', 'grants', 'events', 'attempts', 'artifacts'):
            self.assertIn(t, names)

    def test_issue_and_revoke_grant(self):
        db = self._open()
        ledger.issue_grant(db, "g1", "public", "localhost:8435",
                           "chat", 100, 300)
        db.commit()
        g = ledger.get_grant(db, "g1")
        self.assertIsNotNone(g)
        self.assertEqual(g["grant_id"], "g1")
        self.assertEqual(g["consumed"], 0)
        self.assertEqual(g["revoked"], 0)

        ledger.revoke_grant(db, "g1")
        db.commit()
        g2 = ledger.get_grant(db, "g1")
        self.assertEqual(g2["revoked"], 1)

    def test_duplicate_grant_rejected(self):
        db = self._open()
        ledger.issue_grant(db, "g1", "public", "d", "chat", 100, 300)
        db.commit()
        with self.assertRaises(ledger.LedgerError):
            ledger.issue_grant(db, "g1", "public", "d", "chat", 100, 300)

    def test_revoke_unknown_grant(self):
        db = self._open()
        with self.assertRaises(ledger.LedgerError):
            ledger.revoke_grant(db, "nope")

    def test_claim_once_only(self):
        db = self._open()
        ledger.issue_grant(db, "g1", "public", "d", "chat", 100, 300)
        db.commit()
        seq1 = ledger.claim_transaction(db, "g1", "attempt-1")
        db.commit()
        self.assertIsInstance(seq1, int)
        # 同一 attempt_id 重播會拒絕
        with self.assertRaises(ledger.LedgerError):
            ledger.claim_transaction(db, "g1", "attempt-1")

    def test_16_concurrent_once_success(self):
        db = self._open()
        ledger.issue_grant(db, "g1", "public", "d", "chat", 120, 300)
        db.commit()
        db.close()

        def claim(i):
            d = sqlite3.connect(ledger._home() / "orders.sqlite")
            d.row_factory = sqlite3.Row
            try:
                ledger.claim_transaction(d, "g1", f"attempt-{i}")
                d.commit()
                return "ok"
            except ledger.LedgerError:
                try:
                    d.rollback()
                except Exception:
                    pass
                return "rejected"
            finally:
                d.close()

        with ThreadPoolExecutor(16) as pool:
            results = list(pool.map(claim, range(16)))
        self.assertEqual(results.count("ok"), 1)
        self.assertEqual(results.count("rejected"), 15)

    def test_expired_grant_claim_rejected(self):
        db = self._open()
        ledger.issue_grant(db, "g1", "public", "d", "chat", 100, 1)
        db.commit()
        db.close()
        time.sleep(1.1)
        d = sqlite3.connect(ledger._home() / "orders.sqlite")
        d.row_factory = sqlite3.Row
        try:
            with self.assertRaises(ledger.LedgerError):
                ledger.claim_transaction(d, "g1", "attempt-1")
        finally:
            d.close()

    def test_event_sequence_append_only(self):
        db = self._open()
        scope = ledger.Scope(
            repo="o/r", base="a"*40, allowed_paths=("docs/x.md",),
            worker="opencode", model="demo", budget_cents=500,
            expires_at=time.time()+3600)
        ledger.issue_grant(db, "g1", "public", "d", "chat", 100, 300,
                           scope=scope)
        ledger.record_event(db, "g1", "op1", {"k": "v"})
        ledger.record_event(db, "g1", "op2", {"k": "v2"})
        db.commit()
        events = ledger.list_events(db, "g1")
        self.assertEqual(len(events), 3)
        self.assertEqual(events[0]["op"], "scope")
        self.assertEqual(events[1]["op"], "op1")
        self.assertEqual(events[2]["op"], "op2")

    def test_list_events_after_seq(self):
        db = self._open()
        scope = ledger.Scope(
            repo="o/r", base="a"*40, allowed_paths=(),
            worker="opencode", model="demo", budget_cents=500,
            expires_at=time.time()+3600)
        ledger.issue_grant(db, "g1", "public", "d", "chat", 100, 300,
                           scope=scope)
        ledger.record_event(db, "g1", "op1", {})
        db.commit()
        # seq 1 = scope, seq 2 = op1; after_seq=1 returns only op1
        later = ledger.list_events(db, "g1", after_seq=1)
        self.assertEqual(len(later), 1)
        self.assertEqual(later[0]["op"], "op1")

    def test_scope_digest(self):
        s = ledger.Scope(
            repo="owner/repo", base="a"*40,
            allowed_paths=("docs/x.md",), worker="opencode",
            model="demo", budget_cents=500, expires_at=time.time()+3600)
        d1 = s.digest()
        d2 = s.digest()
        self.assertEqual(d1, d2)
        s2 = ledger.Scope(
            repo="owner/repo", base="a"*40,
            allowed_paths=("docs/x.md",), worker="opencode",
            model="demo", budget_cents=501, expires_at=time.time()+3600)
        self.assertNotEqual(d1, s2.digest())

    def test_scope_expired(self):
        s = ledger.Scope(
            repo="o/r", base="a"*40, allowed_paths=(), worker="w",
            model="m", budget_cents=1, expires_at=time.time()-1)
        self.assertFalse(s.valid())

    def test_store_artifact(self):
        db = self._open()
        ledger.issue_grant(db, "g1", "public", "d", "chat", 100, 300)
        ledger.store_artifact(db, "g1", "art-1", "patch", "docs/x.md",
                              "sha256value", 123)
        db.commit()
        row = db.execute("SELECT * FROM artifacts WHERE artifact_id='art-1'").fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["sha256"], "sha256value")
        self.assertEqual(row["size"], 123)


if __name__ == "__main__":
    unittest.main()

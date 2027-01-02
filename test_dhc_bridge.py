"""Synthetic tests for DHC ↔ existing MnemeDock ledger integration."""

import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from unittest.mock import patch

import dhc_bridge
import dispatch
import hub
from integrations.dhc.client import DHCContractError, DHCUnknown, ROUTES


class FakeDHC:
    def __init__(self):
        self.calls = []
        self.next_status = "RUNNING"
        self.fail_dispatch = False
        self.fail_draft = False

    def health(self):
        self.calls.append(("health",))
        return {"status": "ok", "version": "synthetic", "schema_version": 1}

    def capabilities(self):
        self.calls.append(("capabilities",))
        return {"version": 1, "methods": list(ROUTES[1:])}

    def draft(self, operation_id, correlation_id, goal):
        self.calls.append(("draft", operation_id, correlation_id, goal))
        if self.fail_draft:
            raise DHCUnknown("timeout", method="draft", operation_id=operation_id,
                             correlation_id=correlation_id)
        return {"dhc_job_id": "synthetic-dhc-job-1", "state": "DRAFT"}

    def dispatch(self, operation_id, correlation_id, dhc_job_id, approval_ref):
        self.calls.append(("dispatch", operation_id, correlation_id, dhc_job_id, approval_ref))
        if self.fail_dispatch:
            raise DHCUnknown("timeout", method="dispatch", operation_id=operation_id,
                             correlation_id=correlation_id, dhc_job_id=dhc_job_id)
        return {"dhc_job_id": dhc_job_id, "state": "ACCEPTED"}

    def status(self, operation_id, correlation_id, dhc_job_id):
        self.calls.append(("status", operation_id, correlation_id, dhc_job_id))
        return {"dhc_job_id": dhc_job_id, "state": self.next_status}

    def receipt(self, operation_id, correlation_id, dhc_job_id):
        self.calls.append(("receipt", operation_id, correlation_id, dhc_job_id))
        return {"dhc_job_id": dhc_job_id, "state": "COMPLETED",
                "result": {"summary": "synthetic read-only result"},
                "evidence": ["fixture://readme"]}

    def cancel(self, operation_id, correlation_id, dhc_job_id):
        self.calls.append(("cancel", operation_id, correlation_id, dhc_job_id))
        return {"dhc_job_id": dhc_job_id, "state": "CANCELLED"}


class DHCBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY,payload TEXT,state TEXT,receipt TEXT)")
        self.db.execute("CREATE TABLE gates(job TEXT PRIMARY KEY,ticket TEXT,spec TEXT,code_hash TEXT,expires INTEGER,failures INTEGER,phase TEXT)")
        self.db.execute("CREATE TABLE timeline(seq INTEGER PRIMARY KEY,job TEXT,phase TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP)")
        dhc_bridge.migrate(self.db)
        self.fake = FakeDHC()
        payload = json.dumps({"goal": "read README and list three todos", "conversation": "a" * 32}, sort_keys=True)
        self.job_id = hashlib.sha256(payload.encode()).hexdigest()
        self.db.execute("INSERT INTO jobs VALUES(?,?,?,NULL)", (self.job_id, payload, "DRAFT"))
        self.db.commit()
        self.env = patch.dict(os.environ, {"DOCK_DHC_DATA_DIR": self.temp.name})
        self.env.start()
        self.addCleanup(self.env.stop)

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def call(self, action, **extra):
        result = dhc_bridge.handle(
            self.db,
            {"action": action, **extra},
            admin=True,
            readonly=False,
            client=self.fake,
        )
        self.db.commit()
        return result

    def enable(self):
        result = self.call("enable", confirmed=True)
        self.assertEqual(result["status"], "LIVE")

    def draft(self):
        return self.call("draft", job_id=self.job_id, confirmed=True)

    def approve(self):
        self.db.execute("UPDATE jobs SET state='REQUESTED' WHERE id=?", (self.job_id,))
        self.db.execute(
            "INSERT INTO gates VALUES(?,?,?,?,?,0,'APPROVED')",
            (self.job_id, "a" * 32, "{}", "", 2**31),
        )
        self.db.commit()

    def request(self):
        self.db.execute("UPDATE jobs SET state='REQUESTED' WHERE id=?", (self.job_id,))
        self.db.commit()

    def test_health_only_never_enables_bridge(self):
        class NoRoute(FakeDHC):
            def capabilities(self):
                raise DHCContractError("route not found", code="CONTRACT_MISMATCH")

        result = dhc_bridge.handle(
            self.db, {"action": "enable", "confirmed": True},
            admin=True, readonly=False, client=NoRoute(),
        )
        self.assertEqual(result["status"], "HEALTH_ONLY")
        self.assertIsNone(self.db.execute("SELECT data FROM plugin_config WHERE id=?", (dhc_bridge.CONFIG_KEY,)).fetchone())

    def test_draft_idempotency_and_same_database_link(self):
        self.enable()
        first = self.draft()
        second = self.draft()
        self.assertEqual(first["status"], "DRAFT")
        self.assertTrue(second["reused"])
        self.assertNotEqual(first["job"]["mneme_job_id"], first["job"]["dhc_job_id"])
        self.assertEqual(sum(c[0] == "draft" for c in self.fake.calls), 1)

    def test_bound_job_cannot_fall_back_to_local_cli_executor(self):
        self.enable()
        self.draft()

        @contextmanager
        def use_synthetic_db():
            yield self.db

        with patch.object(hub, "ledger", use_synthetic_db):
            with self.assertRaisesRegex(ValueError, "assigned to DHC Bridge"):
                hub.launch(self.job_id, direct=True)

    def test_host_confirmation_uses_existing_gate_and_dispatches_once(self):
        self.enable()
        draft = self.draft()
        self.request()
        args = {
            "mneme_job_id": self.job_id,
            "operation_id": draft["job"]["operation_id"],
            "correlation_id": draft["job"]["correlation_id"],
            "dhc_job_id": draft["job"]["dhc_job_id"],
            "confirmed": True,
        }
        first = self.call("dispatch", **args)
        second = self.call("dispatch", **args)
        self.assertEqual(first["status"], "ACCEPTED")
        self.assertTrue(second["reused"])
        self.assertEqual(sum(c[0] == "dispatch" for c in self.fake.calls), 1)
        gate = self.db.execute("SELECT phase FROM gates WHERE job=?", (self.job_id,)).fetchone()[0]
        self.assertEqual(gate, "CONSUMED")
        spec = json.loads(self.db.execute("SELECT spec FROM gates WHERE job=?", (self.job_id,)).fetchone()[0])
        self.assertEqual(spec["executor"], "dhc")
        self.assertEqual(spec["dhc_job_id"], draft["job"]["dhc_job_id"])

    def test_draft_timeout_keeps_ids_and_does_not_resend(self):
        self.enable()
        self.fake.fail_draft = True
        first = self.draft()
        second = self.draft()
        self.assertEqual(first["status"], "UNKNOWN")
        self.assertEqual(first["job"]["operation_id"], second["job"]["operation_id"])
        self.assertEqual(first["job"]["correlation_id"], second["job"]["correlation_id"])
        self.assertIsNone(first["job"]["dhc_job_id"])
        self.assertTrue(second["reused"])
        self.assertEqual(sum(c[0] == "draft" for c in self.fake.calls), 1)

    def test_missing_host_confirmation_never_dispatches(self):
        self.enable()
        draft = self.draft()
        args = {"mneme_job_id": self.job_id, "operation_id": draft["job"]["operation_id"],
                "correlation_id": draft["job"]["correlation_id"], "dhc_job_id": draft["job"]["dhc_job_id"],
                "confirmed": False}
        result = self.call("dispatch", **args)
        self.assertEqual(result["status"], "CONFIRMATION_REQUIRED")
        self.assertEqual(sum(c[0] == "dispatch" for c in self.fake.calls), 0)

    def test_confirmation_before_request_is_rejected(self):
        self.enable()
        self.draft()
        probe = self.fake.capabilities

        def late_request():
            self.request()
            return probe()

        self.fake.capabilities = late_request
        result = self.call("dispatch", job_id=self.job_id, confirmed=True)
        self.assertEqual(result["status"], "APPROVAL_REQUIRED")
        self.assertEqual(self.db.execute("SELECT count(*) FROM gates").fetchone()[0], 0)
        self.assertFalse(any(c[0] == "dispatch" for c in self.fake.calls))

    def test_confirmation_cannot_cross_withdraw_and_request(self):
        self.enable()
        self.draft()
        self.request()
        probe = self.fake.capabilities

        def replace_request():
            for state, phase in (("DRAFT", "WITHDRAWN"), ("REQUESTED", "REQUESTED")):
                self.db.execute("UPDATE jobs SET state=? WHERE id=?", (state, self.job_id))
                self.db.execute("INSERT INTO timeline(job,phase) VALUES(?,?)", (self.job_id, phase))
                self.db.commit()
            return probe()

        self.fake.capabilities = replace_request
        result = self.call("dispatch", job_id=self.job_id, confirmed=True)
        self.assertEqual(result["status"], "STALE")
        self.assertEqual(self.db.execute("SELECT count(*) FROM gates").fetchone()[0], 0)
        self.assertFalse(any(c[0] == "dispatch" for c in self.fake.calls))
        self.fake.capabilities = probe
        self.call("dispatch", job_id=self.job_id, confirmed=True)
        self.assertEqual(sum(c[0] == "dispatch" for c in self.fake.calls), 1)

    def test_unrelated_approval_gate_cannot_authorize_dhc(self):
        self.enable()
        draft = self.draft()
        self.approve()
        args = {"mneme_job_id": self.job_id, "operation_id": draft["job"]["operation_id"],
                "correlation_id": draft["job"]["correlation_id"], "dhc_job_id": draft["job"]["dhc_job_id"],
                "confirmed": True}
        result = self.call("dispatch", **args)
        self.assertEqual(result["status"], "APPROVAL_REQUIRED")
        self.assertEqual(sum(c[0] == "dispatch" for c in self.fake.calls), 0)

    def test_unknown_dispatch_does_not_retry(self):
        self.enable()
        draft = self.draft()
        self.request()
        self.fake.fail_dispatch = True
        args = {"mneme_job_id": self.job_id, "operation_id": draft["job"]["operation_id"],
                "correlation_id": draft["job"]["correlation_id"], "dhc_job_id": draft["job"]["dhc_job_id"],
                "confirmed": True}
        first = self.call("dispatch", **args)
        second = self.call("dispatch", **args)
        self.assertEqual(first["status"], "UNKNOWN")
        self.assertTrue(second["reused"])
        self.assertEqual(sum(c[0] == "dispatch" for c in self.fake.calls), 1)

    def test_status_and_receipt_readback_never_dispatch(self):
        self.enable()
        draft = self.draft()
        self.request()
        args = {"mneme_job_id": self.job_id, "operation_id": draft["job"]["operation_id"],
                "correlation_id": draft["job"]["correlation_id"], "dhc_job_id": draft["job"]["dhc_job_id"]}
        args["confirmed"] = True
        self.call("dispatch", **args)
        before = sum(c[0] == "dispatch" for c in self.fake.calls)
        self.fake.next_status = "COMPLETED"
        status = self.call("status_job", **args)
        receipt = self.call("receipt", **args)
        again = self.call("receipt", **args)
        self.assertEqual(status["status"], "COMPLETED")
        self.assertEqual(receipt["job"]["receipt"]["result"]["summary"], "synthetic read-only result")
        self.assertTrue(again["reused"])
        self.assertEqual(sum(c[0] == "dispatch" for c in self.fake.calls), before)
        self.assertEqual(sum(c[0] == "receipt" for c in self.fake.calls), 1)

    def test_mismatched_status_job_id_cannot_update_current_job(self):
        self.enable()
        draft = self.draft()
        self.request()
        args = {"mneme_job_id": self.job_id, "operation_id": draft["job"]["operation_id"],
                "correlation_id": draft["job"]["correlation_id"], "dhc_job_id": draft["job"]["dhc_job_id"],
                "confirmed": True}
        self.call("dispatch", **args)
        self.fake.status = lambda operation_id, correlation_id, dhc_job_id: {
            "dhc_job_id": "another-dhc-job", "state": "COMPLETED"
        }
        result = self.call("status_job", **args)
        mapping = dhc_bridge._read_job_link(self.db, self.job_id)
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertIsNone(mapping.get("receipt"))
        row = self.db.execute("SELECT receipt FROM jobs WHERE id=?", (self.job_id,)).fetchone()
        self.assertNotIn("another-dhc-job", row[0] or "")

    def test_cancel_is_only_requested_once(self):
        self.enable()
        draft = self.draft()
        args = {"mneme_job_id": self.job_id, "operation_id": draft["job"]["operation_id"],
                "correlation_id": draft["job"]["correlation_id"], "dhc_job_id": draft["job"]["dhc_job_id"],
                "confirmed": True}
        first = self.call("cancel", **args)
        second = self.call("cancel", **args)
        self.assertEqual(first["status"], "CANCELLED")
        self.assertTrue(second["reused"])
        self.assertEqual(sum(c[0] == "cancel" for c in self.fake.calls), 1)

    def _interleave(self, slow_method, *actions):
        """Finish other requests on a second connection before returning the reply."""
        path = os.path.join(self.temp.name, "race.sqlite")
        primary = sqlite3.connect(path, timeout=0)
        primary.row_factory = sqlite3.Row
        self.db.backup(primary)
        self.db.close()
        self.db = primary
        original = getattr(self.fake, slow_method)

        def delayed(*args):
            reply = original(*args)
            setattr(self.fake, slow_method, original)
            self.assertFalse(primary.in_transaction)
            peer = sqlite3.connect(path, timeout=0)
            peer.row_factory = sqlite3.Row
            try:
                for action, expected in actions:
                    with peer:
                        result = dhc_bridge.handle(
                            peer, dict(action=action, job_id=self.job_id, confirmed=True),
                            admin=True, client=self.fake,
                        )
                        self.assertEqual(result["status"], expected)
            finally:
                peer.close()
            return reply

        setattr(self.fake, slow_method, delayed)
        return path

    def test_draft_poll_preserves_local_request(self):
        self.enable()
        self.draft()
        self.request()
        self.fake.next_status = "DRAFT"
        result = self.call("status_job", job_id=self.job_id)
        self.assertEqual(result["job"]["mneme_state"], "REQUESTED")
        self.assertEqual(self.call("dispatch", job_id=self.job_id, confirmed=True)["status"], "ACCEPTED")

    def test_slow_poll_cannot_erase_cancel_even_after_reopen(self):
        self.enable()
        self.draft()
        self.request()
        self.call("dispatch", job_id=self.job_id, confirmed=True)
        path = self._interleave("status", ("cancel", "CANCELLED"))
        result = self.call("status_job", job_id=self.job_id)
        self.assertEqual(result["status"], "CANCELLED")
        self.db.close()
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.assertEqual(self.call("status_job", job_id=self.job_id)["status"], "CANCELLED")
        self.assertTrue(self.call("cancel", job_id=self.job_id, confirmed=True)["reused"])
        self.assertEqual(sum(c[0] == "cancel" for c in self.fake.calls), 1)

    def test_slow_draft_poll_cannot_erase_dispatch(self):
        self.enable()
        self.draft()
        self.request()
        self.fake.next_status = "DRAFT"
        self._interleave("status", ("dispatch", "ACCEPTED"))
        self.assertEqual(self.call("status_job", job_id=self.job_id)["status"], "ACCEPTED")
        self.assertTrue(self.call("dispatch", job_id=self.job_id, confirmed=True)["reused"])
        self.assertEqual(sum(c[0] == "dispatch" for c in self.fake.calls), 1)

    def test_late_dispatch_ack_preserves_cancel(self):
        self.enable()
        self.draft()
        self.request()
        self._interleave("dispatch", ("cancel", "CANCELLED"))
        result = self.call("dispatch", job_id=self.job_id, confirmed=True)
        self.assertEqual(result["status"], "CANCELLED")
        self.assertTrue(self.call("cancel", job_id=self.job_id, confirmed=True)["reused"])

    def test_late_poll_preserves_receipt(self):
        self.enable()
        self.draft()
        self.request()
        self.call("dispatch", job_id=self.job_id, confirmed=True)
        self.fake.next_status = "COMPLETED"
        self._interleave("status", ("status_job", "COMPLETED"), ("receipt", "COMPLETED"))
        result = self.call("status_job", job_id=self.job_id)
        self.assertIsNotNone(result["job"]["receipt"])
        self.assertTrue(self.call("receipt", job_id=self.job_id)["reused"])
        self.assertEqual(sum(c[0] == "receipt" for c in self.fake.calls), 1)

    def test_disable_during_preflight_prevents_dispatch(self):
        self.enable()
        self.draft()
        self.request()
        self._interleave("capabilities", ("disable", "OK"))
        result = self.call("dispatch", job_id=self.job_id, confirmed=True)
        self.assertEqual(result["status"], "DISABLED")
        self.assertFalse(any(c[0] == "dispatch" for c in self.fake.calls))

    def test_unprivileged_write_is_rejected(self):
        result = dhc_bridge.handle(
            self.db, {"action": "enable", "confirmed": True},
            admin=False, readonly=False, client=self.fake,
        )
        self.assertEqual(result["status"], "READ_ONLY")
        self.assertFalse(self.fake.calls)


if __name__ == "__main__":
    unittest.main()

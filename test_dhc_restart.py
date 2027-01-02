"""Real Hub subprocess, disposable loopback DHC fixture. No external executor."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import continuity
import hub
from tools.check_dhc_bridge import (
    DHCHandler, DHCState, ROOT, SYNTHETIC_TOKEN, _api, _wait_hub,
)


class LostDispatchReply(DHCHandler):
    def _send(self, code, payload):
        if self.path.endswith("/dispatch") and code == 200:
            # The fixture has accepted the job, but the Hub receives no reply.
            self.close_connection = True
            return
        return super()._send(code, payload)


@contextmanager
def running_hub(env):
    with subprocess.Popen(
        [sys.executable, "-B", str(ROOT / "hub.py")], cwd=ROOT, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    ) as proc:
        try:
            yield _wait_hub(proc)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()


@unittest.skipUnless(os.name == "posix", "Hub startup pipe requires POSIX select")
class RestartTests(unittest.TestCase):
    def test_concurrent_dispatch_and_restart_readback(self):
        self.run_case(DHCHandler)

    def test_unknown_survives_restart_without_resend(self):
        self.run_case(LostDispatchReply)

    def run_case(self, handler):
        with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(
            ("127.0.0.1", 0), handler
        ) as server:
            server.state = DHCState()
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                self.exercise(Path(tmp), server)
            finally:
                server.shutdown()
                thread.join(timeout=5)

    def exercise(self, root, server):
        data = root / "dhc"
        data.mkdir(mode=0o700)
        token = data / "owner.token"
        token.write_text(SYNTHETIC_TOKEN)
        token.chmod(0o600)
        env = dict(HOME=str(root), PATH=os.defpath, DOCK_HOME=str(root / "hub"),
                   DOCK_TEST_PORT="0", DOCK_OPERATOR_ADMIN="yes",
                   DOCK_DHC_PORT=str(server.server_port), DOCK_DHC_DATA_DIR=str(data),
                   NO_PROXY="127.0.0.1", PYTHONIOENCODING="utf-8")
        with patch.dict(os.environ, env, clear=True), hub.ledger() as db:
            cid = "a" * 32
            continuity.create(db, "Synthetic", cid)
            job = hub._insert_draft(db, dict(
                repo="synthetic/demo", base="c" * 40, goal="Read README",
                worker="opencode", mode="local patch only", revision=1,
                conversation=cid, operation="b" * 32,
            ))["id"]
        calls = server.state.calls
        with running_hub(env) as (base, login):
            host = _api(base, login, "identity")["host"]

            def call(action, **fields):
                return _api(base, login, "dhc_bridge", host=host, job_id=job,
                            action=action, **fields)

            self.assertEqual(call("enable", confirmed=True)["status"], "LIVE")
            draft = call("draft", confirmed=True)["job"]
            ids = {k: draft[k] for k in ("operation_id", "correlation_id", "dhc_job_id")}
            self.assertEqual(_api(base, login, "request_work", job_id=job)["state"], "REQUESTED")
            self.assertEqual(call("dispatch", **ids)["status"], "CONFIRMATION_REQUIRED")
            self.assertEqual(call("dispatch", confirmed=True, correlation_id="bad")["status"], "STALE")
            self.assertEqual(calls.count("dispatch"), 0)
            lost = server.RequestHandlerClass is LostDispatchReply
            barrier = threading.Barrier(2, timeout=5)

            def submit():
                barrier.wait()
                return call("dispatch", confirmed=True, **ids)["status"]

            with ThreadPoolExecutor(2) as pool:
                results = [pool.submit(submit) for _ in range(2)]
                statuses = [r.result(timeout=12) for r in results]
                self.assertIn("UNKNOWN" if lost else "ACCEPTED", statuses)
            self.assertEqual(calls.count("dispatch"), 1)
            if not lost:
                self.assertEqual(call("status_job", **ids)["status"], "COMPLETED")
                receipt = call("receipt", **ids)["job"]["receipt"]
                self.assertEqual(receipt["state"], "COMPLETED")
            old_login = login

        with running_hub(env) as (base, login):
            with self.assertRaises(HTTPError) as exc:
                _api(base, old_login, "identity")
            self.assertEqual(exc.exception.code, 403)
            exc.exception.close()
            self.assertEqual(_api(base, login, "identity")["host"], host)
            if lost:
                prior = call("dispatch", confirmed=True, **ids)
                self.assertTrue(prior["reused"])
                self.assertEqual(prior["status"], "UNKNOWN")
                self.assertEqual(call("status_job", **ids)["status"], "COMPLETED")
                receipt = call("receipt", **ids)["job"]["receipt"]
                self.assertEqual(receipt["state"], "COMPLETED")
            saved = call("receipt", **ids)["job"]
            self.assertEqual(saved["mneme_job_id"], job)
            self.assertEqual(saved["receipt"], receipt)
            self.assertTrue(call("dispatch", confirmed=True, **ids)["reused"])
            self.assertEqual([calls.count(k) for k in ("draft", "dispatch", "receipt")], [1, 1, 1])

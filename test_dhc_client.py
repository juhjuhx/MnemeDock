"""DHC bridge v1 客戶端測試：合成 owner.token + 計數的本地假 HTTP 伺服器。

不連真實 DHC、不碰資料庫、不執行真派工、不呼叫模型。
"""

import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from integrations.dhc.client import (
    CONTRACT,
    CONTRACT_VERSION,
    DEFAULT_HOST,
    DEFAULT_PORT,
    DHCClient,
    DHCConflict,
    DHCConfigError,
    DHCContractError,
    DHC_RUST_SHA,
    DHCUnauthorized,
    DHCUnknown,
)

CONTRACT_DOC = json.loads((ROOT / "docs" / "DHC-BRIDGE-V1.json").read_text())
SYNTHETIC_TOKEN = "synthetic-test-owner-token-do-not-ship"


def _hex32(seed):
    return uuid.uuid5(uuid.NAMESPACE_URL, "dhc-" + seed).hex


class CountingHandler(http.server.BaseHTTPRequestHandler):
    """假 DHC 處理器：記錄每個請求的 path、headers 與 body。"""

    def log_message(self, *args):
        pass

    def do_GET(self):
        server = self.server
        server.requests.append(
            {
                "path": self.path,
                "host": self.headers.get("Host"),
                "origin": self.headers.get("Origin"),
                "auth": self.headers.get("Authorization"),
                "body": None,
            }
        )
        handler = server.routes.get("GET " + self.path)
        if handler is None:
            self.send_response(404)
            self.end_headers()
            return
        status, payload = handler()
        raw = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        server = self.server
        raw_body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        server.requests.append(
            {
                # BaseHTTPRequestHandler collapses leading // in self.path.
                "target": self.requestline.split()[1],
                "path": self.path,
                "host": self.headers.get("Host"),
                "origin": self.headers.get("Origin"),
                "auth": self.headers.get("Authorization"),
                "body": json.loads(raw_body.decode()),
            }
        )
        route = self.path.split("/")
        method = route[-1]
        handler = server.routes.get(method)
        if handler is None:
            self.send_response(404)
            self.end_headers()
            return
        status, payload = handler()
        if status in (401, 403):
            self.send_response(status)
            self.end_headers()
            return
        raw = json.dumps(payload).encode()
        if status == 444:
            self.send_response(200)
            self.end_headers()
            self.wfile.flush()
            self.wfile.close()
            self.connection.close()
            raise ConnectionError("test-close")
        if status == 302:
            self.send_response(302)
            self.send_header("Location", payload["location"])
            self.end_headers()
            return
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class CountingServer:
    def __init__(self, routes, host="127.0.0.1"):
        self.host = host
        self.routes = routes
        self.requests = []
        self.server = http.server.ThreadingHTTPServer((host, 0), CountingHandler)
        self.server.requests = self.requests
        self.server.routes = routes
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def request_count(self):
        return len(self.requests)

    def last_request(self):
        return self.requests[-1]

    def requests_for(self, method):
        return [
            r
            for r in self.requests
            if r["path"] == "/api/v1/integrations/mnemedock/v1/" + method
        ]


class TokenDirectory:
    """暫時 DHC 資料目錄，含 0600 的合成 owner.token。"""

    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="dhc-data-"))
        self.token_file = self.dir / "owner.token"
        self.token_file.write_text(SYNTHETIC_TOKEN + "\n")
        os.chmod(str(self.token_file), 0o600)

    def remove(self):
        shutil.rmtree(str(self.dir), ignore_errors=True)

    def chmod(self, mode):
        os.chmod(str(self.token_file), mode)

    def write_token(self, value):
        self.token_file.write_text(value)
        os.chmod(str(self.token_file), 0o600)


def make_client(server, token_dir, timeout=2.0, max_response_bytes=None):
    if max_response_bytes is None:
        max_response_bytes = 1024 * 1024
    return DHCClient(
        host=server.host,
        port=server.port,
        dhc_data_dir=str(token_dir.dir),
        timeout=timeout,
        max_response_bytes=max_response_bytes,
    )


class FakeDHCTestBase(unittest.TestCase):
    def setUp(self):
        self.token_dir = TokenDirectory()

    def tearDown(self):
        self.token_dir.remove()
        if getattr(self, "server", None) is not None:
            self.server.close()


class DHCClientBasicTests(FakeDHCTestBase):
    def _standard_routes(self):
        return {
            "capabilities": lambda: (200, {"version": 1, "methods": ["draft", "dispatch", "status", "receipt", "cancel"]}),
            "draft": lambda: (200, {"dhc_job_id": "job-1", "state": "DRAFT"}),
            "dispatch": lambda: (200, {"dhc_job_id": "job-1", "state": "ACCEPTED"}),
            "status": lambda: (200, {"dhc_job_id": "job-1", "state": "COMPLETED"}),
            "receipt": lambda: (200, {"dhc_job_id": "job-1", "state": "COMPLETED", "result": {"summary": "synthetic"}, "evidence": ["fixture://result/1"]}),
            "cancel": lambda: (200, {"dhc_job_id": "job-2", "state": "CANCELLED"}),
        }

    def test_all_six_methods_hit_expected_routes_with_correct_headers(self):
        op, corr = _hex32("op"), _hex32("corr")
        self.server = CountingServer(self._standard_routes())
        client = make_client(self.server, self.token_dir)
        self.assertEqual(
            client.capabilities()["methods"],
            ["draft", "dispatch", "status", "receipt", "cancel"],
        )
        self.assertEqual(client.draft(op, corr, "synthetic goal")["state"], "DRAFT")
        self.assertEqual(
            client.dispatch(op, corr, "job-1", "approval-1")["state"], "ACCEPTED"
        )
        self.assertEqual(client.status(op, corr, "job-1")["state"], "COMPLETED")
        self.assertEqual(
            client.receipt(op, corr, "job-1")["evidence"], ["fixture://result/1"]
        )
        self.assertEqual(client.cancel(op, corr, "job-2")["state"], "CANCELLED")
        self.assertEqual(self.server.request_count(), 6)
        methods = ("capabilities", "draft", "dispatch", "status", "receipt", "cancel")
        for req, method in zip(self.server.requests, methods, strict=True):
            expected = "/api/v1/integrations/mnemedock/v1/" + method
            self.assertEqual(req["target"], expected)
            self.assertEqual(req["path"], expected)
            self.assertEqual(req["host"], "127.0.0.1:%d" % self.server.port)
            self.assertEqual(
                req["origin"], "http://127.0.0.1:%d" % self.server.port
            )
            self.assertEqual(req["auth"], "Bearer " + SYNTHETIC_TOKEN)

    def test_health_is_unauthenticated_and_does_not_claim_bridge_support(self):
        self.server = CountingServer(
            {
                "GET /api/v1/health": lambda: (
                    200,
                    {"status": "ok", "version": "0.1.0", "schema_version": 7},
                )
            }
        )
        client = DHCClient(host="127.0.0.1", port=self.server.port)
        self.assertEqual(
            client.health(),
            {"status": "ok", "version": "0.1.0", "schema_version": 7},
        )
        req = self.server.last_request()
        self.assertEqual(req["path"], "/api/v1/health")
        self.assertEqual(req["host"], "127.0.0.1:%d" % self.server.port)
        self.assertIsNone(req["auth"])
        self.assertEqual(self.server.request_count(), 1)

    def test_token_is_reread_on_every_call(self):
        op, corr = _hex32("a"), _hex32("b")
        self.token_dir.write_token(SYNTHETIC_TOKEN)
        self.server = CountingServer(
            {"status": lambda: (200, {"dhc_job_id": "job-1", "state": "RUNNING"})}
        )
        client = make_client(self.server, self.token_dir)
        client.status(op, corr, "job-1")
        self.token_dir.write_token(SYNTHETIC_TOKEN + "-rotated")
        client.status(op, corr, "job-1")
        self.assertEqual(
            self.server.last_request()["auth"],
            "Bearer " + SYNTHETIC_TOKEN + "-rotated",
        )
        self.assertEqual(self.server.request_count(), 2)

    def test_server_idempotency_keeps_duplicate_dispatch_to_one_execution(self):
        op, corr = _hex32("c"), _hex32("d")
        executions = []
        bodies = {}
        self.server = CountingServer({})

        def dispatch():
            request = self.server.requests[-1]["body"]
            prior = bodies.get(request["operation_id"])
            frozen = {k: request[k] for k in ("correlation_id", "dhc_job_id", "approval_ref")}
            if prior is not None and prior != frozen:
                return 409, {"error": {"code": "IDEMPOTENCY_MISMATCH", "message": SYNTHETIC_TOKEN}}
            if prior is None:
                bodies[request["operation_id"]] = frozen
                executions.append(request["operation_id"])
            return 200, {"dhc_job_id": request["dhc_job_id"], "state": "ACCEPTED"}

        self.server.routes["dispatch"] = dispatch
        client = make_client(self.server, self.token_dir)
        client.dispatch(op, corr, "job-1", "approval-1")
        client.dispatch(op, corr, "job-1", "approval-1")
        self.assertEqual(len(self.server.requests_for("dispatch")), 2)
        self.assertEqual(len(executions), 1)
        with self.assertRaises(DHCConflict) as ctx:
            client.dispatch(op, corr, "job-1", "different-approval")
        self.assertEqual(ctx.exception.code, "IDEMPOTENCY_MISMATCH")
        self.assertNotIn(SYNTHETIC_TOKEN, str(ctx.exception))
        self.assertEqual(len(executions), 1)


class DHCClientHostTests(FakeDHCTestBase):
    def test_non_loopback_hosts_rejected(self):
        for bad in (
            "10.0.0.1",
            "8.8.8.8",
            "example.com",
            "0.0.0.0",
            "::",
            "192.168.1.1",
            "1271.0.0.1",
        ):
            with self.assertRaises(DHCConfigError, msg=bad):
                DHCClient(host=bad, port=DEFAULT_PORT)

    def test_loopback_hosts_accepted(self):
        for good in (DEFAULT_HOST, "127.0.0.1"):
            self.assertEqual(DHCClient(host=good, port=DEFAULT_PORT).port, DEFAULT_PORT)
        for bad in ("127.0.0.5", "::1", "[::1]"):
            with self.assertRaises(DHCConfigError, msg=bad):
                DHCClient(host=bad, port=DEFAULT_PORT)

    def test_bad_port_rejected(self):
        for bad in (0, 65536, -1, "abc", True, 7788.5):
            with self.assertRaises(DHCConfigError, msg=repr(bad)):
                DHCClient(host=DEFAULT_HOST, port=bad)

    def test_defaults_match_contract(self):
        self.assertEqual((DEFAULT_HOST, DEFAULT_PORT), ("127.0.0.1", 7788))


class DHCClientTokenSecurityTests(FakeDHCTestBase):
    def _client(self):
        self.server = CountingServer(
            {"capabilities": lambda: (200, {"version": 1, "methods": []})}
        )
        return make_client(self.server, self.token_dir)

    def test_missing_token_file(self):
        self.token_dir.token_file.unlink()
        with self.assertRaises(DHCConfigError):
            self._client().capabilities()

    def test_mode_0604_rejected(self):
        self.token_dir.chmod(0o604)
        with self.assertRaises(DHCConfigError):
            self._client().capabilities()

    def test_mode_0640_rejected(self):
        self.token_dir.chmod(0o640)
        with self.assertRaises(DHCConfigError):
            self._client().capabilities()

    def test_mode_0660_rejected(self):
        self.token_dir.chmod(0o660)
        with self.assertRaises(DHCConfigError):
            self._client().capabilities()

    def test_symlink_rejected(self):
        real = self.token_dir.dir / "real.token"
        real.write_text(SYNTHETIC_TOKEN)
        os.chmod(str(real), 0o600)
        self.token_dir.token_file.unlink()
        os.symlink(str(real), str(self.token_dir.token_file))
        with self.assertRaises(DHCConfigError):
            self._client().capabilities()

    def test_directory_rejected(self):
        self.token_dir.token_file.unlink()
        self.token_dir.token_file.mkdir()
        with self.assertRaises(DHCConfigError):
            self._client().capabilities()

    def test_foreign_owner_rejected(self):
        try:
            os.chown(str(self.token_dir.token_file), 1, 1)
        except PermissionError:
            self.skipTest("cannot chown in this environment")
        with self.assertRaises(DHCConfigError):
            self._client().capabilities()

    def test_token_value_never_in_exception_messages(self):
        self.token_dir.chmod(0o604)
        client = self._client()
        with self.assertRaises(DHCConfigError) as ctx:
            client.capabilities()
        self.assertNotIn(SYNTHETIC_TOKEN, str(ctx.exception))

        self.token_dir.chmod(0o600)
        self.server = CountingServer({"capabilities": lambda: (401, None)})
        client2 = make_client(self.server, self.token_dir)
        with self.assertRaises(DHCUnauthorized) as ctx2:
            client2.capabilities()
        self.assertNotIn(SYNTHETIC_TOKEN, str(ctx2.exception))

    def test_token_value_not_hardcoded_in_client_module(self):
        module = sys.modules["integrations.dhc.client"]
        source = Path(module.__file__).read_text()
        self.assertNotIn(SYNTHETIC_TOKEN, source)


class DHCClientIdValidationTests(FakeDHCTestBase):
    def setUp(self):
        super().setUp()
        self.server = CountingServer(
            {"draft": lambda: (200, {"dhc_job_id": "j", "state": "DRAFT"})}
        )
        self.client = make_client(self.server, self.token_dir)

    def test_short_id_rejected(self):
        with self.assertRaises(DHCContractError):
            self.client.draft("abc", _hex32("x"), "g")

    def test_non_lowercase_hex_rejected(self):
        with self.assertRaises(DHCContractError):
            self.client.draft("F" * 32, _hex32("y"), "g")

    def test_non_hex_chars_rejected(self):
        with self.assertRaises(DHCContractError):
            self.client.draft("g" * 32, _hex32("z"), "g")

    def test_correct_ids_accepted(self):
        self.assertEqual(self.client.draft(_hex32("ok"), _hex32("ok2"), "g")["state"], "DRAFT")

    def test_bad_correlation_id_rejected(self):
        with self.assertRaises(DHCContractError):
            self.client.status(_hex32("a"), "not-an-id", "job-1")

    def test_no_network_call_when_ids_bad(self):
        before = self.server.request_count()
        with self.assertRaises(DHCContractError):
            self.client.dispatch("0" * 33, _hex32("k"), "job-1", "approval")
        self.assertEqual(self.server.request_count(), before)


class DHCClientResponseTests(FakeDHCTestBase):
    def test_wrong_state_rejected(self):
        self.server = CountingServer(
            {"status": lambda: (200, {"dhc_job_id": "j", "state": "BOGUS"})}
        )
        client = make_client(self.server, self.token_dir)
        with self.assertRaises(DHCContractError):
            client.status(_hex32("a"), _hex32("b"), "j")

    def test_oversized_response_rejected(self):
        big = {"dhc_job_id": "j", "state": "COMPLETED", "result": "x" * 4000}
        self.server = CountingServer({"receipt": lambda: (200, big)})
        client = make_client(self.server, self.token_dir, max_response_bytes=1024)
        with self.assertRaises(DHCContractError):
            client.receipt(_hex32("a"), _hex32("b"), "j")

    def test_non_object_response_rejected(self):
        self.server = CountingServer({"capabilities": lambda: (200, [1, 2, 3])})
        client = make_client(self.server, self.token_dir)
        with self.assertRaises(DHCContractError):
            client.capabilities()

    def test_409_conflict_preserved_with_payload(self):
        conflict = {"error": {"code": "STATE_CHANGE", "message": "safe detail"}, "dhc_job_id": "job-1"}
        self.server = CountingServer({"dispatch": lambda: (409, conflict)})
        client = make_client(self.server, self.token_dir)
        with self.assertRaises(DHCConflict) as ctx:
            client.dispatch(_hex32("a"), _hex32("b"), "job-1", "approval")
        self.assertEqual(ctx.exception.code, "STATE_CHANGE")
        self.assertFalse(hasattr(ctx.exception, "payload"))
        self.assertEqual(len(self.server.requests_for("dispatch")), 1)

    def test_redirect_is_rejected_without_following_external_location(self):
        self.server = CountingServer({"capabilities": lambda: (302, {"location": "https://example.invalid/"})})
        client = make_client(self.server, self.token_dir)
        with self.assertRaises(DHCContractError):
            client.capabilities()
        self.assertEqual(self.server.request_count(), 1)

    def test_401_maps_to_unauthorized_without_retry(self):
        self.server = CountingServer({"draft": lambda: (401, None)})
        client = make_client(self.server, self.token_dir)
        with self.assertRaises(DHCUnauthorized):
            client.draft(_hex32("a"), _hex32("b"), "goal")
        self.assertEqual(len(self.server.requests_for("draft")), 1)

    def test_404_raises_contract_error(self):
        self.server = CountingServer({})
        client = make_client(self.server, self.token_dir)
        with self.assertRaises(DHCContractError):
            client.status(_hex32("a"), _hex32("b"), "job-1")

    def test_job_scoped_responses_must_match_requested_dhc_job_id(self):
        op, corr = _hex32("response-job-check"), _hex32("response-correlation")
        cases = (
            ("dispatch", lambda c: c.dispatch(op, corr, "expected-job", "approval-ref")),
            ("status", lambda c: c.status(op, corr, "expected-job")),
            ("receipt", lambda c: c.receipt(op, corr, "expected-job")),
            ("cancel", lambda c: c.cancel(op, corr, "expected-job")),
        )
        for method, call in cases:
            with self.subTest(method=method):
                self.server = CountingServer(
                    {method: lambda: (
                        200,
                        {"dhc_job_id": "different-job", "state": "COMPLETED",
                         "result": {"summary": "must not be stored"}, "evidence": []},
                    )}
                )
                client = make_client(self.server, self.token_dir)
                with self.assertRaises(DHCContractError):
                    call(client)
                self.assertEqual(self.server.request_count(), 1)
                self.server.close()
                self.server = None


class DHCClientUnknownTests(FakeDHCTestBase):
    def test_connection_lost_returns_unknown_without_retry(self):
        self.server = CountingServer({"status": lambda: (444, None)})
        client = make_client(self.server, self.token_dir)
        op, corr = _hex32("u"), _hex32("v")
        with self.assertRaises(DHCUnknown) as ctx:
            client.status(op, corr, "job-1")
        self.assertEqual(ctx.exception.operation_id, op)
        self.assertEqual(ctx.exception.correlation_id, corr)
        self.assertEqual(ctx.exception.dhc_job_id, "job-1")
        self.assertEqual(len(self.server.requests_for("status")), 1)
        # 同 ID 查 status（呼叫端決策，非自動重送）
        self.server2 = CountingServer(
            {"status": lambda: (200, {"dhc_job_id": "job-1", "state": "UNKNOWN"})}
        )
        client2 = make_client(self.server2, self.token_dir)
        self.assertEqual(client2.status(op, corr, "job-1")["state"], "UNKNOWN")

    def test_timeout_returns_unknown_without_retry(self):
        def slow():
            time.sleep(1.0)
            return (200, {"dhc_job_id": "job-1", "state": "RUNNING"})

        self.server = CountingServer({"dispatch": slow})
        client = make_client(self.server, self.token_dir, timeout=0.2)
        op, corr = _hex32("t"), _hex32("t2")
        with self.assertRaises(DHCUnknown) as ctx:
            client.dispatch(op, corr, "job-1", "approval")
        self.assertIn("timeout", ctx.exception.detail)
        self.assertEqual(len(self.server.requests_for("dispatch")), 1)

    def test_exact_response_limit_is_accepted(self):
        result = "x" * 1014
        payload = {"dhc_job_id": "j", "state": "COMPLETED", "result": result, "evidence": []}
        raw = json.dumps(payload).encode()
        self.assertGreaterEqual(len(raw), 1024)
        self.server = CountingServer({"receipt": lambda: (200, payload)})
        client = make_client(self.server, self.token_dir, max_response_bytes=len(raw))
        self.assertEqual(client.receipt(_hex32("a"), _hex32("b"), "j")["result"], result)


class DHCClientContractTests(unittest.TestCase):
    def test_contract_is_future_only_and_matches_client(self):
        self.assertEqual(CONTRACT_DOC["deployment"], "future-only")
        self.assertEqual(
            set(CONTRACT_DOC["methods"]),
            {"capabilities", "draft", "dispatch", "status", "receipt", "cancel"},
        )
        import integrations.dhc.client as mod

        self.assertEqual(
            mod.DHC_RUST_SHA, "fed5b59e51a870418c7683f56225a46bd4d93ecd"
        )
        self.assertEqual(mod.CONTRACT, "mnemedock.dhc.bridge")
        self.assertEqual(mod.CONTRACT_VERSION, 1)
        self.assertEqual(mod.DEFAULT_HOST, "127.0.0.1")
        self.assertEqual(mod.DEFAULT_PORT, 7788)

    def test_client_exposes_six_methods(self):
        client = DHCClient(host=DEFAULT_HOST, port=DEFAULT_PORT)
        for name in ("capabilities", "draft", "dispatch", "status", "receipt", "cancel"):
            self.assertTrue(hasattr(client, name), name)
        self.assertIsNone(client.dhc_data_dir)

    def test_sequence_fixture_shape_matches_client_calls(self):
        sequence = json.loads(
            (ROOT / "tests" / "fixtures" / "dhc-bridge-v1" / "sequence.json").read_text()
        )
        self.assertEqual(sequence[0]["method"], "capabilities")
        for entry in sequence[1:]:
            for key in ("operation_id", "correlation_id"):
                value = entry["request"][key]
                self.assertEqual(len(value), 32)
                self.assertTrue(set(value) <= set("0123456789abcdef"))
                self.assertEqual(value, value.lower())


if __name__ == "__main__":
    unittest.main()

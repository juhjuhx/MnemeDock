import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from dhc_health_probe import probe


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.calls.append((self.command, self.path, self.headers.get("Authorization")))
        self.send_response(self.server.code)
        self.send_header("Content-Type", self.server.content_type)
        self.send_header("Location", "http://127.0.0.1:1/other")
        self.end_headers()
        self.wfile.write(self.server.body)

    def log_message(self, *args):
        pass


class HealthProbeTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.calls = []
        self.server.code = 200
        self.server.content_type = "application/json"
        self.health = dict(status="ok", version="0.5.0", environment="trial",
                           proof=None, schema_version=1)
        self.set_body(self.health)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_port

    def set_body(self, obj):
        self.server.body = json.dumps(obj).encode()

    def test_opt_in_and_single_fixed_read(self):
        self.assertEqual(probe(self.port), {"status": "DISABLED"})
        self.assertEqual(probe(self.port, enabled=1), {"status": "DISABLED"})
        self.assertEqual(probe("127.0.0.1", enabled=True)["status"], "INVALID_CONFIG")
        self.assertEqual(probe(self.port, enabled=True, expected_environment="any")["status"], "INVALID_CONFIG")
        self.assertEqual(self.server.calls, [])
        result = probe(self.port, enabled=True)
        self.assertEqual(result["status"], "HEALTH_ONLY")
        self.assertEqual(result["bridge"], "NOT_AVAILABLE")
        self.assertFalse(result["authenticated"])
        self.assertEqual(self.server.calls, [("GET", "/api/v1/health", None)])

    def test_wrong_shape_environment_and_no_reflection(self):
        for update in ({"proof": "private"}, {"environment": "production"},
                       {"schema_version": True}, {"version": "fake-secret"},
                       {"status": "failed"}, {"additional": "private"}):
            with self.subTest(update=update):
                self.set_body(dict(self.health, **update))
                result = probe(self.port, enabled=True)
                self.assertEqual(result["status"], "UNVERIFIED")
                self.assertNotIn("private", json.dumps(result))
        self.assertEqual(len(self.server.calls), 6)

    def test_redirect_errors_and_malformed_body(self):
        for code in (302, 401, 404, 500):
            self.server.code = code
            self.assertEqual(probe(self.port, enabled=True)["status"], "UNAVAILABLE")
        self.server.code = 200
        self.server.body = b"x" * 4097
        self.assertEqual(probe(self.port, enabled=True)["status"], "UNVERIFIED")
        self.server.body = b"{"
        self.assertEqual(probe(self.port, enabled=True)["status"], "UNAVAILABLE")
        self.assertEqual(len(self.server.calls), 6)

    def test_timeout_once_no_retry(self):
        with patch("dhc_health_probe.http.client.HTTPConnection") as connect:
            connect.return_value.request.side_effect = TimeoutError
            self.assertEqual(probe(self.port, enabled=True)["status"], "UNAVAILABLE")
            connect.assert_called_once_with("127.0.0.1", self.port, timeout=3)
            connect.return_value.request.assert_called_once()
            connect.return_value.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()

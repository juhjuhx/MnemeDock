import json
import io
import sqlite3
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import integration_ports as ports


class MCP(BaseHTTPRequestHandler):
    calls = []

    def do_POST(self):
        obj = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.calls.append((self.path, obj["method"], self.headers.get("Mcp-Session-Id")))
        if "id" not in obj:
            self.send_response(202)
            self.end_headers()
            return
        result = ({"protocolVersion": "2025-03-26"} if obj["method"] == "initialize"
                  else {"tools": [{"name": "dock_capabilities"}]})
        data = json.dumps({"jsonrpc": "2.0", "id": obj["id"], "result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Mcp-Session-Id", "test-session")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class PortsTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        ports.migrate(self.db)
        MCP.calls = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), MCP)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def act(self, action, **args):
        return ports.handle(self.db, dict(action=action, confirmed=True, **args), True, False)

    def test_discover_lifecycle_and_revision(self):
        item = self.act("add", label="Rust bridge", port=self.server.server_port)["items"][0]
        self.assertFalse(MCP.calls)
        result = self.act("probe", id=item["id"], revision=item["revision"])
        item = result["items"][0]
        self.assertEqual(item["receipt"]["tools"], ["dock_capabilities"])
        self.assertEqual([c[1] for c in MCP.calls],
                         ["initialize", "notifications/initialized", "tools/list"])
        self.assertTrue(all(c[0] == "/mcp" for c in MCP.calls))
        self.assertEqual(MCP.calls[-1][2], "test-session")
        self.assertEqual(self.act("disable", id=item["id"], revision=1)["status"], "CONFLICT")
        item = self.act("disable", id=item["id"], revision=item["revision"])["items"][0]
        self.assertFalse(item["enabled"])
        self.assertEqual(self.act("probe", id=item["id"], revision=item["revision"])["status"], "INVALID")
        self.assertEqual(self.act("remove", id=item["id"], revision=item["revision"])["items"], [])

    def test_permissions_and_validation(self):
        self.assertEqual(ports.handle(self.db, {"action": "add"}, False, False)["status"], "READ_ONLY")
        self.assertEqual(ports.handle(self.db, {"action": "add"}, True, True)["status"], "READ_ONLY")
        self.assertEqual(ports.handle(self.db, {"action": "add"}, True, False)["status"], "CONFIRM_REQUIRED")
        for port in (0, 80, 65536, True, "1234"):
            self.assertEqual(self.act("add", label="test", port=port)["status"], "INVALID")
        self.assertEqual(self.act("add", label="http://other", port=1234)["status"], "INVALID")
        self.assertEqual(self.act("list")["items"], [])
        self.assertFalse(MCP.calls)

    def test_sse_stops_at_matching_response(self):
        class Stream:
            status = 200
            def __init__(self):
                self.body = io.BytesIO(
                    b'data: {"id":99,"result":{}}\n\n'
                    b'data: {"id":2,"result":{"tools":[]}}\n\n')
            def getheader(self, name, default=""):
                return "text/event-stream"
            def readline(self, size):
                if self.body.tell() == len(self.body.getvalue()):
                    raise AssertionError("must not wait for the stream to close")
                return self.body.readline(size)
        self.assertEqual(ports._reply(Stream(), 2), {"tools": []})

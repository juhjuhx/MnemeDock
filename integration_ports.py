"""Optional local integration profiles. Discovery never executes a tool."""
from dataclasses import dataclass
import http.client
import json
import re
import time
import uuid


@dataclass(frozen=True)
class Endpoint:
    port: int

    def __post_init__(self):
        if type(self.port) is not int or not 1024 <= self.port <= 65535:
            raise ValueError("port")


def migrate(db):
    db.execute("""CREATE TABLE IF NOT EXISTS integration_profiles(
        id TEXT PRIMARY KEY, label TEXT NOT NULL, port INTEGER NOT NULL,
        enabled INTEGER NOT NULL, revision INTEGER NOT NULL, receipt TEXT,
        UNIQUE(port))""")


def _label(value):
    if not isinstance(value, str) or not re.fullmatch(r"[\w .-]{1,48}", value):
        raise ValueError("label")
    return value


def _reply(response, request_id):
    if response.status != 200:
        raise ValueError("HTTP " + str(response.status))
    if "text/event-stream" in response.getheader("Content-Type", ""):
        # A Streamable HTTP response may stay open after the RPC result.
        # Stop at the matching SSE event rather than waiting for EOF.
        total, event, messages = 0, [], []
        while total <= 262144:
            line = response.readline(262145 - total)
            total += len(line)
            if not line:
                break
            if line.startswith(b"data:"):
                event.append(line[5:].lstrip().rstrip(b"\r\n"))
            elif line in (b"\n", b"\r\n") and event:
                message = json.loads(b"\n".join(event))
                if isinstance(message, dict) and message.get("id") == request_id:
                    messages.append(message)
                    break
                event = []
        if total > 262144:
            raise ValueError("response too large")
    else:
        data = response.read(262145)
        if len(data) > 262144:
            raise ValueError("response too large")
        messages = [json.loads(data)]
    for message in messages:
        if isinstance(message, dict) and message.get("id") == request_id:
            if "error" in message or not isinstance(message.get("result"), dict):
                raise ValueError("RPC error")
            return message["result"]
    raise ValueError("missing RPC response")


def discover(endpoint):
    """MCP Streamable HTTP: initialize and list only, never tools/call.

    Fixed numeric loopback, no redirects, environment proxies, credentials or
    arbitrary URLs. Servers requiring authentication need a separate adapter.
    """
    headers = {"Content-Type": "application/json",
               "Accept": "application/json, text/event-stream"}

    def post(method, params, ident=None):
        payload = {"jsonrpc": "2.0", "method": method, "params": params}
        if ident is not None:
            payload["id"] = ident
        conn = http.client.HTTPConnection("127.0.0.1", endpoint.port, timeout=4)
        try:
            conn.request("POST", "/mcp", json.dumps(payload), headers)
            response = conn.getresponse()
            session = response.getheader("Mcp-Session-Id")
            if session:
                if not re.fullmatch(r"[A-Za-z0-9._:-]{1,256}", session):
                    raise ValueError("invalid session")
                headers["Mcp-Session-Id"] = session
            if ident is None:
                if response.status not in (200, 202, 204):
                    raise ValueError("notification rejected")
                return {}
            return _reply(response, ident)
        finally:
            conn.close()

    init = post("initialize", {"protocolVersion": "2025-03-26",
                    "capabilities": {}, "clientInfo": {
                        "name": "MnemeDock", "version": "0.5"}}, 1)
    version = init.get("protocolVersion")
    if version not in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"):
        raise ValueError("unsupported protocol")
    headers["MCP-Protocol-Version"] = version
    post("notifications/initialized", {})
    names, cursor, seen = [], None, set()
    for n in range(10):
        result = post("tools/list", {"cursor": cursor} if cursor else {}, n + 2)
        tools = result.get("tools")
        if not isinstance(tools, list) or len(tools) > 100:
            raise ValueError("invalid tool list")
        for tool in tools:
            name = tool.get("name") if isinstance(tool, dict) else None
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", name):
                raise ValueError("invalid tool name")
            names.append(name)
        cursor = result.get("nextCursor")
        if not cursor:
            return dict(status="CONNECTED", protocol=version, tools=sorted(set(names)))
        if not isinstance(cursor, str) or len(cursor) > 512 or cursor in seen:
            raise ValueError("invalid cursor")
        seen.add(cursor)
    raise ValueError("too many pages")


def handle(db, obj, admin, readonly):
    action = obj.get("action", "list")
    def view(status):
        rows = db.execute("SELECT * FROM integration_profiles ORDER BY label,id").fetchall()
        items = [dict(id=r["id"], label=r["label"], port=r["port"],
                      enabled=bool(r["enabled"]), revision=r["revision"],
                      receipt=json.loads(r["receipt"]) if r["receipt"] else None)
                 for r in rows]
        return dict(status=status, admin=bool(admin and not readonly), items=items)
    if not admin or readonly:
        return dict(status="READ_ONLY", admin=False, items=[])
    if action == "list":
        return view("OK")
    if obj.get("confirmed") is not True:
        return view("CONFIRM_REQUIRED")
    try:
        if action == "add":
            label, endpoint = _label(obj.get("label")), Endpoint(obj.get("port"))
            db.execute("INSERT INTO integration_profiles VALUES(?,?,?,1,1,NULL)",
                       (uuid.uuid4().hex, label, endpoint.port))
            return view("OK")
        ident = obj.get("id")
        if not isinstance(ident, str) or not re.fullmatch("[a-f0-9]{32}", ident):
            return view("INVALID")
        row = db.execute("SELECT * FROM integration_profiles WHERE id=?", (ident,)).fetchone()
        if not row or type(obj.get("revision")) is not int or row["revision"] != obj["revision"]:
            return view("CONFLICT")
        if action == "disable":
            db.execute("UPDATE integration_profiles SET enabled=0,revision=revision+1 WHERE id=? AND revision=?",
                       (ident, row["revision"]))
        elif action == "enable":
            db.execute("UPDATE integration_profiles SET enabled=1,revision=revision+1 WHERE id=? AND revision=?",
                       (ident, row["revision"]))
        elif action == "remove":
            db.execute("DELETE FROM integration_profiles WHERE id=? AND revision=?", (ident, row["revision"]))
        elif action == "probe" and row["enabled"]:
            # Network calls never hold a database write lock.
            try:
                receipt = discover(Endpoint(row["port"]))
            except (OSError, ValueError, TypeError, http.client.HTTPException):
                receipt = dict(status="UNAVAILABLE")
            receipt["checked"] = int(time.time())
            updated = db.execute("""UPDATE integration_profiles SET receipt=?,revision=revision+1
                WHERE id=? AND revision=? AND enabled=1""",
                (json.dumps(receipt), ident, row["revision"]))
            if updated.rowcount != 1:
                return view("CONFLICT")
        else:
            return view("INVALID")
        return view("OK")
    except (ValueError, TypeError):
        return view("INVALID")
    except __import__("sqlite3").IntegrityError:
        return view("CONFLICT")

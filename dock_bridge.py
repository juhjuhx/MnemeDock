"""dock_bridge.py - MnemeDock dock bridge MCP stdio server (JSON Lines).

Python 3.11 standard library only. MCP version 1.0 over stdin/stdout.
Implements initialize, ping, tools/list and tools/call. Strict typed input
schemas (additionalProperties: false, exact fields only). The transport
backend (dock_transport) is implemented by the integrator and imported
lazily, only for validated tools/call requests. No storage, logging,
execution, or network in this file.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

MAX_STDIN_LINE = 65536

_HEX_64 = re.compile(r"[0-9a-f]{64}")
_HEX_32 = re.compile(r"[0-9a-f]{32}")

TOOL_NAMES = (
    "dock_capabilities",
    "dock_list_jobs",
    "dock_inspect_job",
    "dock_get_receipt",
    "dock_submit_draft",
)

TOOLS = [
    {
        "name": "dock_capabilities",
        "description": "Report dock bridge capabilities.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
            "required": [],
        },
    },
    {
        "name": "dock_list_jobs",
        "description": "List dock jobs with optional pagination.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
                "cursor": {"type": "integer", "minimum": 1},
            },
            "additionalProperties": False,
            "required": [],
        },
    },
    {
        "name": "dock_inspect_job",
        "description": "Inspect a dock job by id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            },
            "additionalProperties": False,
            "required": ["id"],
        },
    },
    {
        "name": "dock_get_receipt",
        "description": "Get a dock job receipt by id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            },
            "additionalProperties": False,
            "required": ["id"],
        },
    },
    {
        "name": "dock_submit_draft",
        "description": "Submit a dock draft.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "goal": {"type": "string", "minLength": 1, "maxLength": 2000},
                "operation": {"type": "string", "pattern": "^[0-9a-f]{32}$"},
            },
            "additionalProperties": False,
            "required": ["goal", "operation"],
        },
    },
]

_SCHEMAS = {tool["name"]: tool["inputSchema"] for tool in TOOLS}


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate(name: str, args: object) -> dict:
    """Validate ``args`` for tool ``name``; raise ``ValueError`` on failure."""
    if name not in _SCHEMAS:
        raise ValueError(f"unknown tool: {name!r}")
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    schema = _SCHEMAS[name]
    properties = schema.get("properties", {})
    required = set(schema.get("required", []))
    keys = set(args)
    missing = required - keys
    if missing:
        raise ValueError(f"missing required fields: {sorted(missing)}")
    extras = keys - set(properties)
    if extras:
        raise ValueError(f"unexpected fields: {sorted(extras)}")
    for field, spec in properties.items():
        if field not in args:
            continue
        value = args[field]
        expected = spec.get("type")
        if expected == "string":
            if not isinstance(value, str):
                raise ValueError(f"field {field!r} must be a string")
            min_length = spec.get("minLength")
            if min_length is not None and len(value) < min_length:
                raise ValueError(f"field {field!r} is too short")
            max_length = spec.get("maxLength")
            if max_length is not None and len(value) > max_length:
                raise ValueError(f"field {field!r} is too long")
            pattern = spec.get("pattern")
            if pattern is not None:
                if field == "id":
                    ok = _HEX_64.fullmatch(value) is not None
                elif field == "operation":
                    ok = _HEX_32.fullmatch(value) is not None
                else:
                    ok = re.fullmatch(pattern, value) is not None
                if not ok:
                    raise ValueError(f"field {field!r} has invalid format")
        elif expected == "integer":
            if not _is_int(value):
                raise ValueError(f"field {field!r} must be an integer")
            minimum = spec.get("minimum")
            if minimum is not None and value < minimum:
                raise ValueError(f"field {field!r} below minimum")
            maximum = spec.get("maximum")
            if maximum is not None and value > maximum:
                raise ValueError(f"field {field!r} above maximum")
        else:
            raise ValueError(f"unsupported schema type for field {field!r}")
    if name == "dock_submit_draft" and not args["goal"].strip():
        raise ValueError("field 'goal' must be non-blank")
    return args


def _error(msg_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def _send(message: dict) -> None:
    sys.stdout.write(json.dumps(message, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _handle_call(msg_id, params: dict, notification: bool):
    name = params.get("name")
    arguments = params.get("arguments")
    if notification:
        return None
    if set(params) - {"name","arguments","_meta"}:
        return _error(msg_id,-32602,"invalid params")
    if "arguments" not in params:
        arguments = {}
    if not isinstance(name, str) or name not in _SCHEMAS:
        if notification:
            return None
        return _error(msg_id, -32602, "invalid tool name")
    try:
        args = validate(name, arguments)
    except ValueError:
        if notification:
            return None
        return _error(msg_id, -32602, "invalid arguments")
    try:
        import dock_transport

        output = dock_transport.call(name, args)
    except Exception:
        if notification:
            return None
        return _error(msg_id, -32603, "transport call failed")
    if not isinstance(output, dict):
        if notification:
            return None
        return _error(msg_id, -32603, "transport returned non-object")
    if notification:
        return None
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "result": {"content": [{"type": "text", "text": json.dumps(output)}]},
    }


def handle(request: object) -> dict | None:
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or type(request.get("id")) not in (int,str):
        return None
    method = request.get("method")
    if not isinstance(method, str):
        return None
    params = request.get("params")
    if not isinstance(params, dict):
        params = {}
    notification = "id" not in request
    msg_id = request.get("id")

    if method == "initialize":
        result = {
            "protocolVersion": params.get("protocolVersion") if params.get("protocolVersion") in ("2024-11-05","2025-03-26","2025-06-18","2025-11-25") else "2025-06-18",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "dock-bridge", "version": "1.0.0"},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        return _handle_call(msg_id, params, notification)
    else:
        if notification:
            return None
        return _error(msg_id, -32601, "method not found")

    if notification:
        return None
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def main() -> None:
    stdin = sys.stdin
    while True:
        line = stdin.readline(MAX_STDIN_LINE+1)
        if not line:
            return
        if len(line) > MAX_STDIN_LINE:
            return
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except (ValueError,RecursionError):
            continue
        try:
            response = handle(request)
        except Exception:
            response = None
        if response is not None:
            _send(response)


if __name__ == "__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    main()

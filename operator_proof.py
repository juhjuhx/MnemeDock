"""OpenCode CLI output session proof validator.

Pure function: validated_session(stdout: bytes, rc: int) -> str | None.

Accepts at most 512 KiB of UTF-8 JSON Lines produced by the OpenCode CLI.
Validates that rc == 0, every line is a well-formed JSON event object sharing
one canonical session id (ses_[A-Za-z0-9]{8,80}), and the event sequence is
exactly:

    step_start
    text            part.text.strip() == "DOCK_ACK"
    step_finish     part.reason == "stop"

Returns the canonical session id when everything validates, otherwise None.
Never prints; performs no IO and imports nothing but the standard library.
"""

import json
import re
from typing import Optional

_SESSION_RE = re.compile(r"ses_[A-Za-z0-9]{8,80}")
_MAX_BYTES = 512 * 1024
_SESSION_KEY = "sessionID"
_TYPE_KEY = "type"
_SEQUENCE = ("step_start", "text", "step_finish")
_ACK = "DOCK_ACK"


def validated_session(stdout: bytes, rc: int) -> Optional[str]:
    """Validate OpenCode CLI JSON-lines output and return its session id."""
    if type(rc) is not int or rc != 0:
        return None
    if not isinstance(stdout, (bytes, bytearray)):
        return None
    if len(stdout) > _MAX_BYTES:
        return None

    try:
        text = stdout.decode("utf-8")
    except UnicodeDecodeError:
        return None

    # Reject raw control characters other than line/tab whitespace.
    for ch in text:
        if ord(ch) < 0x20 and ch not in "\n\r\t":
            return None

    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()  # a single trailing newline is acceptable
    if not lines:
        return None

    events = []
    for line in lines:
        if line == "":
            return None  # blank line: bad JSON / extra event
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            return None  # bad JSON
        if not isinstance(event, dict):
            return None  # malformed field: event must be an object
        events.append(event)

    if len(events) != len(_SEQUENCE):
        return None  # extra or missing events

    session_id: Optional[str] = None
    for event, expected_type in zip(events, _SEQUENCE):
        if event.get(_TYPE_KEY) != expected_type:
            return None

        sid = event.get(_SESSION_KEY)
        if not isinstance(sid, str) or _SESSION_RE.fullmatch(sid) is None:
            return None  # unknown or malformed session
        if session_id is None:
            session_id = sid
        elif sid != session_id:
            return None

        part = event.get("part", {})
        if (not isinstance(part, dict) or part.get("sessionID", sid) != sid
                or "tool" in part or "tool" in event):
            return None
        if expected_type == "text":
            part = event.get("part")
            if not isinstance(part, dict):
                return None
            value = part.get("text")
            if not isinstance(value, str) or value.strip() != _ACK:
                return None
        elif expected_type == "step_finish":
            part = event.get("part")
            if not isinstance(part, dict):
                return None
            if part.get("reason") != "stop":
                return None

    return session_id

"""Read-only Rust DHC health probe. No bridge dispatch, credentials or UI wiring."""
import http.client
import json
import re

_MAX_BYTES = 4096
_HEALTH_FIELDS = {"status", "version", "environment", "proof", "schema_version"}


def probe(port, *, enabled=False, expected_environment="trial"):
    """Check the fixed native health route once; never retry or follow redirects.

    A matching response is HEALTH_ONLY: it is not authenticated identity,
    a bridge capability, a successful model request, or permission to dispatch.
    """
    if enabled is not True:
        return {"status": "DISABLED"}
    if (type(port) is not int or not 1024 <= port <= 65535
            or expected_environment not in ("trial", "production")):
        return {"status": "INVALID_CONFIG"}
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", "/api/v1/health", headers={"Accept": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            return {"status": "UNAVAILABLE", "reason": "HTTP", "http": response.status}
        if response.getheader("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            return {"status": "UNVERIFIED", "reason": "CONTENT_TYPE"}
        data = response.read(_MAX_BYTES + 1)
        if len(data) > _MAX_BYTES:
            return {"status": "UNVERIFIED", "reason": "SIZE"}
        body = json.loads(data)
        if (not isinstance(body, dict) or set(body) != _HEALTH_FIELDS
                or body["status"] != "ok" or body["proof"] is not None
                or not isinstance(body["version"], str)
                or not re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", body["version"])
                or type(body["schema_version"]) is not int
                or not 1 <= body["schema_version"] <= 2**31 - 1
                or body["environment"] not in ("trial", "production")):
            return {"status": "UNVERIFIED", "reason": "SHAPE"}
        if body["environment"] != expected_environment:
            return {"status": "UNVERIFIED", "reason": "ENVIRONMENT"}
        return {"status": "HEALTH_ONLY", "api": "v1", "version": body["version"],
                "environment": body["environment"], "schema_version": body["schema_version"],
                "bridge": "NOT_AVAILABLE", "authenticated": False}
    except (OSError, ValueError, RecursionError, http.client.HTTPException):
        return {"status": "UNAVAILABLE", "reason": "TRANSPORT_OR_FORMAT"}
    finally:
        conn.close()

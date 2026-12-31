"""MnemeDock → Rust DHC bridge v1 的選用客戶端（opt-in, future-only）。

契約: docs/DHC-BRIDGE-V1.json (contract "mnemedock.dhc.bridge", version 1,
deployment "future-only")。目前 DHC (Rust SHA
fed5b59e51a870418c7683f56225a46bd4d93ecd) 尚未實作
/api/v1/integrations/mnemedock/v1 處理器；此模組僅供未來整合，**不代表已
接通**，呼叫方須明確選用。

安全與行為約束（由 test_dhc_client.py 以替身伺服器驗證）：

- 僅接受數值 loopback host（127.x.x.x / ::1）；預設 127.0.0.1:7788。
- 每次呼叫都重新從 caller 提供的 DHC 資料目錄讀取 owner.token：
  須為 lstat 下非 symlink 的普通檔案、屬於目前使用者、權限 0600。
  token 值絕不緩存、不印出、不寫入日誌，也不出現在任何例外訊息中。
- 送出精確的 Host 與 Origin 頭，以及 Authorization: Bearer <owner token>。
- 逾時與回應位元都有上限；逾時／連線中斷回 UNKNOWN 並保留原
  operation_id / correlation_id，供 caller 以同 ID 查 status，
  **絕不自動重送 dispatch，也從不重試任何呼叫**。
- 409 衝突原樣保留；401/403 視為未授權。
"""

from __future__ import annotations

import json
import http.client
import os
import re
import socket
import stat
import urllib.error
import urllib.request
from pathlib import Path

CONTRACT = "mnemedock.dhc.bridge"
CONTRACT_VERSION = 1
DHC_RUST_SHA = "fed5b59e51a870418c7683f56225a46bd4d93ecd"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7788
TOKEN_NAME = "owner.token"
ROUTES = ("capabilities", "draft", "dispatch", "status", "receipt", "cancel")
STATE_VALUES = (
    "DRAFT",
    "ACCEPTED",
    "RUNNING",
    "UNKNOWN",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
)

_HEX32 = frozenset("0123456789abcdef")
_UNKNOWN = "UNKNOWN"


class DHCClientError(Exception):
    """Base error. 絕不帶 owner token 值。"""

    detail = "dhc-client-error"

    def __init__(self, detail=None, *, code=None):
        self.detail = detail or self.__class__.detail
        self.code = code or self.detail.upper().replace("-", "_")
        super().__init__(self.detail)


class DHCContractError(DHCClientError):
    detail = "dhc-contract-error"


class DHCConfigError(DHCClientError):
    detail = "dhc-config-error"


class DHCUnauthorized(DHCClientError):
    detail = "dhc-unauthorized"


class DHCConflict(DHCClientError):
    detail = "dhc-conflict"

    def __init__(self, detail=None, *, code="CONFLICT"):
        super().__init__(detail or self.__class__.detail, code=code)


class DHCUnknown(DHCClientError):
    """連線層 UNKNOWN（逾時或連線中斷）。ID 保留，caller 應查 status。"""

    detail = "dhc-unknown"

    def __init__(self, detail=None, *, method=None, operation_id=None,
                 correlation_id=None, dhc_job_id=None):
        super().__init__(detail or self.__class__.detail, code="UNKNOWN")
        self.method = method
        self.operation_id = operation_id
        self.correlation_id = correlation_id
        self.dhc_job_id = dhc_job_id


def _is_numeric_loopback(host):
    # DHC's local serve contract is fixed to this IPv4 loopback. Reject other
    # loopback aliases so a profile cannot silently retarget the bridge.
    return host == DEFAULT_HOST


def _validate_hex32(value, field):
    if (
        not isinstance(value, str)
        or len(value) != 32
        or not set(value) <= _HEX32
    ):
        raise DHCContractError(
            "%s must be a stable 32-hex identifier" % field
        )


def _require_str(value, field, max_length=256):
    if (not isinstance(value, str) or not value or len(value) > max_length
            or any(ord(ch) < 0x20 or ord(ch) == 0x7f for ch in value)):
        raise DHCContractError("%s must be a non-empty string" % field)
    return value


def _require_state(value, allowed):
    if not isinstance(value, str) or value not in allowed:
        raise DHCContractError("state %r not allowed: %s" % (value, "|".join(allowed)))
    return value


def _require_job_id(response, expected=None):
    value = _require_str(response.get("dhc_job_id"), "dhc_job_id")
    if expected is not None and value != expected:
        raise DHCContractError("dhc_job_id does not match the requested job")
    return value


def _read_owner_token(dhc_data_dir):
    """每次呼叫以 no-follow descriptor 重新讀取 DHC 擁有的 token 檔。"""
    if dhc_data_dir is None:
        raise DHCConfigError("dhc_data_dir is required (owner.token source)")
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "getuid"):
        raise DHCConfigError("secure owner.token verification is unavailable on this platform")
    path = Path(dhc_data_dir) / TOKEN_NAME
    try:
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(str(path), flags)
    except FileNotFoundError:
        raise DHCConfigError("%s is missing" % TOKEN_NAME)
    except OSError as exc:
        raise DHCConfigError("%s is unreadable (%s)" % (TOKEN_NAME, exc.strerror or "io"))
    try:
        with os.fdopen(fd, "rb", closefd=True) as handle:
            st = os.fstat(handle.fileno())
            if not stat.S_ISREG(st.st_mode):
                raise DHCConfigError("%s must be a regular file" % TOKEN_NAME)
            if not hasattr(os, "getuid") or st.st_uid != os.getuid():
                raise DHCConfigError("%s ownership cannot be verified" % TOKEN_NAME)
            if stat.S_IMODE(st.st_mode) != 0o600 or st.st_nlink != 1:
                raise DHCConfigError("%s must be a private single-link file with mode 0600" % TOKEN_NAME)
            if st.st_size < 32 or st.st_size > 512:
                raise DHCConfigError("%s has an invalid length" % TOKEN_NAME)
            raw = handle.read(513)
    except OSError as exc:
        try:
            os.close(fd)
        except OSError:
            pass
        raise DHCConfigError("%s is unreadable (%s)" % (TOKEN_NAME, exc.strerror or "io"))
    token = raw.strip()
    try:
        value = token.decode("ascii")
    except UnicodeDecodeError:
        raise DHCConfigError("%s must contain ASCII token text" % TOKEN_NAME) from None
    if not re.fullmatch(r"[A-Za-z0-9._~-]{32,512}", value):
        raise DHCConfigError("%s has an invalid token format" % TOKEN_NAME)
    return value


def _read_payload(response, max_bytes):
    length = response.headers.get("Content-Length")
    if length is not None:
        try:
            if int(length) > max_bytes:
                raise DHCContractError("response exceeds byte bound")
        except ValueError:
            raise DHCContractError("invalid response length") from None
    chunks = []
    received = 0
    while True:
        # Read one byte beyond the limit to distinguish an exact-size response
        # from an oversized one without an unbounded allocation.
        chunk = response.read(min(4096, max_bytes - received + 1))
        if not chunk:
            break
        received += len(chunk)
        if received > max_bytes:
            raise DHCContractError("response exceeds byte bound")
        chunks.append(chunk)
    return b"".join(chunks)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _is_timeout(exc):
    pending = [exc]
    seen = set()
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, (TimeoutError, socket.timeout)):
            return True
        if isinstance(current, urllib.error.URLError):
            pending.append(current.reason)
        elif isinstance(current, BaseException):
            reason = getattr(current, "reason", None)
            if reason is not None:
                pending.append(reason)
        elif isinstance(current, str) and "timed out" in current.lower():
            return True
    return False


class DHCClient:
    """Versioned JSON client for DHC route /api/v1/integrations/mnemedock/v1/{method}。

    絕不重試任何呼叫；逾時／連線中斷回 UNKNOWN（保留 ID）；409 原樣保留。
    """

    def __init__(
        self,
        host=DEFAULT_HOST,
        port=DEFAULT_PORT,
        dhc_data_dir=None,
        timeout=10.0,
        max_response_bytes=1024 * 1024,
    ):
        host = str(host).strip()
        if not _is_numeric_loopback(host):
            raise DHCConfigError(
                "DHC client restricts requests to 127.0.0.1 only"
            )
        if isinstance(port, bool):
            raise DHCConfigError("port must be an integer")
        if isinstance(port, str) and re.fullmatch(r"[0-9]{1,5}", port):
            port = int(port)
        elif type(port) is not int:
            raise DHCConfigError("port must be an integer")
        if not (1024 <= port <= 65535):
            raise DHCConfigError("port must be 1024..65535")
        if isinstance(timeout, bool):
            raise DHCConfigError("timeout must be between 0 and 60 seconds")
        try:
            timeout = float(timeout)
            max_response_bytes = int(max_response_bytes)
        except (TypeError, ValueError, OverflowError):
            raise DHCConfigError("invalid client bounds") from None
        if not (0 < timeout <= 60):
            raise DHCConfigError("timeout must be between 0 and 60 seconds")
        if not (1024 <= max_response_bytes <= 8 * 1024 * 1024):
            raise DHCConfigError("response bound must be between 1024 and 8 MiB")
        self.host = host
        self.port = port
        self.dhc_data_dir = dhc_data_dir
        self.timeout = timeout
        self.max_response_bytes = max_response_bytes
        self.base_url = "http://%s:%d" % (host, port)
        self.prefix = "/api/v1/integrations/mnemedock/v1"

    # -- 公共方法 -------------------------------------------------------------

    def health(self):
        """Read DHC's unauthenticated health endpoint without claiming Bridge support.

        Health only proves that a local HTTP service responds. It is never used
        as proof of the MnemeDock Bridge contract or to enable dispatch.
        """
        url = self.base_url + "/api/v1/health"
        request = urllib.request.Request(url, method="GET")
        request.add_header("Host", "%s:%d" % (self.host, self.port))
        request.add_header("Accept", "application/json")
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), _NoRedirect()
        )
        try:
            with opener.open(request, timeout=self.timeout) as response:
                status_code = getattr(response, "status", None) or response.getcode()
                raw = _read_payload(response, self.max_response_bytes)
        except urllib.error.HTTPError as exc:
            if exc.code in (408, 425, 429) or exc.code >= 500:
                raise self._unknown("http-%s" % exc.code, "health", {}) from None
            raise DHCContractError("health-http-status-%s" % exc.code) from None
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
            detail = "timeout" if _is_timeout(exc) else "connection-lost"
            raise self._unknown(detail, "health", {}) from None
        if status_code != 200 or not raw:
            raise DHCContractError("invalid-health-response")
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise DHCContractError("health-response-is-not-json") from None
        if not isinstance(parsed, dict) or parsed.get("status") != "ok":
            raise DHCContractError("invalid-health-response")
        version = parsed.get("version")
        if not isinstance(version, str) or len(version) > 64:
            raise DHCContractError("invalid-health-version")
        schema_version = parsed.get("schema_version")
        if type(schema_version) is not int or not 0 <= schema_version <= 2**31 - 1:
            raise DHCContractError("invalid-health-schema-version")
        return {"status": "ok", "version": version, "schema_version": schema_version}

    def capabilities(self):
        payload = {"contract": CONTRACT, "version": CONTRACT_VERSION}
        response = self._post("capabilities", payload)
        if response.get("version") != CONTRACT_VERSION:
            raise DHCContractError("capabilities response must be version 1")
        methods = response.get("methods")
        if (not isinstance(methods, list) or len(methods) > len(ROUTES)
                or any(not isinstance(name, str) for name in methods)
                or not set(ROUTES[1:]).issubset(set(methods))):
            raise DHCContractError("capabilities response must list methods")
        return response

    def draft(self, operation_id, correlation_id, goal):
        _validate_hex32(operation_id, "operation_id")
        _validate_hex32(correlation_id, "correlation_id")
        _require_str(goal, "goal", max_length=16384)
        payload = {
            "operation_id": operation_id,
            "correlation_id": correlation_id,
            "goal": goal,
        }
        response = self._post("draft", payload)
        _require_job_id(response)
        _require_state(response.get("state"), ("DRAFT",))
        return response

    def dispatch(self, operation_id, correlation_id, dhc_job_id, approval_ref):
        _validate_hex32(operation_id, "operation_id")
        _validate_hex32(correlation_id, "correlation_id")
        _require_str(dhc_job_id, "dhc_job_id")
        _require_str(approval_ref, "approval_ref", max_length=256)
        payload = {
            "operation_id": operation_id,
            "correlation_id": correlation_id,
            "dhc_job_id": dhc_job_id,
            "approval_ref": approval_ref,
        }
        response = self._post("dispatch", payload)
        _require_job_id(response, dhc_job_id)
        _require_state(response.get("state"), ("ACCEPTED",))
        return response

    def status(self, operation_id, correlation_id, dhc_job_id):
        _validate_hex32(operation_id, "operation_id")
        _validate_hex32(correlation_id, "correlation_id")
        _require_str(dhc_job_id, "dhc_job_id")
        payload = {
            "operation_id": operation_id,
            "correlation_id": correlation_id,
            "dhc_job_id": dhc_job_id,
        }
        response = self._post("status", payload)
        _require_job_id(response, dhc_job_id)
        _require_state(response.get("state"), STATE_VALUES)
        return response

    def receipt(self, operation_id, correlation_id, dhc_job_id):
        _validate_hex32(operation_id, "operation_id")
        _validate_hex32(correlation_id, "correlation_id")
        _require_str(dhc_job_id, "dhc_job_id")
        payload = {
            "operation_id": operation_id,
            "correlation_id": correlation_id,
            "dhc_job_id": dhc_job_id,
        }
        response = self._post("receipt", payload)
        _require_job_id(response, dhc_job_id)
        _require_state(response.get("state"), ("COMPLETED", "FAILED", "CANCELLED"))
        evidence = response.get("evidence")
        if (not isinstance(evidence, list) or len(evidence) > 100
                or any(not isinstance(ref, str) or len(ref) > 2048 for ref in evidence)):
            raise DHCContractError("receipt evidence must be a bounded list of references")
        if "result" not in response:
            raise DHCContractError("receipt result is required")
        try:
            encoded_result = json.dumps(
                response["result"], ensure_ascii=False, allow_nan=False
            ).encode("utf-8")
        except (TypeError, ValueError, RecursionError):
            raise DHCContractError("receipt result must be bounded JSON") from None
        if len(encoded_result) > 256 * 1024:
            raise DHCContractError("receipt result exceeds byte bound")
        return response

    def cancel(self, operation_id, correlation_id, dhc_job_id):
        _validate_hex32(operation_id, "operation_id")
        _validate_hex32(correlation_id, "correlation_id")
        _require_str(dhc_job_id, "dhc_job_id")
        payload = {
            "operation_id": operation_id,
            "correlation_id": correlation_id,
            "dhc_job_id": dhc_job_id,
        }
        response = self._post("cancel", payload)
        _require_job_id(response, dhc_job_id)
        _require_state(
            response.get("state"),
            ("CANCELLED", "RUNNING", "COMPLETED", "FAILED", "UNKNOWN"),
        )
        return response

    # -- 內部 -----------------------------------------------------------------

    def _post(self, method, payload):
        if method not in ROUTES:
            raise DHCContractError("unknown method: %s" % method)
        if self.dhc_data_dir is None:
            raise DHCConfigError("dhc_data_dir is required (owner.token source)")
        token = _read_owner_token(self.dhc_data_dir)
        url = "%s/%s/%s" % (self.base_url, self.prefix, method)
        host_header = "%s:%d" % (self.host, self.port)
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(url, data=body, method="POST")
        request.add_header("Host", host_header)
        request.add_header("Origin", self.base_url)
        request.add_header("Authorization", "Bearer " + token)
        request.add_header("Content-Type", "application/json")
        request.add_header("Accept", "application/json")
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), _NoRedirect()
        )
        try:
            with opener.open(request, timeout=self.timeout) as response:
                status_code = getattr(response, "status", None) or response.getcode()
                raw = _read_payload(response, self.max_response_bytes)
        except urllib.error.HTTPError as exc:
            self._handle_http_error(exc, method, payload)
            raise DHCContractError("unreachable HTTP handling") from None
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as exc:
            detail = "timeout" if _is_timeout(exc) else "connection-lost"
            raise self._unknown(detail, method, payload) from None
        if status_code != 200:
            raise DHCContractError("unexpected status %s" % status_code)
        if not raw:
            raise self._unknown("connection-lost", method, payload)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise DHCContractError("response is not valid JSON") from None
        if not isinstance(parsed, dict):
            raise DHCContractError("response must be a JSON object")
        return parsed

    def _unknown(self, detail, method, payload):
        return DHCUnknown(
            detail,
            method=method,
            operation_id=payload.get("operation_id"),
            correlation_id=payload.get("correlation_id"),
            dhc_job_id=payload.get("dhc_job_id"),
        )

    def _handle_http_error(self, exc, method, request_payload):
        if exc.code == 409:
            code = "CONFLICT"
            try:
                with exc as stream:
                    raw = _read_payload(stream, self.max_response_bytes)
                payload = json.loads(raw.decode("utf-8"))
                error = payload.get("error") if isinstance(payload, dict) else None
                candidate = error.get("code") if isinstance(error, dict) else None
                if isinstance(candidate, str) and re.fullmatch(r"[A-Z0-9_-]{1,80}", candidate):
                    code = candidate
            except Exception:
                pass
            raise DHCConflict("conflict on %s" % method, code=code) from None
        if exc.code in (401, 403):
            raise DHCUnauthorized("unauthorized on %s" % method) from None
        if exc.code == 404:
            raise DHCContractError(
                "route-not-found (DHC has no MnemeDock handler yet)",
                code="CONTRACT_MISMATCH",
            ) from None
        if exc.code in (408, 425, 429) or exc.code >= 500:
            raise self._unknown("http-%s" % exc.code, method, request_payload) from None
        raise DHCContractError("http-status-%s" % exc.code) from None

    def __repr__(self):
        return (
            "DHCClient(host=%r, port=%d, sha=%s, future-only)"
            % (self.host, self.port, DHC_RUST_SHA)
        )

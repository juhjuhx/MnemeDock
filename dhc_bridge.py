"""Opt-in DHC Bridge orchestration over MnemeDock's existing SQLite ledger.

This module owns no database file and starts no worker. Per-job correlation
metadata is stored in the existing plugin_config table. The Hub's jobs/gates
remain authoritative for MnemeDock identity and approval.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import time

import dispatch
from integrations.dhc.client import (
    CONTRACT_VERSION,
    DHCClient,
    DHCClientError,
    DHCConflict,
    DHCContractError,
    DHCUnknown,
    DHCUnauthorized,
    ROUTES,
)

CONFIG_KEY = "dhc-bridge:v1"
JOB_PREFIX = "dhc-job:"
_JOB_ID = re.compile(r"[0-9a-f]{64}\Z")


def _client():
    raw_port = os.getenv("DOCK_DHC_PORT", "7788")
    if not isinstance(raw_port, str) or not re.fullmatch(r"[0-9]{1,5}", raw_port):
        raise DHCContractError("invalid local DHC port", code="INVALID")
    port = int(raw_port)
    if not 1024 <= port <= 65535:
        raise DHCContractError("invalid local DHC port", code="INVALID")
    return DHCClient(port=port, dhc_data_dir=os.getenv("DOCK_DHC_DATA_DIR"))


def migrate(db):
    # This is the table already used by dock_registry for opt-in local
    # integration settings. No table or second SQLite file is introduced.
    db.execute("CREATE TABLE IF NOT EXISTS plugin_config(id TEXT PRIMARY KEY, data TEXT)")


def _read(db, key):
    row = db.execute("SELECT data FROM plugin_config WHERE id=?", (key,)).fetchone()
    if not row:
        return {}
    try:
        value = json.loads(row[0])
    except (TypeError, ValueError, RecursionError):
        return {}
    return value if isinstance(value, dict) else {}


def _write(db, key, value):
    db.execute(
        "INSERT OR REPLACE INTO plugin_config(id,data) VALUES(?,?)",
        (key, json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)),
    )


def _job_key(job_id):
    return JOB_PREFIX + job_id


def _get_job(db, job_id):
    if not isinstance(job_id, str) or not _JOB_ID.fullmatch(job_id):
        raise ValueError("invalid MnemeDock job id")
    # Read state and request generation atomically, even if a withdrawal and
    # a fresh request leave exactly the same state after a network probe.
    row = db.execute("""
        SELECT id,payload,state,receipt,
               (SELECT MAX(seq) FROM timeline WHERE job=jobs.id AND phase IN ('REQUESTED','WITHDRAWN'))
        FROM jobs WHERE id=?
    """, (job_id,)).fetchone()
    if not row or not dispatch.intact(db, job_id):
        raise ValueError("unknown or changed MnemeDock job")
    try:
        payload = json.loads(row[1])
    except (TypeError, ValueError, RecursionError):
        raise ValueError("invalid MnemeDock job payload") from None
    if not isinstance(payload, dict):
        raise ValueError("invalid MnemeDock job payload")
    return dict(id=row[0], payload=payload, state=row[2], receipt=row[3], request_seq=row[4])


def _read_job_link(db, job_id):
    value = _read(db, _job_key(job_id))
    if value.get("mneme_job_id") != job_id:
        return None
    for name in ("operation_id", "correlation_id"):
        if not isinstance(value.get(name), str) or not re.fullmatch(r"[0-9a-f]{32}", value[name]):
            return None
    if value.get("dhc_job_id") is not None and (
        not isinstance(value["dhc_job_id"], str) or not 1 <= len(value["dhc_job_id"]) <= 256
    ):
        return None
    return value


def _approval_spec(job, mapping):
    goal = job["payload"].get("goal")
    if not isinstance(goal, str):
        return None
    return {
        "adapter": "dhc",
        "executor": "dhc",
        "mneme_job_id": job["id"],
        "dhc_job_id": mapping.get("dhc_job_id"),
        "operation_id": mapping.get("operation_id"),
        "correlation_id": mapping.get("correlation_id"),
        "goal_sha256": hashlib.sha256(goal.encode("utf-8")).hexdigest(),
    }


def _public_job(db, value):
    if not value:
        return None
    try:
        job = _get_job(db, value["mneme_job_id"])
        phase = job["state"]
        approval_ready = bool(_approval_ref(db, job, value))
    except (KeyError, ValueError):
        phase = "UNKNOWN_EXTERNAL_STATE"
        approval_ready = False
    return {
        "mneme_job_id": value.get("mneme_job_id"),
        "operation_id": value.get("operation_id"),
        "correlation_id": value.get("correlation_id"),
        "dhc_job_id": value.get("dhc_job_id"),
        "state": value.get("dhc_state", value.get("phase", "UNKNOWN")),
        "mneme_state": phase,
        "receipt": value.get("receipt"),
        "approval_ready": approval_ready,
    }


def _latest_job(db):
    rows = db.execute(
        "SELECT data FROM plugin_config WHERE id LIKE ? ORDER BY rowid DESC LIMIT 50",
        (JOB_PREFIX + "%",),
    ).fetchall()
    for row in rows:
        try:
            value = json.loads(row[0])
        except (TypeError, ValueError, RecursionError):
            continue
        if isinstance(value, dict) and _read_job_link(db, value.get("mneme_job_id")):
            return value
    return None


def _error_code(exc):
    if isinstance(exc, DHCUnauthorized):
        return "AUTH_REQUIRED"
    if isinstance(exc, DHCUnknown):
        return "TIMEOUT" if exc.detail == "timeout" else "UNAVAILABLE"
    if isinstance(exc, DHCContractError):
        return "CONTRACT_MISMATCH"
    if isinstance(exc, DHCConflict):
        return exc.code if re.fullmatch(r"[A-Z0-9_-]{1,80}", exc.code or "") else "CONFLICT"
    if isinstance(exc, DHCClientError) and "owner.token" in exc.detail:
        if "missing" in exc.detail:
            return "TOKEN_NOT_FOUND"
        if "mode" in exc.detail or "private" in exc.detail:
            return "TOKEN_PERMISSION"
        return "AUTH_REQUIRED"
    return "ERROR"


def _live_capabilities(client):
    result = client.capabilities()
    methods = result.get("methods")
    required = set(ROUTES[1:])
    if result.get("version") != CONTRACT_VERSION or not isinstance(methods, list) or not required.issubset(set(methods)):
        raise DHCContractError("Bridge v1 capabilities mismatch", code="CONTRACT_MISMATCH")
    return result


def _require_same_dhc_job(mapping, response):
    if not isinstance(response, dict) or response.get("dhc_job_id") != mapping.get("dhc_job_id"):
        raise DHCContractError("DHC response job id does not match the approved job")
    return response


def _base_status(db, client, admin):
    config = _read(db, CONFIG_KEY)
    enabled = config.get("enabled") is True
    configured = bool(os.getenv("DOCK_DHC_DATA_DIR"))
    base = {
        "endpoint": "127.0.0.1:%d" % client.port,
        "enabled": enabled,
        "configured": configured,
        "admin": bool(admin),
        "version": CONTRACT_VERSION,
        "capabilities": None,
        "error_code": None,
        "job": _public_job(db, _latest_job(db)),
    }
    try:
        health = client.health()
    except DHCClientError:
        health = None
    if not enabled:
        if health:
            base["status"] = "HEALTH_ONLY"
        else:
            base["status"] = "DISABLED" if configured else "NOT_CONFIGURED"
        return base
    if not configured:
        base.update(status="NOT_CONFIGURED", error_code="TOKEN_NOT_FOUND")
        return base
    try:
        capabilities = _live_capabilities(client)
    except DHCClientError as exc:
        base["status"] = "HEALTH_ONLY" if health else "UNAVAILABLE"
        base["error_code"] = _error_code(exc)
        return base
    base.update(status="LIVE", capabilities=capabilities)
    return base


def _guard_write(admin, readonly, confirmed):
    if not admin or readonly:
        return {"status": "READ_ONLY", "error_code": "FORBIDDEN"}
    if confirmed is not True:
        return {"status": "CONFIRMATION_REQUIRED", "error_code": "CONFIRMATION_REQUIRED"}
    return None


def _ensure_enabled(db):
    return _read(db, CONFIG_KEY).get("enabled") is True


def _approval_ref(db, job, mapping):
    if job["state"] != "REQUESTED" or job["receipt"] is not None:
        return None
    row = db.execute(
        "SELECT ticket,spec,expires,phase FROM gates WHERE job=?", (job["id"],)
    ).fetchone()
    if not row or row[3] != "APPROVED" or row[2] <= time.time():
        return None
    if not isinstance(row[0], str) or not re.fullmatch(r"[0-9a-f]{32}", row[0]):
        return None
    try:
        approved_spec = json.loads(row[1])
    except (TypeError, ValueError, RecursionError):
        return None
    if approved_spec != _approval_spec(job, mapping):
        return None
    return "mnemedock:%s:%s" % (job["id"], row[0])


def _save_receipt(db, job_id, mapping, result, state):
    receipt = {
        "adapter": "dhc",
        "operation_id": mapping["operation_id"],
        "correlation_id": mapping["correlation_id"],
        "dhc_job_id": mapping.get("dhc_job_id"),
        "state": state,
        "result": result.get("result"),
        "evidence": result.get("evidence", []),
    }
    db.execute(
        "UPDATE jobs SET state=?,receipt=? WHERE id=?",
        (state, json.dumps(receipt, ensure_ascii=False, sort_keys=True, allow_nan=False), job_id),
    )
    mapping.update(dhc_state=state, receipt=receipt, phase=state)


_TERMINAL = {"COMPLETED", "FAILED", "CANCELLED"}


def _finish(db, action, snapshot, response, error=None, intent=None):
    """Apply replies only to the mapping observed before the network call."""
    job_id = snapshot["mneme_job_id"]
    with db:
        db.execute("BEGIN IMMEDIATE")
        job = _get_job(db, job_id)
        mapping = _read_job_link(db, job_id)
        if not mapping:
            return {"status": "MISSING", "error_code": "NOT_CONFIGURED"}
        current = mapping.get("dhc_state", mapping["phase"])
        if (mapping != snapshot or job["state"] in _TERMINAL
                or (current in _TERMINAL and action != "receipt")):
            return {"status": current, "job": _public_job(db, mapping), "reused": True}
        if error and action in ("status_job", "receipt"):
            return {"status": "UNKNOWN", "error_code": error, "job": _public_job(db, mapping)}
        state = "UNKNOWN" if error else response["state"]
        if action == "receipt":
            if state != current:
                return {"status": "UNKNOWN", "error_code": "CONTRACT_MISMATCH", "job": _public_job(db, mapping)}
            _save_receipt(db, job_id, mapping, response, state)
            dispatch.record(db, job_id, state)
        elif action == "draft":
            if not error:
                mapping["dhc_job_id"] = response["dhc_job_id"]
        elif action == "dispatch":
            if not error:
                db.execute(
                    "UPDATE jobs SET state='RUNNING',receipt=? WHERE id=? AND state='UNKNOWN_EXTERNAL_STATE'",
                    (json.dumps({**intent, "stage": "ACCEPTED", "state": state}, sort_keys=True), job_id),
                )
                dispatch.record(db, job_id, "RUNNING")
        elif state == "DRAFT":
            # A remote draft cannot withdraw a local request or undo an attempt.
            if mapping.get("dispatch_attempted") or mapping.get("cancel_attempted"):
                return {"status": current, "job": _public_job(db, mapping), "reused": True}
        elif state in ("ACCEPTED", "RUNNING"):
            if current == "RUNNING" and state == "ACCEPTED":
                state = current
            db.execute("UPDATE jobs SET state='RUNNING' WHERE id=? AND receipt IS NOT NULL", (job_id,))
        elif state in _TERMINAL or mapping.get("dispatch_attempted") or mapping.get("cancel_attempted"):
            # Terminal MnemeDock state requires the bounded DHC receipt.
            db.execute("UPDATE jobs SET state='UNKNOWN_EXTERNAL_STATE' WHERE id=?", (job_id,))
        mapping.update(phase=state, dhc_state=state, error_code=error)
        _write(db, _job_key(job_id), mapping)
        return {"status": state, "error_code": error, "job": _public_job(db, mapping), "reused": False}


def handle(db, obj, *, admin=False, readonly=False, client=None):
    """Handle a DHC API action. DHC methods are never retried here."""
    client = client or _client()
    action = obj.get("action", "status")

    if action == "status":
        return _base_status(db, client, admin)

    if action in ("enable", "disable"):
        blocked = _guard_write(admin, readonly, obj.get("confirmed"))
        if blocked:
            return blocked
        if action == "disable":
            config = _read(db, CONFIG_KEY)
            config["enabled"] = False
            _write(db, CONFIG_KEY, config)
            return {"status": "OK", "enabled": False}
        if not os.getenv("DOCK_DHC_DATA_DIR"):
            return {"status": "NOT_CONFIGURED", "error_code": "TOKEN_NOT_FOUND", "enabled": False}
        try:
            capabilities = _live_capabilities(client)
        except DHCClientError as exc:
            health = False
            try:
                client.health()
                health = True
            except DHCClientError:
                pass
            return {
                "status": "HEALTH_ONLY" if health else "UNAVAILABLE",
                "error_code": _error_code(exc),
                "enabled": False,
            }
        config = _read(db, CONFIG_KEY)
        config.update(enabled=True, version=CONTRACT_VERSION)
        _write(db, CONFIG_KEY, config)
        return {"status": "LIVE", "enabled": True, "capabilities": capabilities}

    read_action = action in ("status_job", "receipt")
    if not read_action:
        blocked = _guard_write(admin, readonly, obj.get("confirmed"))
        if blocked:
            return blocked
    if not _ensure_enabled(db) and not read_action:
        return {"status": "DISABLED", "error_code": "FORBIDDEN"}

    if action == "draft":
        job_id = obj.get("job_id")
        job = _get_job(db, job_id)
        existing = _read_job_link(db, job_id)
        if existing:
            return {"status": existing.get("phase", "UNKNOWN"), "job": _public_job(db, existing), "reused": True}
        if job["state"] != "DRAFT" or job["receipt"] is not None:
            return {"status": "STALE", "error_code": "CONFLICT"}
        goal = job["payload"].get("goal")
        if not isinstance(goal, str) or not 1 <= len(goal) <= 16384:
            return {"status": "INVALID", "error_code": "INVALID"}
        try:
            _live_capabilities(client)
        except DHCClientError as exc:
            health = False
            try:
                client.health()
                health = True
            except DHCClientError:
                pass
            return {"status": "HEALTH_ONLY" if health else "UNAVAILABLE", "error_code": _error_code(exc)}
        operation_id = hashlib.sha256(("mnemedock.dhc.v1:" + job_id).encode()).hexdigest()[:32]
        mapping = {
            "mneme_job_id": job_id,
            "operation_id": operation_id,
            "correlation_id": secrets.token_hex(16),
            "dhc_job_id": None,
            "phase": "DRAFTING",
            "draft_attempted": True,
            "dispatch_attempted": False,
            "cancel_attempted": False,
        }
        db.execute("BEGIN IMMEDIATE")
        if not _ensure_enabled(db):
            db.rollback()
            return {"status": "DISABLED", "error_code": "FORBIDDEN"}
        if _get_job(db, job_id) != job:
            db.rollback()
            return {"status": "STALE", "error_code": "CONFLICT"}
        race = _read_job_link(db, job_id)
        if race:
            db.rollback()
            return {"status": race.get("phase", "UNKNOWN"), "job": _public_job(db, race), "reused": True}
        _write(db, _job_key(job_id), mapping)
        db.commit()
        try:
            response = client.draft(operation_id, mapping["correlation_id"], goal)
        except DHCClientError as exc:
            return _finish(db, action, mapping, None, _error_code(exc))
        return _finish(db, action, mapping, response)

    job_id = obj.get("mneme_job_id") or obj.get("job_id")
    job = _get_job(db, job_id)
    mapping = _read_job_link(db, job_id)
    if not mapping:
        return {"status": "MISSING", "error_code": "NOT_CONFIGURED"}
    for field in ("operation_id", "correlation_id", "dhc_job_id"):
        if obj.get(field) is not None and obj.get(field) != mapping.get(field):
            return {"status": "STALE", "error_code": "CONFLICT"}

    if action == "dispatch":
        if mapping.get("dispatch_attempted"):
            return {"status": mapping.get("dhc_state", "UNKNOWN"), "job": _public_job(db, mapping), "reused": True}
        if mapping.get("phase") != "DRAFT" or not mapping.get("dhc_job_id"):
            return {"status": "STALE", "error_code": "CONFLICT", "job": _public_job(db, mapping)}
        if job["state"] != "REQUESTED" or job["receipt"] is not None:
            return {"status": "APPROVAL_REQUIRED", "error_code": "FORBIDDEN", "job": _public_job(db, mapping)}
        try:
            _live_capabilities(client)
        except DHCClientError as exc:
            health = False
            try:
                client.health()
                health = True
            except DHCClientError:
                pass
            return {"status": "HEALTH_ONLY" if health else "UNAVAILABLE", "error_code": _error_code(exc), "job": _public_job(db, mapping)}
        db.execute("BEGIN IMMEDIATE")
        if not _ensure_enabled(db):
            db.rollback()
            return {"status": "DISABLED", "error_code": "FORBIDDEN"}
        current = _get_job(db, job_id)
        current_map = _read_job_link(db, job_id)
        if current != job or current_map != mapping or current_map.get("cancel_attempted"):
            db.rollback()
            return {"status": "STALE", "error_code": "CONFLICT", "job": _public_job(db, current_map or mapping)}
        if not _approval_ref(db, current, current_map):
            spec = _approval_spec(current, current_map)
            if not spec:
                db.rollback()
                return {"status": "APPROVAL_REQUIRED", "error_code": "FORBIDDEN", "job": _public_job(db, current_map)}
            try:
                dispatch.host_approve(db, job_id, spec)
            except ValueError:
                db.rollback()
                return {"status": "APPROVAL_REQUIRED", "error_code": "FORBIDDEN", "job": _public_job(db, current_map)}
        approval_ref = _approval_ref(db, current, current_map)
        if not approval_ref:
            db.rollback()
            return {"status": "APPROVAL_REQUIRED", "error_code": "FORBIDDEN", "job": _public_job(db, current_map)}
        intent = {
            "adapter": "dhc",
            "stage": "DISPATCH_INTENT",
            "operation_id": current_map["operation_id"],
            "correlation_id": current_map["correlation_id"],
            "dhc_job_id": current_map["dhc_job_id"],
        }
        if db.execute(
            "UPDATE jobs SET state='UNKNOWN_EXTERNAL_STATE',receipt=? WHERE id=? AND state='REQUESTED' AND receipt IS NULL",
            (json.dumps(intent, sort_keys=True), job_id),
        ).rowcount != 1:
            db.rollback()
            return {"status": "STALE", "error_code": "CONFLICT", "job": _public_job(db, current_map)}
        if db.execute(
            "UPDATE gates SET phase='CONSUMED',code_hash='' WHERE job=? AND phase='APPROVED' AND expires>?",
            (job_id, time.time()),
        ).rowcount != 1:
            db.rollback()
            return {"status": "APPROVAL_REQUIRED", "error_code": "FORBIDDEN", "job": _public_job(db, current_map)}
        current_map.update(dispatch_attempted=True, phase="UNKNOWN", dhc_state="UNKNOWN")
        _write(db, _job_key(job_id), current_map)
        dispatch.record(db, job_id, "DHC_DISPATCH_INTENT")
        db.commit()
        try:
            response = client.dispatch(
                current_map["operation_id"], current_map["correlation_id"],
                current_map["dhc_job_id"], approval_ref,
            )
            _require_same_dhc_job(current_map, response)
        except DHCClientError as exc:
            return _finish(db, action, current_map, None, _error_code(exc))
        return _finish(db, action, current_map, response, intent=intent)

    if not mapping.get("dhc_job_id"):
        return {"status": "UNKNOWN", "error_code": mapping.get("error_code", "UNAVAILABLE"), "job": _public_job(db, mapping)}

    if action == "status_job":
        if not _ensure_enabled(db):
            return {"status": mapping.get("dhc_state", "UNKNOWN"), "job": _public_job(db, mapping), "cached": True}
        try:
            response = client.status(mapping["operation_id"], mapping["correlation_id"], mapping["dhc_job_id"])
            _require_same_dhc_job(mapping, response)
        except DHCClientError as exc:
            return _finish(db, action, mapping, None, _error_code(exc))
        return _finish(db, action, mapping, response)

    if action == "receipt":
        if mapping.get("receipt") is not None:
            return {"status": mapping.get("dhc_state", "UNKNOWN"), "job": _public_job(db, mapping), "reused": True}
        if not _ensure_enabled(db):
            return {"status": "DISABLED", "error_code": "FORBIDDEN", "job": _public_job(db, mapping)}
        if mapping.get("dhc_state") not in ("COMPLETED", "FAILED", "CANCELLED"):
            return {"status": "NOT_READY", "error_code": "CONFLICT", "job": _public_job(db, mapping)}
        try:
            response = client.receipt(mapping["operation_id"], mapping["correlation_id"], mapping["dhc_job_id"])
            _require_same_dhc_job(mapping, response)
        except DHCClientError as exc:
            return _finish(db, action, mapping, None, _error_code(exc))
        return _finish(db, action, mapping, response)

    if action == "cancel":
        db.execute("BEGIN IMMEDIATE")
        current_map = _read_job_link(db, job_id)
        if not current_map:
            db.rollback()
            return {"status": "MISSING", "error_code": "NOT_CONFIGURED"}
        if not _ensure_enabled(db):
            db.rollback()
            return {"status": "DISABLED", "error_code": "FORBIDDEN"}
        if current_map.get("cancel_attempted") or current_map.get("dhc_state") in _TERMINAL:
            db.rollback()
            return {"status": current_map.get("dhc_state", "UNKNOWN"), "job": _public_job(db, current_map), "reused": True}
        if current_map != mapping or _get_job(db, job_id) != job:
            db.rollback()
            return {"status": "STALE", "error_code": "CONFLICT", "job": _public_job(db, current_map)}
        mapping = current_map
        mapping["cancel_attempted"] = True
        mapping["phase"] = "UNKNOWN"
        mapping["dhc_state"] = "UNKNOWN"
        _write(db, _job_key(job_id), mapping)
        db.commit()
        try:
            response = client.cancel(mapping["operation_id"], mapping["correlation_id"], mapping["dhc_job_id"])
            _require_same_dhc_job(mapping, response)
        except DHCClientError as exc:
            return _finish(db, action, mapping, None, _error_code(exc))
        return _finish(db, action, mapping, response)

    return {"status": "INVALID", "error_code": "INVALID"}


def is_bound(db, job_id):
    return _read_job_link(db, job_id) is not None

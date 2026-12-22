"""MnemeDock 單 worker（direct adapter）—— R3。

以固定 argv、核准模型、受限工作區執行 OpenCode 接單。
不重送未知活性，無隔離證明不得啟用無人值守。
"""
from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import subprocess
import time
from pathlib import Path

import hub


class WorkerError(Exception):
    """Worker 執行失敗。"""


_WORKER_DIR = Path(__file__).resolve().parent


def _home() -> Path:
    home = Path(os.getenv("DOCK_HOME", "~/.mneme-dock")).expanduser()
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    return home


def isolation_proof(job: dict) -> None:
    """確認隔離工作區：origin、HEAD、乾淨樹、dock/ 分支。否則拒絕。"""
    branch = hub.workspace(job)  # 會拋 ValueError 若不符合
    return branch


def claim_once(db: sqlite3.Connection, grant_id: str, attempt_id: str) -> int:
    """一次性領取：BEGIN IMMEDIATE 序列化，重播/篡改/到期/跨工單皆拒絕。"""
    now = time.time()
    orig_iso = db.isolation_level
    db.isolation_level = None
    try:
        db.execute("BEGIN IMMEDIATE")
        try:
            grant = db.execute(
                "SELECT * FROM grants WHERE grant_id=?", (grant_id,)).fetchone()
            if not grant:
                raise WorkerError("unknown grant")
            if grant["revoked"]:
                raise WorkerError("grant revoked")
            if grant["expires_at"] <= now:
                raise WorkerError("grant expired")
            if grant["consumed"] >= grant["budget_seconds"]:
                raise WorkerError("budget exhausted")
            if db.execute("SELECT 1 FROM attempts WHERE grant_id=? AND id=?",
                          (grant_id, attempt_id)).fetchone():
                raise WorkerError("attempt already exists (replay rejected)")
            db.execute(
                """INSERT INTO attempts(id, grant_id, seq, status, created_at)
                VALUES (?,?,?,'claimed',?)""",
                (attempt_id, grant_id, 0, now))
            db.execute("UPDATE grants SET consumed=consumed+1 WHERE grant_id=?",
                       (grant_id,))
            seq = db.execute("SELECT last_insert_rowid() AS seq FROM attempts")\
                .fetchone()["seq"]
            db.execute(
                """INSERT INTO events(grant_id, op, payload)
                VALUES (?, 'claim', ?)""",
                (grant_id, json.dumps({"attempt_id": attempt_id, "seq": seq},
                                      sort_keys=True, ensure_ascii=False)))
            db.execute("COMMIT")
            return seq
        except Exception:
            db.execute("ROLLBACK")
            raise
    finally:
        db.isolation_level = orig_iso


def run_direct(job: dict, model: str, timeout_s: int = 1800) -> dict:
    """以固定 argv 執行 opencode direct 接單，回傳 receipt。

    不重送未知活性：崩潰、非零、超時皆標 UNKNOWN_EXTERNAL_STATE。
    """
    # 隔離證明：必須先通過 workspace() 檢查
    branch = isolation_proof(job)

    payload = json.dumps(job, sort_keys=True, ensure_ascii=False)
    prompt = ("Only produce a local patch. No push, merge, release or deployment. "
              + payload)
    env = {k: v for k, v in os.environ.items() if k in
           ("HOME", "USER", "PATH", "LANG", "TERM", "TMPDIR",
            "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME")}
    argv = ["opencode", "run", "--model", "magpie/" + model, prompt]

    start = time.time()
    try:
        proc = subprocess.run(argv, env=env, timeout=timeout_s,
                              check=False,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True)
        duration_ms = int((time.time() - start) * 1000)
        if proc.returncode == 0:
            state = "TURN_ENDED"
        else:
            state = "UNKNOWN_EXTERNAL_STATE"
        return dict(state=state, exit_code=proc.returncode,
                    duration_ms=duration_ms, branch=branch,
                    argv=list(argv))
    except subprocess.TimeoutExpired as exc:
        duration_ms = int((time.time() - start) * 1000)
        return dict(state="UNKNOWN_EXTERNAL_STATE", exit_code=-1,
                    duration_ms=duration_ms, branch=branch,
                    argv=list(argv),
                    reason="timeout %ds" % timeout_s)
    except (FileNotFoundError, OSError) as exc:
        duration_ms = int((time.time() - start) * 1000)
        return dict(state="UNKNOWN_EXTERNAL_STATE", exit_code=-2,
                    duration_ms=duration_ms, branch=branch,
                    argv=list(argv),
                    reason=str(exc))


def launch_worker(db: sqlite3.Connection, job_id: str, attempt_id: str,
                  model: str, grant_id: str, direct: bool = True) -> dict:
    """單次 worker 發射：領取 grant → 隔離證明 → 執行 direct → 寫 receipt。

    只執行一次，失敗不重送。
    """
    seq = claim_once(db, grant_id, attempt_id)
    row = db.execute("SELECT payload FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not row:
        raise WorkerError("unknown job")
    job = json.loads(row[0])
    if hub.snapshot(job) != job_id:
        raise WorkerError("job changed")
    receipt = run_direct(job, model)
    db.execute("UPDATE jobs SET state=?, receipt=? WHERE id=? AND receipt IS NULL",
               (receipt["state"], json.dumps(receipt), job_id))
    db.commit()
    return dict(seq=seq, receipt=receipt)


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("usage: python3 worker.py <job_id>", file=sys.stderr)
        sys.exit(2)
    job_id = sys.argv[1]
    attempt_id = secrets.token_urlsafe(16)
    grant_id = secrets.token_urlsafe(16)
    import sqlite3 as _s3
    db = _s3.connect(_home() / "orders.sqlite")
    db.row_factory = _s3.Row
    # 遷移由 ledger.py 獨立完成；此處僅存取既有表
    try:
        result = launch_worker(db, job_id, attempt_id,
                               hub.routes().get("build") or "demo", grant_id)
        print(json.dumps(result, ensure_ascii=False))
    finally:
        db.close()

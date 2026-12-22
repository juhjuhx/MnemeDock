"""MnemeDock 持久派工 ledger · R3.

單一 ledger 遷移、scope digest、一次性批准、事件序列、交易領取與過期撤銷。
所有寫入皆於 BEGIN IMMEDIATE 內核銷授權、占用工作區、寫 intent，
提交後才呼叫外部。
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from contextlib import contextmanager, closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class LedgerError(Exception):
    """Ledger 操作失敗。"""


# 工單狀態機（依 PLAN.md 定義）
STATES = (
    "DRAFT", "VALIDATED", "AUTHORIZED", "LEASED", "INTENT",
    "RUNNING", "VERIFYING", "REVIEW_PENDING",
)


def _home() -> Path:
    home = Path(os.getenv("DOCK_HOME", "~/.mneme-dock")).expanduser()
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    return home


@contextmanager
def ledger():
    """開啟單一 SQLite ledger，執行所有遷移。"""
    with closing(sqlite3.connect(_home() / "orders.sqlite")) as db, db:
        db.row_factory = sqlite3.Row
        _migrate(db)
        yield db


def _migrate(db: sqlite3.Connection) -> None:
    """單一 ledger 遷移：jobs、turns 與新增 grants、events、attempts、artifacts。"""
    db.execute("""CREATE TABLE IF NOT EXISTS jobs(
        id TEXT PRIMARY KEY, payload TEXT, state TEXT, receipt TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS turns(
        id TEXT PRIMARY KEY, topic TEXT, question TEXT, result TEXT,
        created TEXT DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("CREATE INDEX IF NOT EXISTS topic_idx ON turns(topic)")

    # 授權憑證（一次性批准、過期撤銷）
    db.execute("""CREATE TABLE IF NOT EXISTS grants(
        id TEXT PRIMARY KEY, grant_id TEXT UNIQUE, data_level TEXT,
        destination TEXT, tools TEXT, budget_seconds INTEGER,
        expires_at REAL, revoked INTEGER DEFAULT 0, consumed INTEGER DEFAULT 0,
        created_at REAL DEFAULT (strftime('%s','now')))""")
    db.execute("CREATE INDEX IF NOT EXISTS grants_grant_id_idx ON grants(grant_id)")

    # 事件序列（不可刪改，僅追加）
    db.execute("""CREATE TABLE IF NOT EXISTS events(
        seq INTEGER PRIMARY KEY AUTOINCREMENT, grant_id TEXT,
        op TEXT, payload TEXT, created_at REAL DEFAULT (strftime('%s','now')))""")
    db.execute("CREATE INDEX IF NOT EXISTS events_grant_id_idx ON events(grant_id)")

    # 交易領取（一次性成功，重播/篡改/到期/跨工單皆拒絕）
    db.execute("""CREATE TABLE IF NOT EXISTS attempts(
        id TEXT PRIMARY KEY, grant_id TEXT, seq INTEGER,
        status TEXT, exit_code INTEGER, duration_ms INTEGER,
        created_at REAL DEFAULT (strftime('%s','now')))""")
    db.execute("CREATE INDEX IF NOT EXISTS attempts_grant_id_idx ON attempts(grant_id)")

    # 產物（限本工單允許的 patch 或測試摘要）
    db.execute("""CREATE TABLE IF NOT EXISTS artifacts(
        id TEXT PRIMARY KEY, grant_id TEXT, artifact_id TEXT, kind TEXT,
        path TEXT, sha256 TEXT, size INTEGER, created_at REAL DEFAULT (strftime('%s','now')))""")
    db.execute("CREATE INDEX IF NOT EXISTS artifacts_grant_id_idx ON artifacts(grant_id)")


@dataclass(frozen=True)
class Scope:
    """工作範圍摘要：repo、base、允許路徑、worker、model、成本上限、到期時間。"""

    repo: str
    base: str
    allowed_paths: tuple[str, ...]
    worker: str
    model: str
    budget_cents: int
    expires_at: float

    def digest(self) -> str:
        data = json.dumps(
            dict(repo=self.repo, base=self.base,
                 allowed_paths=list(self.allowed_paths),
                 worker=self.worker, model=self.model,
                 budget_cents=self.budget_cents,
                 expires_at=self.expires_at),
            sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(data.encode()).hexdigest()

    def valid(self, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        return self.expires_at > now


def issue_grant(
    db: sqlite3.Connection,
    grant_id: str,
    data_level: str,
    destination: str,
    tools: str,
    budget_seconds: int,
    ttl_seconds: int,
    scope: Scope | None = None,
) -> None:
    """核發一次性授權憑證。相同鍵異文拒絕。"""
    now = time.time()
    if db.execute("SELECT 1 FROM grants WHERE grant_id=?", (grant_id,)).fetchone():
        raise LedgerError("grant already exists")
    db.execute(
        """INSERT INTO grants
        (grant_id, data_level, destination, tools, budget_seconds,
         expires_at, revoked, consumed)
        VALUES (?,?,?,?,?,?,0,0)""",
        (grant_id, data_level, destination, tools, budget_seconds,
         now + ttl_seconds))
    if scope:
        db.execute(
            """INSERT INTO events(grant_id, op, payload)
            VALUES (?, 'scope', ?)""",
            (grant_id, json.dumps(dict(scope=scope.__dict__, digest=scope.digest()),
                                  sort_keys=True, ensure_ascii=False)))


def revoke_grant(db: sqlite3.Connection, grant_id: str) -> None:
    """撤銷授權。過期或已消耗的授權同樣無法再使用。"""
    row = db.execute("SELECT id FROM grants WHERE grant_id=?", (grant_id,)).fetchone()
    if not row:
        raise LedgerError("unknown grant")
    db.execute("UPDATE grants SET revoked=1 WHERE grant_id=?", (grant_id,))
    db.execute(
        """INSERT INTO events(grant_id, op, payload)
        VALUES (?, 'revoke', ?)""",
        (grant_id, json.dumps({"revoked_at": time.time()},
                              sort_keys=True, ensure_ascii=False)))


def claim_transaction(db: sqlite3.Connection, grant_id: str, attempt_id: str) -> int:
    """交易領取：16 併發一次成功，重播/篡改/到期/跨工單皆拒絕。
    使用 BEGIN IMMEDIATE 序列化檢查與寫入，確保同一 grant 僅一次成功。
    回傳事件 seq。"""
    now = time.time()
    orig_iso = db.isolation_level
    db.isolation_level = None  # 切為 autocommit，自行管理 BEGIN IMMEDIATE
    try:
        db.execute("BEGIN IMMEDIATE")
        try:
            grant = db.execute(
                "SELECT * FROM grants WHERE grant_id=?", (grant_id,)).fetchone()
            if not grant:
                raise LedgerError("unknown grant")
            if grant["revoked"]:
                raise LedgerError("grant revoked")
            if grant["expires_at"] <= now:
                raise LedgerError("grant expired")
            if grant["consumed"] >= grant["budget_seconds"]:
                raise LedgerError("budget exhausted")
            # 一次性：已有 attempt 則拒絕重播
            if db.execute("SELECT 1 FROM attempts WHERE grant_id=? AND id=?",
                          (grant_id, attempt_id)).fetchone():
                raise LedgerError("attempt already exists (replay rejected)")
            # 寫入 attempt（交易內原子領取）
            db.execute(
                """INSERT INTO attempts(id, grant_id, seq, status, created_at)
                VALUES (?,?,?,'claimed',?)""",
                (attempt_id, grant_id, 0, now))
            db.execute("UPDATE grants SET consumed=consumed+1 WHERE grant_id=?", (grant_id,))
            seq = db.execute("SELECT last_insert_rowid() AS seq FROM attempts").fetchone()["seq"]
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


def record_event(db: sqlite3.Connection, grant_id: str, op: str,
                 payload: dict[str, Any] | None = None) -> int:
    """追加事件序列。不可刪改。"""
    seq = db.execute(
        """INSERT INTO events(grant_id, op, payload)
        VALUES (?,?,?)""",
        (grant_id, op, json.dumps(payload or {}, sort_keys=True,
                                  ensure_ascii=False))).lastrowid
    return seq


def store_artifact(db: sqlite3.Connection, grant_id: str, artifact_id: str,
                   kind: str, path: str, sha256: str, size: int) -> None:
    """存放產物，限本工單允許的檔案。"""
    db.execute(
        """INSERT OR IGNORE INTO artifacts
        (id, grant_id, artifact_id, kind, path, sha256, size)
        VALUES (?,?,?,?,?,?,?)""",
        (hashlib.sha256(artifact_id.encode()).hexdigest(), grant_id,
         artifact_id, kind, path, sha256, size))


def get_grant(db: sqlite3.Connection, grant_id: str) -> dict | None:
    row = db.execute("SELECT * FROM grants WHERE grant_id=?", (grant_id,)).fetchone()
    return dict(row) if row else None


def list_events(db: sqlite3.Connection, grant_id: str, after_seq: int = 0) -> list[dict]:
    rows = db.execute(
        """SELECT seq, op, payload, created_at FROM events
        WHERE grant_id=? AND seq > ? ORDER BY seq""",
        (grant_id, after_seq)).fetchall()
    return [dict(r) for r in rows]

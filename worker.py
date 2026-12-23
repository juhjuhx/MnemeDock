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
    import ledger
    try:
        return ledger.claim_transaction(db,grant_id,attempt_id)
    except ledger.LedgerError as error:
        raise WorkerError(str(error)) from error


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
    raise WorkerError("Unattended grants disabled. Use the supervised Work launcher.")


if __name__ == "__main__":
    raise SystemExit("Use python3 launch.py --work in the trusted installation.")

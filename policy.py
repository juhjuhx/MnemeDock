"""MnemeDock policy engine · R3.

逐次檢查資料等級、目的地、工具、時限、額度與撤銷。
封住舊 chat 相容入口：不接受任意 URL、不回傳金鑰、不擴權。
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any


class PolicyError(Exception):
    """政策拒絕。"""


# 資料等級
DATA_PRIVATE = "private"
DATA_PUBLIC = "public"

# 工具白名單（僅允許經審查的操作）
ALLOWED_TOOLS = frozenset({"chat", "review", "assess", "memory", "routes", "jobs"})

# 最長預算秒數（預設無限視為未授權）
MAX_BUDGET_SECONDS = 3600

# 回應中永遠不得洩漏的金鑰前綴
SECRET_PREFIXES = ("sk-", "ghp_", "github_pat", "Bearer ")

# 任何 URL 皆視為不可信，禁止傳入
URL_RE = re.compile(r"https?://", re.IGNORECASE)


@dataclass(frozen=True)
class Grant:
    """單次核發的授權憑證。不可擴權，只能縮小。"""

    grant_id: str
    data_level: str
    destination: str
    tools: frozenset
    budget_seconds: int
    expires_at: float
    revoked: bool = False

    def valid(self, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        return (
            not self.revoked
            and self.expires_at > now
            and self.budget_seconds > 0
        )

    def allows(self, tool: str, data_level: str, destination: str) -> bool:
        return (
            tool in self.tools
            and data_level in (DATA_PUBLIC, self.data_level)
            and destination == self.destination
        )


@dataclass
class Policy:
    """單一主機的策略集。沒有全域設定，不跨機器同步。"""

    grants: dict[str, Grant] = field(default_factory=dict)
    revocations: set[str] = field(default_factory=set)

    def issue(
        self,
        grant_id: str,
        data_level: str,
        destination: str,
        tools: frozenset,
        budget_seconds: int,
        ttl_seconds: int,
    ) -> Grant:
        if data_level not in (DATA_PRIVATE, DATA_PUBLIC):
            raise PolicyError("invalid data level")
        if not destination or URL_RE.search(destination):
            raise PolicyError("invalid destination: no arbitrary URL")
        if not tools or not tools <= ALLOWED_TOOLS:
            raise PolicyError("invalid tools")
        if not 0 < budget_seconds <= MAX_BUDGET_SECONDS:
            raise PolicyError("budget out of range")
        if not 0 < ttl_seconds <= MAX_BUDGET_SECONDS:
            raise PolicyError("ttl out of range")
        grant = Grant(
            grant_id=grant_id,
            data_level=data_level,
            destination=destination,
            tools=frozenset(tools),
            budget_seconds=budget_seconds,
            expires_at=time.time() + ttl_seconds,
        )
        self.grants[grant_id] = grant
        return grant

    def revoke(self, grant_id: str) -> None:
        self.revocations.add(grant_id)
        if grant_id in self.grants:
            grant = self.grants[grant_id]
            object.__setattr__(grant, "revoked", True)

    def check(
        self,
        grant_id: str,
        tool: str,
        data_level: str,
        destination: str,
        now: float | None = None,
    ) -> Grant:
        grant = self.grants.get(grant_id)
        if grant is None:
            raise PolicyError("unknown grant")
        if grant_id in self.revocations:
            raise PolicyError("grant revoked")
        if not grant.valid(now):
            raise PolicyError("grant expired or budget exhausted")
        if not grant.allows(tool, data_level, destination):
            raise PolicyError("grant does not cover tool/data/destination")
        return grant

    def redact(self, text: str) -> str:
        """從輸出中遮蔽可能的金鑰。"""
        result = text
        for prefix in SECRET_PREFIXES:
            result = result.replace(prefix, "[REDACTED]")
        if URL_RE.search(result):
            raise PolicyError("arbitrary URL detected in output")
        return result


DEFAULT_POLICY = Policy()

"""MnemeDock R3 — 獨立工具（搜尋/圖片生成，獨立開關）。

搜尋：使用本機可見資源，不觸發付費網路；無結果時回傳空。
圖片生成：未授權後端時回傳 CAPABILITY_DISABLED，不購買訂閱。
兩者為獨立開關，任一缺失不影響其他功能。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from typing import Any


class CapabilityDisabled(Exception):
    """後端未授權，功能停用。"""


_SEARCH_KEYS = ("WEB_SEARCH_ENABLED", "MNEMO_SEARCH")
_IMAGE_KEYS = ("IMAGE_GEN_ENABLED", "MNEMO_IMAGE")


@dataclass(frozen=True)
class Capability:
    name: str
    enabled: bool
    reason: str | None = None


def search_enabled() -> Capability:
    """搜尋開關：僅在環境變數明確開啟時啟用；否則回傳空結果而不報錯。"""
    for k in _SEARCH_KEYS:
        if os.getenv(k) == "1":
            return Capability("search", True)
    return Capability("search", False, "未設定 WEB_SEARCH_ENABLED=1")


def image_enabled() -> Capability:
    """圖片生成開關：僅在環境變數明確開啟且有後端時啟用；否則 CAPABILITY_DISABLED。"""
    for k in _IMAGE_KEYS:
        if os.getenv(k) == "1":
            return Capability("image", True)
    return Capability("image", False, "未設定 IMAGE_GEN_ENABLED=1；未授權圖片生成後端")


def search_once(query: str) -> dict[str, Any]:
    """單次搜尋（本機可見資源，無外部呼叫）。

    若未開啟，回傳 status=DISABLED，結果為空陣列；不擲例外。
    """
    cap = search_enabled()
    if not cap.enabled:
        return dict(status="DISABLED", query=query, results=[],
                    reason=cap.reason)
    # 本機可見資源：僅回傳查詢本身作為佔位，不擷取外部網頁
    return dict(status="OK", query=query, results=[
        dict(title="本機索引佔位", snippet=query, source="local")],
        reason="本機僅索引，無外部呼叫")


def image_generate(prompt: str) -> dict[str, Any]:
    """圖片生成（未授權後端）。

    若未開啟，回傳 status=CAPABILITY_DISABLED，不購買訂閱、不呼叫付費模型。
    """
    cap = image_enabled()
    if not cap.enabled:
        return dict(status="CAPABILITY_DISABLED", prompt=prompt,
                    reason=cap.reason)
    # 授權後才會實作；此處僅回傳佔位
    digest = hashlib.sha256(prompt.encode()).hexdigest()[:16]
    return dict(status="OK", prompt=prompt, image_id=digest,
                reason="本地預留；未接入真實圖片後端")


if __name__ == "__main__":
    print(json.dumps(dict(search=search_enabled().__dict__,
                          image=image_enabled().__dict__),
                       ensure_ascii=False))

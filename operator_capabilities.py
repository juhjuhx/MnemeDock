"""Operator capability gating.

Pure helper: describe(name, installed, version, allowed, disabled) -> dict.
No dependencies, no privileged commands, no side effects.
"""

_DRAFT_CAPABLE = ("opencode", "codex", "dsh")
_PASEO_VERSION = "0.23.0"


def _protocol(name, version):
    key = str(name).strip().lower()
    if key == "paseo":
        return "CLI 0.23"
    if key == "devin":
        return "acp"
    if key == "mira":
        return "待辨識 · openmir-io/mira Go stdio 或 runmira/mira Rust ACP"
    if key == "orca":
        return "host adapter"
    return "CLI"


def describe(name, installed, version, allowed, disabled):
    """Return capability gating verdict for an operator.

    Keys: state, protocol, capabilities, receipt.
    """
    state = "UNTESTED"
    receipt = "尚未核對版本與授權"
    if disabled:
        state, receipt = "DISABLED", "已停用，既有回執仍可讀取"
    elif not installed:
        state, receipt = "BLOCKED_NOT_INSTALLED", "找不到工具，請由主機持有人確認安裝位置"
    elif name == "mira":
        state, receipt = "SOURCE_REQUIRED", "須核對來源與實際協定，不從版本字串推測"
    elif name == "paseo" and version and version != _PASEO_VERSION:
        state, receipt = "INCOMPATIBLE", "目前橋接只核對過 0.23.0"
    elif version:
        state, receipt = "AUTH_REQUIRED", "已核對版本。執行仍需由主機驗證權限及批准"

    capabilities = ["draft"] if allowed and installed and not disabled and name in _DRAFT_CAPABLE else []

    return {
        "state": state,
        "protocol": _protocol(name, version),
        "capabilities": capabilities,
        "receipt": receipt,
    }


__all__ = ["describe"]

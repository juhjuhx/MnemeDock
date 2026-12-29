"""operator_notes: pure suggestion(question) -> None or dict(subject, value, kind).

Explicit Traditional Chinese prefixes only. Host must recheck with
personal_memory when the user explicitly confirms before persisting.
"""

_PREF_PREFIX = "請記住我的偏好："
_FACT_PREFIX = "請記住這項事實："
_MAX_LEN = 160

_BAD_WORDS = ("密碼", "金鑰", "password", "token", "bearer", "憑證", "私鑰", "api key", "sk-")
_URL_TOKENS = ("http://", "https://")
_FENCE = "```"


def suggestion(question):
    """Parse a one-line Traditional Chinese suggestion.

    Returns None or {"subject": str, "value": str, "kind": str}.
    Pure: no IO, no model, no auto write.
    """
    if not isinstance(question, str):
        return None
    if len(question) == 0 or len(question) > _MAX_LEN:
        return None
    if not question.isprintable() or _FENCE in question:
        return None
    if any(word in question.casefold() for word in _BAD_WORDS + _URL_TOKENS):
        return None
    for prefix, subject, kind in ((_PREF_PREFIX, "個人偏好", "preference"),
                                  (_FACT_PREFIX, "個人事實", "fact")):
        if question.startswith(prefix):
            value = question[len(prefix):].strip()
            if value and not value.startswith("："):
                return dict(subject=subject, value=value, kind=kind)
    return None

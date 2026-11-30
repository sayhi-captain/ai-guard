# -*- coding: utf-8 -*-
"""High-confidence secret redaction for captured user prompts."""

import re
from typing import Tuple

_PEM_KEY_RE = re.compile(
    r"-----BEGIN\s+(?:[A-Z0-9 ]+\s+)?PRIVATE KEY-----[\s\S]*?-----END\s+(?:[A-Z0-9 ]+\s+)?PRIVATE KEY-----",
    re.MULTILINE,
)

_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*\b")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")

_PROVIDER_KEY_RE = re.compile(
    r"\b(?:"
    r"sk-(?:proj-|ant-|live-|test-)?[A-Za-z0-9_-]{16,}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|LTAI[0-9A-Za-z]{12,24}"
    r"|AIza[0-9A-Za-z\-_]{28,}"
    r")\b"
)

_URI_CRED_RE = re.compile(
    r"\b([a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+):([^/\s@]{4,})@([A-Za-z0-9._-]+(?::\d+)?)"
)

_ASSIGN_SECRET_RE = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|secret[_-]?key|client[_-]?secret|password|passwd|db_pass|private[_-]?key)"
    r"(\s*[:=]\s*)"
    r"(['\"]?)([^\s'\",;]{8,})\3"
)

_CN_SECRET_RE = re.compile(
    r"(密码|登录密码|root密码|数据库密码|秘钥|密钥|私钥|令牌|访问令牌|口令)"
    r"(\s*[:：=]\s*)"
    r"(['\"]?)([^\s'\"，。,;；]{6,})\3"
)

_PLACEHOLDER_PREFIXES = (
    "<",
    "${",
    "{{",
    "your_",
    "your-",
    "example",
    "changeme",
    "redacted",
    "placeholder",
    "dummy",
    "sample",
    "test_",
)


def _is_placeholder(val: str) -> bool:
    low = val.strip().lower()
    if not low:
        return True
    if set(low) <= {"*", "x", ".", "-"}:
        return True
    return any(low.startswith(p) for p in _PLACEHOLDER_PREFIXES)


def redact_secrets(text: str) -> Tuple[str, int]:
    """Redact high-confidence credentials/tokens from user prompt text without mangling prose."""
    if not text:
        return text, 0

    count = 0

    def _sub(pattern: "re.Pattern", repl: str, src: str) -> str:
        nonlocal count
        result, n = pattern.subn(repl, src)
        count += n
        return result

    out = text
    out = _sub(_PEM_KEY_RE, "[REDACTED_PRIVATE_KEY]", out)
    out = _sub(_JWT_RE, "[REDACTED_TOKEN]", out)
    out = _sub(_BEARER_RE, "Bearer [REDACTED_TOKEN]", out)
    out = _sub(_PROVIDER_KEY_RE, "[REDACTED_API_KEY]", out)

    def _uri_repl(m: re.Match) -> str:
        nonlocal count
        pwd = m.group(2)
        if _is_placeholder(pwd):
            return m.group(0)
        count += 1
        return f"{m.group(1)}:[REDACTED_PASSWORD]@{m.group(3)}"

    out = _URI_CRED_RE.sub(_uri_repl, out)

    def _assign_repl(m: re.Match) -> str:
        nonlocal count
        val = m.group(4)
        if _is_placeholder(val):
            return m.group(0)
        count += 1
        quote = m.group(3)
        return f"{m.group(1)}{m.group(2)}{quote}[REDACTED_SECRET]{quote}"

    out = _ASSIGN_SECRET_RE.sub(_assign_repl, out)

    def _cn_assign_repl(m: re.Match) -> str:
        nonlocal count
        val = m.group(4)
        if _is_placeholder(val) or not re.search(r"[A-Za-z0-9]", val):
            return m.group(0)
        count += 1
        quote = m.group(3)
        return f"{m.group(1)}{m.group(2)}{quote}[REDACTED_SECRET]{quote}"

    out = _CN_SECRET_RE.sub(_cn_assign_repl, out)
    return out, count

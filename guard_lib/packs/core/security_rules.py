# -*- coding: utf-8 -*-
"""
Core Language-Agnostic Static Security Rules (Scope: core)
----------------------------------------------------------
Dedicated automated security review layer applicable across all languages:
- SECURITY-001-HARDCODED-SECRET : Hardcoded cloud/API tokens, private keys, or secret literals
"""

import os
import re
from typing import List, Set, Tuple

from guard_lib.core.models import compile_rules
from guard_lib.packs.core.ai_hygiene_rules import is_java_test_file

_SECRET_FILE_EXTS = [
    ".java", ".ts", ".tsx", ".js", ".py", ".go", ".rs",
    ".yml", ".yaml", ".properties", ".toml",
]

_KNOWN_TOKEN_RES: List[Tuple[re.Pattern, str]] = [
    (
        re.compile(r"-----BEGIN\s+(?:RSA\s+|EC\s+|OPENSSH\s+|DSA\s+)?PRIVATE\s+KEY-----"),
        "hardcoded private key content (PRIVATE KEY)",
    ),
    (
        re.compile(r"""(?:['"\s=:])(AKIA[0-9A-Z]{16})(?:['"\s,;]|$)"""),
        "suspected hardcoded AWS Access Key ID (AKIA...)",
    ),
    (
        re.compile(r"""(?:['"\s=:])(LTAI[A-Za-z0-9]{12,24})(?:['"\s,;]|$)"""),
        "suspected hardcoded Aliyun AccessKey ID (LTAI...)",
    ),
    (
        re.compile(r"""(?:['"\s=:])(gh[pousr]_[A-Za-z0-9]{20,})(?:['"\s,;]|$)"""),
        "suspected hardcoded GitHub Personal/App Token",
    ),
    (
        re.compile(r"""(?:['"\s=:])(sk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{20,})(?:['"\s,;]|$)"""),
        "suspected hardcoded API Secret Key (sk-...)",
    ),
]

_SECRET_ASSIGN_RE = re.compile(
    r"""(?i)\b(?:access[_-]?key[_-]?secret|secret[_-]?key|api[_-]?secret|private[_-]?key|client[_-]?secret|app[_-]?secret)\b"""
    r"""\s*[:=]\s*(['"])([^'"\n]{12,128})\1"""
)

_PLACEHOLDER_MARKERS = (
    "xxx", "your_", "your-", "placeholder", "example", "sample", "dummy",
    "mock", "fake", "test", "changeme", "replace_me", "todo", "redact",
    "***", "****", "${", "#{", "{{", "<", ">",
)


def is_non_test_security_file(file_path: str) -> bool:
    """Exclude test/fixture files from hardcoded secret scanning."""
    norm = file_path.replace("\\", "/")
    lower = norm.lower()
    base = os.path.basename(lower)
    if norm.endswith(".java") and is_java_test_file(norm):
        return False
    if any(seg in lower for seg in ("/src/test/", "/tests/", "/__tests__/", "/fixtures/")):
        return False
    if lower.startswith(("src/test/", "tests/", "__tests__/")):
        return False
    if base.startswith("test_") or ".test." in base or ".spec." in base or base.endswith("_test.go"):
        return False
    return True


def _looks_like_placeholder(value: str) -> bool:
    low = value.strip().lower()
    if not low or len(set(low)) <= 3:
        return True
    if any(marker in low for marker in _PLACEHOLDER_MARKERS):
        return True
    if re.fullmatch(r"[A-Z0-9_.-]+", value.strip()) and ("_" in value or "." in value):
        return True
    if re.fullmatch(r"[a-z0-9]+(?:\.[a-z0-9_-]+)+", low):
        return True
    return False


def _mask_snippet(raw_line: str) -> str:
    """Keep snippet readable while avoiding echoing raw secret literals verbatim."""
    trimmed = raw_line.strip()
    if len(trimmed) > 90:
        trimmed = trimmed[:87] + "..."
    return re.sub(
        r"(AKIA[0-9A-Z]{4})[0-9A-Z]{12}|(LTAI[A-Za-z0-9]{4})[A-Za-z0-9]{8,20}|(gh[pousr]_[A-Za-z0-9]{4})[A-Za-z0-9]{16,}|(sk-[A-Za-z0-9_-]{4})[A-Za-z0-9_-]{16,}",
        lambda m: next(g for g in m.groups() if g is not None) + "***",
        trimmed,
    )


def check_hardcoded_secrets(file_path: str, masked_content: str) -> List[Tuple[int, str, str]]:
    """Detect high-confidence hardcoded secrets/tokens/private keys."""
    findings: List[Tuple[int, str, str]] = []
    seen_lines: Set[int] = set()
    lines = masked_content.splitlines()

    for idx, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped:
            continue
        matched = False
        for pat, msg in _KNOWN_TOKEN_RES:
            m = pat.search(line)
            if not m:
                continue
            token_val = m.group(1) if m.lastindex else m.group(0)
            if "PRIVATE" not in token_val and _looks_like_placeholder(token_val):
                continue
            findings.append((idx, _mask_snippet(line), f"[Security Redline] Detected {msg}; never commit plaintext credentials to source control"))
            seen_lines.add(idx)
            matched = True
            break
        if matched or idx in seen_lines:
            continue
        am = _SECRET_ASSIGN_RE.search(line)
        if am:
            val = am.group(2).strip()
            if not _looks_like_placeholder(val):
                findings.append(
                    (
                        idx,
                        _mask_snippet(line),
                        "[Security Redline] Detected hardcoded secret literal in code/config; inject via config center, KMS, or environment variables",
                    )
                )
                seen_lines.add(idx)
    return findings


_RAW_CORE_SECURITY_RULES = [
    {
        "id": "SECURITY-001-HARDCODED-SECRET",
        "name": "Hardcoded cloud credentials / API keys / private keys",
        "severity": "ERROR",
        "strict_upgrade": True,
        "file_types": _SECRET_FILE_EXTS,
        "applies_to_file": is_non_test_security_file,
        "patterns": [],
        "checker": check_hardcoded_secrets,
        "fix": "Remove plaintext secrets and rotate leaked credentials immediately; inject via encrypted config center, KMS, or runtime environment variables.",
    },
]

CORE_SECURITY_RULES = compile_rules(_RAW_CORE_SECURITY_RULES, pack_name="core")
CORE_SECURITY_UNSUPPRESSIBLE_RULES: Set[str] = set()
CORE_SECURITY_FROZEN_RULES: Set[str] = set()

# -*- coding: utf-8 -*-
"""
Java-Specific Static Security Rules (Scope: language)
-----------------------------------------------------
- SECURITY-002-UNSAFE-DESERIALIZATION  : ObjectInputStream / XMLDecoder / Fastjson global autoType
- SECURITY-003-SPEL-INJECTION          : SpelExpressionParser paired with StandardEvaluationContext
"""

from typing import List, Set, Tuple

from guard_lib.core.models import compile_rules
from guard_lib.packs.core.ai_hygiene_rules import is_java_main_file


def check_spel_injection(file_path: str, masked_content: str) -> List[Tuple[int, str, str]]:
    """Detect SpelExpressionParser paired with StandardEvaluationContext in Java main code."""
    if "SpelExpressionParser" not in masked_content and "parseExpression" not in masked_content:
        return []
    if "StandardEvaluationContext" not in masked_content:
        return []

    findings: List[Tuple[int, str, str]] = []
    for idx, line in enumerate(masked_content.splitlines(), 1):
        if "StandardEvaluationContext" in line and not line.strip().startswith("import "):
            findings.append(
                (
                    idx,
                    line.strip()[:90],
                    "[Security Review] SpEL parsing with StandardEvaluationContext allows arbitrary method invocation and can lead to RCE on untrusted input",
                )
            )
    return findings


_RAW_JAVA_SECURITY_RULES = [
    {
        "id": "SECURITY-002-UNSAFE-DESERIALIZATION",
        "name": "Unsafe Java deserialization / Fastjson global autoType",
        "severity": "WARN",
        "strict_upgrade": True,
        "file_types": [".java"],
        "applies_to_file": is_java_main_file,
        "patterns": [
            (
                r"\bnew\s+ObjectInputStream\s*\(",
                "[Security Review] Native ObjectInputStream deserialization carries critical RCE risk on untrusted input",
            ),
            (
                r"\bnew\s+XMLDecoder\s*\(",
                "[Security Review] XMLDecoder deserialization carries arbitrary code execution risk",
            ),
            (
                r"\bsetAutoTypeSupport\s*\(\s*true\s*\)",
                "[Security Review] Fastjson global autoType (setAutoTypeSupport(true)) exposes known deserialization vulnerabilities",
            ),
        ],
        "fix": "Use explicitly typed JSON deserialization (Jackson/Gson) instead of native deserialization; never enable Fastjson global autoType, and restrict to a strict class allowlist if required.",
    },
    {
        "id": "SECURITY-003-SPEL-INJECTION",
        "name": "SpEL expression injection risk (StandardEvaluationContext)",
        "severity": "WARN",
        "strict_upgrade": True,
        "file_types": [".java"],
        "applies_to_file": is_java_main_file,
        "patterns": [],
        "checker": check_spel_injection,
        "fix": "Replace StandardEvaluationContext with SimpleEvaluationContext.forReadOnlyDataBinding() and never pass untrusted input into parseExpression().",
    },
]

JAVA_SECURITY_RULES = compile_rules(_RAW_JAVA_SECURITY_RULES, pack_name="java")
JAVA_SECURITY_UNSUPPRESSIBLE_RULES: Set[str] = set()
JAVA_SECURITY_FROZEN_RULES: Set[str] = set()

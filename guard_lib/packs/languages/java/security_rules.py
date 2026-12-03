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
                    "【安全审查】SpEL 解析搭配 StandardEvaluationContext 具备任意方法执行能力，若含外部输入将引发 RCE",
                )
            )
    return findings


_RAW_JAVA_SECURITY_RULES = [
    {
        "id": "SECURITY-002-UNSAFE-DESERIALIZATION",
        "name": "不安全 Java 反序列化 / Fastjson 全局 AutoType 检测",
        "severity": "WARN",
        "strict_upgrade": True,
        "file_types": [".java"],
        "applies_to_file": is_java_main_file,
        "patterns": [
            (
                r"\bnew\s+ObjectInputStream\s*\(",
                "【安全审查】检测到原生 ObjectInputStream 反序列化，对不可信输入存在高危反序列化 RCE 风险",
            ),
            (
                r"\bnew\s+XMLDecoder\s*\(",
                "【安全审查】检测到 XMLDecoder 反序列化，存在任意代码执行风险",
            ),
            (
                r"\bsetAutoTypeSupport\s*\(\s*true\s*\)",
                "【安全审查】检测到开启 Fastjson 全局 autoType 支持 (setAutoTypeSupport(true))，存在已知反序列化漏洞风险",
            ),
        ],
        "fix": "使用 Jackson/Gson 等显式类型 JSON 反序列化替代原生反序列化；严禁开启 Fastjson 全局 autoType，必要时仅使用严格类白名单。",
    },
    {
        "id": "SECURITY-003-SPEL-INJECTION",
        "name": "SpEL 表达式注入风险 (StandardEvaluationContext)",
        "severity": "WARN",
        "strict_upgrade": True,
        "file_types": [".java"],
        "applies_to_file": is_java_main_file,
        "patterns": [],
        "checker": check_spel_injection,
        "fix": "将 StandardEvaluationContext 替换为受限的 SimpleEvaluationContext.forReadOnlyDataBinding()，禁止将用户输入直接传入 parseExpression()。",
    },
]

JAVA_SECURITY_RULES = compile_rules(_RAW_JAVA_SECURITY_RULES, pack_name="java")
JAVA_SECURITY_UNSUPPRESSIBLE_RULES: Set[str] = set()
JAVA_SECURITY_FROZEN_RULES: Set[str] = set()

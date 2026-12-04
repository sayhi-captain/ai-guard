# -*- coding: utf-8 -*-
"""Core data models and ANSI constants."""

import re
from typing import Any, Callable, Dict, List, Optional, Pattern

from guard_lib.core.i18n import localize_violation_fields, t

COLOR_RED = "\033[31m"
COLOR_GREEN = "\033[32m"
COLOR_YELLOW = "\033[33m"
COLOR_BLUE = "\033[34m"
COLOR_CYAN = "\033[36m"
COLOR_BOLD = "\033[1m"
COLOR_RESET = "\033[0m"


class CompiledPattern:
    """Pre-compiled regex pattern with multiline detection and optional stack predicate."""

    def __init__(
        self,
        raw_pattern: str,
        message: str,
        applies_when: Optional[Callable[[Dict[str, Any]], bool]] = None,
    ):
        self.raw_pattern = raw_pattern
        self.message = message
        self.applies_when = applies_when
        self.is_multiline = any(
            marker in raw_pattern for marker in [r"[\s\S]", r"\n", "\n", "(?s)"]
        )
        flags = re.DOTALL if self.is_multiline else 0
        self.regex: Pattern = re.compile(raw_pattern, flags)


class Violation:
    """Represents a single rule violation found during scanning."""

    def __init__(
        self,
        rule_id: str,
        file_path: str,
        line_no: int,
        line_content: str,
        message: str,
        fix_suggestion: str,
        severity: str = "ERROR",
        pack: str = "core",
        strict_upgrade: bool = True,
    ):
        self.rule_id = rule_id
        self.file_path = file_path
        self.line_no = line_no
        self.line_content = line_content.strip()
        self.message = message
        self.fix_suggestion = fix_suggestion
        self.severity = severity
        self.pack = pack
        self.strict_upgrade = strict_upgrade

    def to_dict(self) -> Dict[str, Any]:
        """Serialize violation to a JSON-friendly dictionary."""
        return {
            "rule_id": self.rule_id,
            "pack": self.pack,
            "severity": self.severity,
            "strict_upgrade": self.strict_upgrade,
            "file_path": self.file_path,
            "line_no": self.line_no,
            "line_content": self.line_content,
            "message": self.message,
            "fix_suggestion": self.fix_suggestion,
        }

    def __str__(self) -> str:
        sev_color = COLOR_RED if self.severity == "ERROR" else COLOR_YELLOW
        reason_label = (
            t("violation.reason_error", "Block reason")
            if self.severity == "ERROR"
            else t("violation.reason_warn", "Warning reason")
        )
        code_label = t("violation.code_label", "Code")
        fix_label = t("violation.fix_label", "Fix")
        loc_msg, loc_fix = localize_violation_fields(
            self.rule_id, self.message, self.fix_suggestion
        )
        return (
            f"{sev_color}[{self.severity}] [{self.rule_id}]{COLOR_RESET} "
            f"{COLOR_BOLD}{self.file_path}:{self.line_no}{COLOR_RESET}\n"
            f"  {COLOR_CYAN}{code_label}:{COLOR_RESET} {self.line_content}\n"
            f"  {sev_color}{reason_label}:{COLOR_RESET} {loc_msg}\n"
            f"  {COLOR_GREEN}{fix_label}:{COLOR_RESET} {loc_fix}\n"
        )


def compile_rules(rules: List[Dict[str, Any]], pack_name: str) -> List[Dict[str, Any]]:
    """Attach pack metadata and pre-compile patterns for a list of rule dicts."""
    compiled = []
    for raw_rule in rules:
        rule = dict(raw_rule)
        rule["pack"] = pack_name
        rule.setdefault("strict_upgrade", True)
        rule["compiled_patterns"] = [
            CompiledPattern(p[0], p[1], p[2] if len(p) > 2 else None)
            for p in rule.get("patterns", [])
        ]
        compiled.append(rule)
    return compiled

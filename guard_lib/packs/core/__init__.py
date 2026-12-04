# -*- coding: utf-8 -*-
"""
Core Rule Pack (Scope: core)
----------------------------
Language-agnostic AI code quality, anti-slop hygiene, and universal secret security rules.
Applies to repositories in any programming language.
"""

from typing import Dict, List, Set

from guard_lib.packs.core.ai_hygiene_rules import (
    AI_HYGIENE_RULES,
    CORE_HYGIENE_FROZEN_RULES,
    CORE_HYGIENE_UNSUPPRESSIBLE_RULES,
)
from guard_lib.packs.core.security_rules import (
    CORE_SECURITY_FROZEN_RULES,
    CORE_SECURITY_RULES,
    CORE_SECURITY_UNSUPPRESSIBLE_RULES,
)

PACK_META: Dict[str, str] = {
    "name": "core",
    "scope": "core",
    "description": "All-language core rule pack (AI code quality / anti-slop / test slimming + universal static security)",
}

RULES: List[dict] = AI_HYGIENE_RULES + CORE_SECURITY_RULES
UNSUPPRESSIBLE_RULES: Set[str] = CORE_HYGIENE_UNSUPPRESSIBLE_RULES | CORE_SECURITY_UNSUPPRESSIBLE_RULES
FROZEN_RULES: Set[str] = CORE_HYGIENE_FROZEN_RULES | CORE_SECURITY_FROZEN_RULES
BRANCH_CHECKERS: List = []

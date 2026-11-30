# -*- coding: utf-8 -*-
"""
Common Rule Pack (Scope: public)
--------------------------------
Universal Java 8 legacy stack rules + AI code quality & hygiene rules.
Contains zero team-internal middleware or business incident specifics.
"""

from typing import Dict, List, Set

from guard_lib.packs.common.ai_hygiene_rules import (
    AI_HYGIENE_RULES,
    COMMON_HYGIENE_FROZEN_RULES,
    COMMON_HYGIENE_UNSUPPRESSIBLE_RULES,
)
from guard_lib.packs.common.java_legacy_rules import (
    COMMON_LEGACY_FROZEN_RULES,
    COMMON_LEGACY_UNSUPPRESSIBLE_RULES,
    JAVA_LEGACY_RULES,
)

PACK_META: Dict[str, str] = {
    "name": "common",
    "scope": "public",
    "description": "公共通用规则包 (Java 8 遗留栈兼容 + AI 代码腐化/测试瘦身/依赖协议治理)",
}

RULES: List[dict] = JAVA_LEGACY_RULES + AI_HYGIENE_RULES
UNSUPPRESSIBLE_RULES: Set[str] = COMMON_LEGACY_UNSUPPRESSIBLE_RULES | COMMON_HYGIENE_UNSUPPRESSIBLE_RULES
FROZEN_RULES: Set[str] = COMMON_LEGACY_FROZEN_RULES | COMMON_HYGIENE_FROZEN_RULES
BRANCH_CHECKERS: List = []

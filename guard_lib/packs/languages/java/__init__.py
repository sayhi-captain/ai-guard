# -*- coding: utf-8 -*-
"""
Java Language Rule Pack (Scope: language)
-----------------------------------------
Java 8 legacy stack rules (Spring Boot 2.1.x / Dubbo 2.7.3 / MyBatis-Plus / Redis / Apollo)
and Java-specific static security checks.
"""

from typing import Dict, List, Set

from guard_lib.packs.languages.java.legacy_rules import (
    JAVA_LEGACY_FROZEN_RULES,
    JAVA_LEGACY_RULES,
    JAVA_LEGACY_UNSUPPRESSIBLE_RULES,
)
from guard_lib.packs.languages.java.security_rules import (
    JAVA_SECURITY_FROZEN_RULES,
    JAVA_SECURITY_RULES,
    JAVA_SECURITY_UNSUPPRESSIBLE_RULES,
)

PACK_META: Dict[str, str] = {
    "name": "java",
    "scope": "language",
    "language": "java",
    "description": "Java language rule pack (Java 8 legacy stack / middleware compatibility + Java static security)",
}

RULES: List[dict] = JAVA_LEGACY_RULES + JAVA_SECURITY_RULES
UNSUPPRESSIBLE_RULES: Set[str] = JAVA_LEGACY_UNSUPPRESSIBLE_RULES | JAVA_SECURITY_UNSUPPRESSIBLE_RULES
FROZEN_RULES: Set[str] = JAVA_LEGACY_FROZEN_RULES | JAVA_SECURITY_FROZEN_RULES
BRANCH_CHECKERS: List = []

# -*- coding: utf-8 -*-
"""
Team Rule Pack (Scope: team)
----------------------------
Company/team-specific middleware policies (Aliyun ons-client) and LSN-001 ~ LSN-012 production incident rules.
"""

from typing import Dict, List, Set

from guard_lib.packs.team.indata_lessons import (
    TEAM_BRANCH_CHECKERS,
    TEAM_FROZEN_RULES,
    TEAM_LESSON_RULES,
    TEAM_UNSUPPRESSIBLE_RULES,
)
from guard_lib.packs.team.middleware_rules import TEAM_MIDDLEWARE_RULES

PACK_META: Dict[str, str] = {
    "name": "team",
    "scope": "team",
    "description": "团队独有规则包 (LSN-001~012 生产事故防线 + 阿里云 RocketMQ ONS 选型 + 分支规范)",
}

RULES: List[dict] = TEAM_MIDDLEWARE_RULES + TEAM_LESSON_RULES
UNSUPPRESSIBLE_RULES: Set[str] = set(TEAM_UNSUPPRESSIBLE_RULES)
FROZEN_RULES: Set[str] = set(TEAM_FROZEN_RULES)
BRANCH_CHECKERS: List = list(TEAM_BRANCH_CHECKERS)

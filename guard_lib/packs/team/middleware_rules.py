# -*- coding: utf-8 -*-
"""
Team-Specific Middleware Rules (Scope: team)
-------------------------------------------
Rules specific to internal middleware selections (e.g., Aliyun Commercial RocketMQ ons-client).
"""

from typing import Any, Dict, List

from guard_lib.core.models import compile_rules

_RAW_RULES: List[Dict[str, Any]] = [
    {
        "id": "LEGACY-013-ROCKETMQ-CLIENT-MIX",
        "name": "Mixing Aliyun ONS with open-source RocketMQ client",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (
                r"import\s+org\.apache\.rocketmq\.client\.",
                "Do not import the open-source RocketMQ client in business code; this stack uses Aliyun commercial ons-client with incompatible protocol and endpoints",
            ),
        ],
        "fix": "Use the project's MessageProducer/MessageConsumer port interfaces or com.aliyun.openservices.ons.api.*.",
    },
]

TEAM_MIDDLEWARE_RULES = compile_rules(_RAW_RULES, pack_name="team")

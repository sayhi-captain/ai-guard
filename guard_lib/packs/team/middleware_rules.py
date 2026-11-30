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
        "name": "阿里云 ONS 与开源版 RocketMQ 客户端混用",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (
                r"import\s+org\.apache\.rocketmq\.client\.",
                "禁止在业务层引入开源版 RocketMQ 客户端！当前技术栈接入的是阿里云商业版 ons-client，协议与接入点不兼容",
            ),
        ],
        "fix": "业务代码统一调用项目封装的 MessageProducer/MessageConsumer 端口接口，或使用 com.aliyun.openservices.ons.api.*。",
    },
]

TEAM_MIDDLEWARE_RULES = compile_rules(_RAW_RULES, pack_name="team")

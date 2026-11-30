# -*- coding: utf-8 -*-
"""SARIF 2.1.0 report serializer for CI/IDE code-scanning integration (E4)."""

import os
from typing import Any, Dict, List, Optional, Set

from guard_lib import VERSION
from guard_lib.core.models import Violation
from guard_lib.packs import get_rule_catalog

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
SARIF_VERSION = "2.1.0"


def _normalize_uri(file_path: str, repo_path: Optional[str] = None) -> str:
    norm = file_path.replace("\\", "/")
    if repo_path and os.path.isabs(file_path):
        try:
            rel = os.path.relpath(file_path, repo_path).replace("\\", "/")
            if not rel.startswith("../"):
                norm = rel
        except ValueError:
            pass
    return norm.lstrip("./")


def build_sarif_report(
    violations: List[Violation],
    enabled_packs: Optional[Set[str]] = None,
    repo_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Convert Violation objects into a valid SARIF 2.1.0 JSON-serializable dict."""
    catalog = get_rule_catalog(repo_path=repo_path)
    catalog_by_id = {r["id"]: r for r in catalog}

    seen_rule_ids: Set[str] = set()
    rules_payload: List[Dict[str, Any]] = []
    results_payload: List[Dict[str, Any]] = []

    for v in violations:
        rid = v.rule_id
        if rid not in seen_rule_ids:
            seen_rule_ids.add(rid)
            meta = catalog_by_id.get(rid, {})
            rules_payload.append(
                {
                    "id": rid,
                    "name": meta.get("name", rid),
                    "shortDescription": {"text": meta.get("name", rid)},
                    "fullDescription": {
                        "text": meta.get("incident_summary") or v.message
                    },
                    "help": {"text": meta.get("fix") or v.fix_suggestion},
                    "defaultConfiguration": {
                        "level": "error" if v.severity == "ERROR" else "warning"
                    },
                    "properties": {
                        "pack": v.pack,
                        "stage": meta.get("stage", "error" if v.severity == "ERROR" else "warn"),
                        "owner": meta.get("owner", v.pack),
                    },
                }
            )

        level = "error" if v.severity == "ERROR" else "warning"
        uri = _normalize_uri(v.file_path, repo_path=repo_path)
        start_line = max(1, int(v.line_no or 1))
        results_payload.append(
            {
                "ruleId": rid,
                "level": level,
                "message": {
                    "text": f"{v.message} | 修复建议: {v.fix_suggestion}"
                },
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": uri},
                            "region": {
                                "startLine": start_line,
                                "snippet": {"text": v.line_content},
                            },
                        }
                    }
                ],
                "properties": {
                    "pack": v.pack,
                    "strict_upgrade": v.strict_upgrade,
                },
            }
        )

    return {
        "$schema": SARIF_SCHEMA,
        "version": SARIF_VERSION,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "java-ai-guard",
                        "version": VERSION,
                        "informationUri": "https://github.com/local/java-ai-guard",
                        "rules": rules_payload,
                        "properties": {
                            "enabledPacks": sorted(enabled_packs) if enabled_packs else ["common", "team"],
                        },
                    }
                },
                "results": results_payload,
            }
        ],
    }

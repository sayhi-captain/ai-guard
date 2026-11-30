# -*- coding: utf-8 -*-
"""
Unified Repository Configuration (<repo>/.java-guard/config.json)
-----------------------------------------------------------------
Consolidates packs, hygiene thresholds, critical paths, release gate config,
and local pack directories while keeping full backward compatibility with
`.java-guard-release.json`, git config, and environment variables.
"""

import json
import os
from typing import Any, Dict, Optional

from guard_lib.core.safe_mode import fail_open

GUARD_DIR_NAME = ".java-guard"
UNIFIED_CONFIG_REL = os.path.join(GUARD_DIR_NAME, "config.json")
CRITICAL_PATHS_REL = os.path.join(GUARD_DIR_NAME, "critical-paths.json")
LOCAL_PACKS_REL = os.path.join(GUARD_DIR_NAME, "packs")
LEGACY_RELEASE_CONFIG = ".java-guard-release.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "packs": ["common", "team"],
    "thresholds": {
        "doc_map_max_lines": 120,
        "doc_stale_days": 90,
        "doc_bloat_lines": 300,
        "plan_active_stale_days": 30,
        "test_max_lines": 500,
        "test_max_methods": 30,
        "churn_days": 30,
        "churn_min_commits": 3,
        "hook_p95_budget_ms": 1000,
    },
    "layers": {},
    "release": {},
    "critical_paths": [],
}


def _read_json_file(path: str, context: str) -> Optional[Any]:
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fp:
            return json.load(fp)
    except (OSError, ValueError) as exc:
        return fail_open(context, exc, default=None)


def load_repo_config(repo_path: Optional[str] = None) -> Dict[str, Any]:
    """Load merged effective repository configuration with source provenance."""
    abs_repo = os.path.abspath(repo_path or os.getcwd())
    cfg: Dict[str, Any] = {
        "repo_path": abs_repo,
        "packs": list(DEFAULT_CONFIG["packs"]),
        "thresholds": dict(DEFAULT_CONFIG["thresholds"]),
        "layers": {},
        "release": {},
        "critical_paths": [],
        "local_packs_dir": os.path.join(abs_repo, LOCAL_PACKS_REL),
        "sources": [],
    }

    # 1. Unified .java-guard/config.json
    unified_path = os.path.join(abs_repo, UNIFIED_CONFIG_REL)
    unified_raw = _read_json_file(unified_path, "config.load_unified")
    if isinstance(unified_raw, dict):
        cfg["sources"].append(UNIFIED_CONFIG_REL)
        if isinstance(unified_raw.get("packs"), list):
            cfg["packs"] = [str(p).strip().lower() for p in unified_raw["packs"] if str(p).strip()]
        if isinstance(unified_raw.get("thresholds"), dict):
            for k, v in unified_raw["thresholds"].items():
                if isinstance(v, (int, float)):
                    cfg["thresholds"][k] = v
        if isinstance(unified_raw.get("layers"), dict):
            cfg["layers"] = dict(unified_raw["layers"])
        if isinstance(unified_raw.get("release"), dict):
            cfg["release"].update(unified_raw["release"])
        if isinstance(unified_raw.get("critical_paths"), list):
            cfg["critical_paths"].extend(
                [item for item in unified_raw["critical_paths"] if isinstance(item, dict)]
            )

    # 2. Dedicated .java-guard/critical-paths.json (takes precedence/appends)
    cp_path = os.path.join(abs_repo, CRITICAL_PATHS_REL)
    cp_raw = _read_json_file(cp_path, "config.load_critical_paths")
    if isinstance(cp_raw, list):
        cfg["sources"].append(CRITICAL_PATHS_REL)
        existing_ids = {item.get("id") for item in cfg["critical_paths"] if item.get("id")}
        for item in cp_raw:
            if isinstance(item, dict):
                if item.get("id") and item.get("id") in existing_ids:
                    continue
                cfg["critical_paths"].append(item)

    # 3. Legacy .java-guard-release.json (merged if present)
    legacy_rel_path = os.path.join(abs_repo, LEGACY_RELEASE_CONFIG)
    legacy_rel = _read_json_file(legacy_rel_path, "config.load_legacy_release")
    if isinstance(legacy_rel, dict):
        cfg["sources"].append(LEGACY_RELEASE_CONFIG)
        merged_release = dict(legacy_rel)
        merged_release.update(cfg["release"])
        cfg["release"] = merged_release

    # 4. Environment override for packs
    env_packs = os.environ.get("JAVA_GUARD_PACKS", "").strip()
    if env_packs:
        cfg["sources"].append("env:JAVA_GUARD_PACKS")
        if env_packs.lower() == "all":
            cfg["packs"] = ["common", "team"]
        else:
            cfg["packs"] = [p.strip().lower() for p in env_packs.split(",") if p.strip()]

    # 5. Check local packs directory
    if os.path.isdir(cfg["local_packs_dir"]):
        pack_files = [
            fn for fn in sorted(os.listdir(cfg["local_packs_dir"]))
            if fn.endswith(".json") and not fn.startswith(".")
        ]
        if pack_files:
            cfg["sources"].append(f"{LOCAL_PACKS_REL} ({len(pack_files)} files)")

    return cfg

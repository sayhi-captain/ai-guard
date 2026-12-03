# -*- coding: utf-8 -*-
"""
Unified Repository Configuration (<repo>/.ai-guard/config.json)
-----------------------------------------------------------------
Consolidates packs, hygiene thresholds, critical paths, release gate config,
and local pack directories while keeping full backward compatibility with
`.ai-guard-release.json`, git config, and environment variables.
"""

import json
import os
from typing import Any, Dict, Optional

from guard_lib.core.safe_mode import fail_open

GUARD_DIR_NAME = ".ai-guard"
UNIFIED_CONFIG_REL = os.path.join(GUARD_DIR_NAME, "config.json")
CRITICAL_PATHS_REL = os.path.join(GUARD_DIR_NAME, "critical-paths.json")
FROZEN_PATHS_REL = os.path.join(GUARD_DIR_NAME, "frozen.json")
LOCAL_PACKS_REL = os.path.join(GUARD_DIR_NAME, "packs")
LEGACY_RELEASE_CONFIG = ".ai-guard-release.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "packs": ["core", "java", "team"],
    "toolchain": {},
    "verify": {},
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
        "breaker_max_fails": 2,
        "review_max_rounds": 3,
    },
    "layers": {},
    "release": {},
    "critical_paths": [],
    "frozen_paths": [],
    "branch_ledger": {"enforce": "warn"},
}


def _read_json_file(path: str, context: str) -> Optional[Any]:
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fp:
            return json.load(fp)
    except (OSError, ValueError) as exc:
        return fail_open(context, exc, default=None)


def _normalize_toolchain(raw: Any) -> Dict[str, Dict[str, Any]]:
    """Normalize optional `toolchain` section from .ai-guard/config.json."""
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    for lang, val in raw.items():
        lang_key = str(lang).strip().lower()
        if not lang_key:
            continue
        if isinstance(val, dict):
            out[lang_key] = dict(val)
        elif isinstance(val, (str, int, float)):
            # Shorthand: {"java": "17"} -> {"java": {"version": "17"}}
            out[lang_key] = {"version": str(val).strip()}
    return out


def _normalize_verify(raw: Any) -> Dict[str, Any]:
    """Normalize optional `verify` section from .ai-guard/config.json."""
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, Any] = {}
    for k, v in raw.items():
        key = str(k).strip().lower().replace("-", "_")
        if not key:
            continue
        if isinstance(v, str) and v.strip():
            out[key] = v.strip()
        elif isinstance(v, (bool, int, float, dict, list)):
            out[key] = v
    return out


def load_repo_config(repo_path: Optional[str] = None) -> Dict[str, Any]:
    """Load merged effective repository configuration with source provenance."""
    abs_repo = os.path.abspath(repo_path or os.getcwd())
    cfg: Dict[str, Any] = {
        "repo_path": abs_repo,
        "packs": list(DEFAULT_CONFIG["packs"]),
        "packs_configured": False,
        "toolchain": {},
        "verify": {},
        "thresholds": dict(DEFAULT_CONFIG["thresholds"]),
        "layers": {},
        "release": {},
        "critical_paths": [],
        "frozen_paths": [],
        "branch_ledger": dict(DEFAULT_CONFIG["branch_ledger"]),
        "local_packs_dir": os.path.join(abs_repo, LOCAL_PACKS_REL),
        "sources": [],
    }

    # 1. Unified .ai-guard/config.json
    unified_path = os.path.join(abs_repo, UNIFIED_CONFIG_REL)
    unified_raw = _read_json_file(unified_path, "config.load_unified")
    if isinstance(unified_raw, dict):
        cfg["sources"].append(UNIFIED_CONFIG_REL)
        raw_packs = unified_raw.get("packs")
        if isinstance(raw_packs, str) and raw_packs.strip():
            cfg["packs"] = [p.strip().lower() for p in raw_packs.split(",") if p.strip()]
            cfg["packs_configured"] = True
        elif isinstance(raw_packs, list):
            cfg["packs"] = [str(p).strip().lower() for p in raw_packs if str(p).strip()]
            cfg["packs_configured"] = True
        if "toolchain" in unified_raw:
            cfg["toolchain"] = _normalize_toolchain(unified_raw.get("toolchain"))
        if "verify" in unified_raw:
            cfg["verify"] = _normalize_verify(unified_raw.get("verify"))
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

        if isinstance(unified_raw.get("frozen_paths"), list):
            cfg["frozen_paths"].extend(
                [item for item in unified_raw["frozen_paths"] if isinstance(item, dict)]
            )
        if unified_raw.get("disable_default_frozen") is True:
            cfg["disable_default_frozen"] = True
        if isinstance(unified_raw.get("branch_ledger"), dict):
            cfg["branch_ledger"].update(unified_raw["branch_ledger"])

    # 1b. Dynamic .ai-guard/frozen.json (managed by `guard-ledger freeze`)
    frozen_raw = _read_json_file(os.path.join(abs_repo, FROZEN_PATHS_REL), "config.load_frozen_paths")
    if isinstance(frozen_raw, list):
        cfg["sources"].append(FROZEN_PATHS_REL)
        cfg["frozen_paths"].extend([item for item in frozen_raw if isinstance(item, dict)])

    # 2. Dedicated .ai-guard/critical-paths.json (takes precedence/appends)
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

    # 3. Legacy .ai-guard-release.json (merged if present)
    legacy_rel_path = os.path.join(abs_repo, LEGACY_RELEASE_CONFIG)
    legacy_rel = _read_json_file(legacy_rel_path, "config.load_legacy_release")
    if isinstance(legacy_rel, dict):
        cfg["sources"].append(LEGACY_RELEASE_CONFIG)
        merged_release = dict(legacy_rel)
        merged_release.update(cfg["release"])
        cfg["release"] = merged_release

    # 4. Environment override for packs
    env_packs = os.environ.get("AI_GUARD_PACKS", "").strip()
    if env_packs:
        cfg["sources"].append("env:AI_GUARD_PACKS")
        if env_packs.lower() == "all":
            cfg["packs"] = ["core", "java", "team"]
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

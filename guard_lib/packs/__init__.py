# -*- coding: utf-8 -*-
"""
Rule Pack Registry
------------------
Three-tier layered isolation:
- `core`     (scope: core)     : Language-agnostic AI code quality & universal security rules
- `java`     (scope: language) : Java 8 legacy stack & Java static security rules (under languages/java/)
- `team`     (scope: team)     : Company/team-specific production incident & middleware rules
- `local`    (scope: local)    : Repository-local declarative packs (`<repo>/.ai-guard/packs/*.json`)

Composite alias:
- `common` -> (`core`, `java`) for convenient public/non-team selection.
"""

import os
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from guard_lib.packs import core as core_pack
from guard_lib.packs import team as team_pack
from guard_lib.packs.languages import java as java_pack
from guard_lib.packs.local_loader import load_repo_local_rules
from guard_lib.packs.metadata import RULE_METADATA, resolve_rule_stage

PACKS: Dict[str, Any] = {
    "core": core_pack,
    "java": java_pack,
    "team": team_pack,
}

DEFAULT_PACK_ORDER: List[str] = ["core", "java", "team"]

PACK_ALIASES: Dict[str, Tuple[str, ...]] = {
    "common": ("core", "java"),
}


def normalize_enabled_packs(enabled_packs: Optional[Iterable[str]]) -> Optional[Set[str]]:
    """Expand pack aliases (such as 'common' -> {'core', 'java'}) into concrete pack names."""
    if enabled_packs is None:
        return None
    resolved: Set[str] = set()
    for raw_name in enabled_packs:
        name = str(raw_name).strip().lower()
        if not name:
            continue
        if name == "all":
            resolved.update(DEFAULT_PACK_ORDER)
        elif name in PACK_ALIASES:
            resolved.update(PACK_ALIASES[name])
        elif name in PACKS:
            resolved.add(name)
    return resolved


def _resolve_auto_packs(repo_path: Optional[str]) -> Set[str]:
    """Resolve 'auto' pack selection to 'core' plus detected built-in language packs."""
    resolved: Set[str] = {"core"}
    if not repo_path:
        return resolved
    from guard_lib.core.stack_detector import detect_repo_stack

    stack = detect_repo_stack(repo_path)
    for lang in stack.get("languages") or []:
        if lang in PACKS:
            resolved.add(lang)
    return resolved


def parse_pack_selection(
    packs_arg: Optional[str] = None,
    repo_path: Optional[str] = None,
) -> Set[str]:
    """
    Parse --packs CLI option, AI_GUARD_PACKS env var, or repo `.ai-guard/config.json`.
    Supports concrete packs (core, java, team), alias (common -> core,java), 'auto', and 'all'.
    Raises ValueError on unknown pack names.
    """
    raw = packs_arg if packs_arg is not None else os.environ.get("AI_GUARD_PACKS", "")
    items: List[str] = []
    if raw and raw.strip():
        items = [p.strip().lower() for p in raw.split(",") if p.strip()]
    elif repo_path:
        from guard_lib.core.config import load_repo_config

        repo_cfg = load_repo_config(repo_path)
        if repo_cfg.get("packs_configured"):
            items = [str(p).strip().lower() for p in repo_cfg.get("packs", []) if str(p).strip()]

    if not items:
        return set(DEFAULT_PACK_ORDER)

    selected: Set[str] = set()
    for name in items:
        if name == "all":
            selected.update(DEFAULT_PACK_ORDER)
            continue
        if name == "auto":
            selected.update(_resolve_auto_packs(repo_path))
            continue
        if name in PACK_ALIASES:
            selected.update(PACK_ALIASES[name])
            continue
        if name not in PACKS:
            valid = ", ".join(DEFAULT_PACK_ORDER + list(PACK_ALIASES.keys()) + ["auto", "all"])
            raise ValueError(f"Unknown rule pack '{name}'. Available packs: {valid}")
        selected.add(name)

    return selected or set(DEFAULT_PACK_ORDER)


def _iter_selected_packs(enabled_packs: Optional[Iterable[str]] = None) -> List[Any]:
    if enabled_packs is None:
        names = DEFAULT_PACK_ORDER
    else:
        normalized = normalize_enabled_packs(enabled_packs) or set()
        names = [p for p in DEFAULT_PACK_ORDER if p in normalized]
    return [PACKS[name] for name in names]


def list_packs(repo_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return metadata and rule lists for all registered packs (plus optional local packs)."""
    info = []
    for name in DEFAULT_PACK_ORDER:
        mod = PACKS[name]
        meta = dict(mod.PACK_META)
        meta["rule_ids"] = [r["id"] for r in mod.RULES]
        meta["branch_rules"] = ["LESSON-008-BRANCH-GUARD"] if mod.BRANCH_CHECKERS else []
        meta["rule_count"] = len(mod.RULES) + len(meta["branch_rules"])
        info.append(meta)

    if repo_path:
        local_rules = load_repo_local_rules(repo_path)
        if local_rules:
            info.append(
                {
                    "name": "local",
                    "scope": "local",
                    "description": "仓库本地声明式规则包 (.ai-guard/packs/*.json)",
                    "rule_ids": [r["id"] for r in local_rules],
                    "branch_rules": [],
                    "rule_count": len(local_rules),
                }
            )
    return info


def get_active_rules(
    enabled_packs: Optional[Set[str]] = None,
    repo_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Return compiled rules for the selected built-in packs plus any repo-local declarative rules."""
    rules: List[Dict[str, Any]] = []
    for mod in _iter_selected_packs(enabled_packs):
        rules.extend(mod.RULES)
    if repo_path:
        rules.extend(load_repo_local_rules(repo_path))
    return rules


def get_active_branch_checkers(enabled_packs: Optional[Set[str]] = None) -> List[Callable]:
    """Return branch-level checker callables for the selected packs."""
    checkers: List[Callable] = []
    for mod in _iter_selected_packs(enabled_packs):
        checkers.extend(mod.BRANCH_CHECKERS)
    return checkers


def get_unsuppressible_rules(enabled_packs: Optional[Set[str]] = None) -> Set[str]:
    """Return unsuppressible redline rule IDs across selected packs."""
    res: Set[str] = set()
    for mod in _iter_selected_packs(enabled_packs):
        res.update(mod.UNSUPPRESSIBLE_RULES)
    return res


def get_frozen_rules(enabled_packs: Optional[Set[str]] = None) -> Set[str]:
    """Return frozen rule IDs (never auto-relaxed) across selected packs."""
    res: Set[str] = set()
    for mod in _iter_selected_packs(enabled_packs):
        res.update(mod.FROZEN_RULES)
    return res


def get_rule_pack_map() -> Dict[str, str]:
    """Map every rule_id to its pack name ('core', 'java', or 'team')."""
    mapping: Dict[str, str] = {}
    for name in DEFAULT_PACK_ORDER:
        mod = PACKS[name]
        for r in mod.RULES:
            mapping[r["id"]] = name
        if mod.BRANCH_CHECKERS:
            mapping["LESSON-008-BRANCH-GUARD"] = name
    return mapping


def _resolve_rule_category(rule_id: str, pack_name: str) -> str:
    if pack_name.startswith("local"):
        return "仓库本地规则"
    if pack_name == "core":
        if rule_id.startswith("SECURITY-"):
            return "通用静态安全"
        return "AI 代码质量"
    if pack_name == "java":
        if rule_id.startswith("SECURITY-"):
            return "Java 静态安全"
        return "Java 8 遗留栈"
    if rule_id.startswith("LESSON-"):
        return "团队生产事故防线"
    return "团队中间件"


def get_rule_catalog(repo_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return JSON-safe enriched metadata for every registered rule across all packs."""
    catalog: List[Dict[str, Any]] = []

    for pack_name in DEFAULT_PACK_ORDER:
        mod = PACKS[pack_name]
        scope = mod.PACK_META.get("scope", pack_name)
        unsup = mod.UNSUPPRESSIBLE_RULES
        frozen = mod.FROZEN_RULES

        for r in mod.RULES:
            rid = r["id"]
            meta = RULE_METADATA.get(rid, {})
            detection_kind = "checker" if callable(r.get("checker")) else "regex"
            severity = r.get("severity", "ERROR")
            is_frozen = rid in frozen
            catalog.append(
                {
                    "id": rid,
                    "name": r.get("name", rid),
                    "pack": pack_name,
                    "scope": scope,
                    "category": _resolve_rule_category(rid, pack_name),
                    "severity": severity,
                    "stage": resolve_rule_stage(rid, severity, is_frozen, str(r.get("stage", ""))),
                    "owner": str(r.get("owner") or meta.get("owner") or pack_name),
                    "created_at": str(r.get("created_at") or meta.get("created_at") or ""),
                    "strict_upgrade": bool(r.get("strict_upgrade", True)),
                    "file_types": list(r.get("file_types", [])),
                    "fix": r.get("fix", ""),
                    "is_unsuppressible": rid in unsup,
                    "is_frozen": is_frozen,
                    "detection_kind": detection_kind,
                    "incident_code": str(r.get("incident_code") or meta.get("incident_code") or ""),
                    "incident_summary": str(r.get("incident_summary") or meta.get("summary") or ""),
                }
            )

        if mod.BRANCH_CHECKERS:
            rid = "LESSON-008-BRANCH-GUARD"
            meta = RULE_METADATA.get(rid, {})
            is_frozen = rid in frozen
            catalog.append(
                {
                    "id": rid,
                    "name": "临时旁路分支提交防漏发检查 (LSN-008)",
                    "pack": pack_name,
                    "scope": scope,
                    "category": _resolve_rule_category(rid, pack_name),
                    "severity": "WARN",
                    "stage": resolve_rule_stage(rid, "WARN", is_frozen),
                    "owner": meta.get("owner", "team-core"),
                    "created_at": meta.get("created_at", "2025-10-01"),
                    "strict_upgrade": True,
                    "file_types": ["git branch"],
                    "fix": "核对“修复 → 原需求分支 → 最终 release SHA → 制品 digest”，确保改动收敛到正确的业务需求分支。",
                    "is_unsuppressible": rid in unsup,
                    "is_frozen": is_frozen,
                    "detection_kind": "branch",
                    "incident_code": meta.get("incident_code", "LSN-008"),
                    "incident_summary": meta.get(
                        "summary",
                        "旁路分支修复未收敛回原需求分支导致发版漏发",
                    ),
                }
            )

    if repo_path:
        for r in load_repo_local_rules(repo_path):
            rid = r["id"]
            severity = r.get("severity", "WARN")
            catalog.append(
                {
                    "id": rid,
                    "name": r.get("name", rid),
                    "pack": r.get("pack", "local"),
                    "scope": "local",
                    "category": _resolve_rule_category(rid, "local"),
                    "severity": severity,
                    "stage": r.get("stage", "experimental"),
                    "owner": r.get("owner", "repo-local"),
                    "created_at": r.get("created_at", ""),
                    "strict_upgrade": bool(r.get("strict_upgrade", False)),
                    "file_types": list(r.get("file_types", [])),
                    "fix": r.get("fix", ""),
                    "is_unsuppressible": False,
                    "is_frozen": False,
                    "detection_kind": "regex",
                    "incident_code": r.get("incident_code", ""),
                    "incident_summary": r.get("incident_summary", ""),
                }
            )

    return catalog

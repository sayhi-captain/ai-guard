# -*- coding: utf-8 -*-
"""
Repository-Local Declarative Rule Pack Loader (E2)
--------------------------------------------------
Loads declarative JSON rule packs from `<repo>/.ai-guard/packs/*.json`
so each business repository can codify private lessons without editing
`ai-guard` core code.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from guard_lib.core.config import LOCAL_PACKS_REL
from guard_lib.core.models import compile_rules
from guard_lib.core.safe_mode import fail_open

_LOCAL_PACK_CACHE: Dict[str, Tuple[Tuple[Tuple[str, float], ...], List[Dict[str, Any]]]] = {}


def _dir_fingerprint(packs_dir: str) -> Tuple[Tuple[str, float], ...]:
    entries: List[Tuple[str, float]] = []
    try:
        for fn in sorted(os.listdir(packs_dir)):
            if not fn.endswith(".json") or fn.startswith("."):
                continue
            full = os.path.join(packs_dir, fn)
            if os.path.isfile(full):
                entries.append((fn, os.path.getmtime(full)))
    except OSError as exc:
        fail_open(f"local_packs.fingerprint:{packs_dir}", exc)
    return tuple(entries)


def validate_local_rule(raw: Dict[str, Any]) -> Optional[str]:
    """Validate a single declarative rule entry; return error string or None if valid."""
    if not isinstance(raw, dict):
        return "rule entry must be a JSON object"
    rid = raw.get("id")
    if not isinstance(rid, str) or not re.match(r"^[A-Z0-9][A-Z0-9_-]{2,60}$", rid):
        return f"invalid rule id '{rid}'"
    file_types = raw.get("file_types")
    if not isinstance(file_types, list) or not file_types:
        return f"rule '{rid}' requires non-empty file_types list"
    patterns = raw.get("patterns")
    if not isinstance(patterns, list) or not patterns:
        return f"rule '{rid}' requires non-empty patterns list"
    for idx, pat in enumerate(patterns):
        if not isinstance(pat, (list, tuple)) or len(pat) < 2:
            return f"rule '{rid}' pattern[{idx}] must be [regex, message]"
        try:
            re.compile(str(pat[0]))
        except re.error as exc:
            return f"rule '{rid}' pattern[{idx}] invalid regex: {exc}"
    return None


def load_repo_local_rules(repo_path: Optional[str]) -> List[Dict[str, Any]]:
    """Load and compile declarative rules from `<repo>/.ai-guard/packs/*.json`."""
    if not repo_path:
        return []
    abs_repo = os.path.abspath(repo_path)
    packs_dir = os.path.join(abs_repo, LOCAL_PACKS_REL)
    if not os.path.isdir(packs_dir):
        return []

    fp = _dir_fingerprint(packs_dir)
    cached = _LOCAL_PACK_CACHE.get(packs_dir)
    if cached is not None and cached[0] == fp:
        return list(cached[1])

    compiled_all: List[Dict[str, Any]] = []
    for fn, _mtime in fp:
        full = os.path.join(packs_dir, fn)
        try:
            with open(full, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as exc:
            fail_open(f"local_packs.load:{fn}", exc)
            continue

        if isinstance(data, dict):
            pack_name = str(data.get("name") or os.path.splitext(fn)[0]).strip() or "local"
            raw_rules = data.get("rules") or []
        elif isinstance(data, list):
            pack_name = os.path.splitext(fn)[0]
            raw_rules = data
        else:
            continue

        valid_rules: List[Dict[str, Any]] = []
        for rr in raw_rules:
            err = validate_local_rule(rr)
            if err:
                fail_open(f"local_packs.validate:{fn}", ValueError(err))
                continue
            normalized = {
                "id": rr["id"],
                "name": rr.get("name") or rr["id"],
                "severity": str(rr.get("severity", "WARN")).upper(),
                "strict_upgrade": bool(rr.get("strict_upgrade", False)),
                "file_types": [str(ft) for ft in rr["file_types"]],
                "exclude_files": [str(ef) for ef in rr.get("exclude_files", [])],
                "patterns": [(str(p[0]), str(p[1])) for p in rr["patterns"]],
                "fix": str(rr.get("fix", "Fix according to repository-local rules.")),
                "owner": str(rr.get("owner", "repo-local")),
                "stage": str(rr.get("stage", "experimental")),
                "created_at": str(rr.get("created_at", "")),
                "incident_code": str(rr.get("incident_code", "")),
                "incident_summary": str(rr.get("incident_summary", "")),
                "source_file": os.path.join(LOCAL_PACKS_REL, fn),
            }
            valid_rules.append(normalized)

        compiled_all.extend(compile_rules(valid_rules, pack_name=f"local:{pack_name}"))

    _LOCAL_PACK_CACHE[packs_dir] = (fp, compiled_all)
    return list(compiled_all)

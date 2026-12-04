# -*- coding: utf-8 -*-
"""
Doc Gardener (Periodic Doc Inspection & Staleness Audit)
--------------------------------------------------------
Detects:
1. Broken Markdown file links and dangling references to existing repo top-level directories
2. Stale docs untouched for >= stale_days while repo code kept evolving (via git log)
3. Code-bound doc staleness via front matter `applies_to: [...]` (A4)
4. Bloated Markdown docs (> bloat_lines) and AGENTS.md maps (> map_max_lines)
5. Active plan lifecycle staleness in `docs/plans/active/` (A5)
"""

import os
import re
import time
from typing import Any, Dict, List, Set

from guard_lib.core.git_utils import (
    GLOBAL_TOOL_DIRS,
    ROOT_BUILD_DIRS,
    git_last_commit_ts,
    is_git_repo,
    is_ignored,
    load_guardignore,
)
from guard_lib.core.safe_mode import fail_open
from guard_lib.hygiene.critical_paths import glob_match_path

_MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
_BACKTICK_RE = re.compile(r"`([^`\n]+)`")
_MAP_DOC_NAMES: Set[str] = {"AGENTS.MD", "CLAUDE.MD", "GEMINI.MD", "REVIEW.MD"}
_PLAN_DOC_RE = re.compile(r"(?i)(?:^|/)(?:plan|design|rfc|spec|proposal)[-_a-z0-9]*\.md$")
_CODE_EXTS: Set[str] = {
    ".java", ".xml", ".py", ".sh", ".bash", ".md", ".yml", ".yaml",
    ".json", ".ts", ".tsx", ".js", ".sql",
}


def parse_doc_front_matter(content: str) -> Dict[str, Any]:
    """
    Parse lightweight YAML front matter at top of a Markdown file (stdlib only).
    Supports scalar fields (`owner`, `verified_at`) and list field (`applies_to`).
    """
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    end_idx = -1
    for i in range(1, min(len(lines), 60)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx == -1:
        return {}

    meta: Dict[str, Any] = {}
    current_list_key = ""
    for raw in lines[1:end_idx]:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_list_key:
            val = stripped[2:].strip().strip('"').strip("'")
            if val:
                meta.setdefault(current_list_key, []).append(val)
            continue
        current_list_key = ""
        if ":" not in stripped:
            continue
        key, raw_val = stripped.split(":", 1)
        key = key.strip()
        val = raw_val.strip()
        if not val:
            current_list_key = key
            meta[key] = []
        elif val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            items = [
                item.strip().strip('"').strip("'")
                for item in inner.split(",")
                if item.strip().strip('"').strip("'")
            ]
            meta[key] = items
        else:
            meta[key] = val.strip('"').strip("'")
    return meta


def _should_skip_ref(target: str) -> bool:
    if not target:
        return True
    lower = target.lower()
    if lower.startswith(("http://", "https://", "mailto:", "file://", "#")):
        return True
    if any(ch in target for ch in ["*", "<", ">", "{", "}", "$", "..."]):
        return True
    return False


def _resolve_ref_exists(repo_path: str, doc_dir: str, ref: str) -> bool:
    clean = ref.split("#", 1)[0].split("?", 1)[0].strip()
    if not clean:
        return True
    cand1 = os.path.normpath(os.path.join(doc_dir, clean))
    cand2 = os.path.normpath(os.path.join(repo_path, clean.lstrip("./")))
    return os.path.exists(cand1) or os.path.exists(cand2)


def _walk_repo_files(abs_repo: str, ignore_patterns: List[str]) -> List[str]:
    rel_files: List[str] = []
    for root, dirs, files in os.walk(abs_repo):
        rel_root = os.path.relpath(root, abs_repo).replace("\\", "/")
        is_root = rel_root == "."
        dirs[:] = [
            d
            for d in dirs
            if d not in GLOBAL_TOOL_DIRS
            and not (is_root and d in ROOT_BUILD_DIRS)
            and not (ignore_patterns and is_ignored(os.path.join(root, d), ignore_patterns, repo_root=abs_repo))
        ]
        for fn in sorted(files):
            full = os.path.join(root, fn)
            if ignore_patterns and is_ignored(full, ignore_patterns, repo_root=abs_repo):
                continue
            rel_files.append(os.path.relpath(full, abs_repo).replace("\\", "/"))
    return rel_files


def find_doc_impacts_for_files(
    repo_path: str,
    changed_paths: List[str],
) -> List[Dict[str, Any]]:
    """
    A4: Find Markdown docs whose front matter `applies_to` matches changed_paths
    while the doc itself was NOT updated in the same change set.
    """
    if not changed_paths:
        return []
    abs_repo = os.path.abspath(repo_path)
    ignore_patterns = load_guardignore(abs_repo)
    changed_set = {p.replace("\\", "/").lstrip("./") for p in changed_paths}
    all_files = _walk_repo_files(abs_repo, ignore_patterns)

    impacts: List[Dict[str, Any]] = []
    for rel_doc in all_files:
        if not rel_doc.lower().endswith(".md") or rel_doc in changed_set:
            continue
        full_doc = os.path.join(abs_repo, rel_doc)
        try:
            with open(full_doc, "r", encoding="utf-8", errors="replace") as fp:
                content = fp.read()
        except OSError as exc:
            fail_open(f"doc_gardener.impact_read:{rel_doc}", exc)
            continue

        fm = parse_doc_front_matter(content)
        applies_to = fm.get("applies_to")
        if not isinstance(applies_to, list) or not applies_to:
            continue

        matched_files = [
            cp for cp in sorted(changed_set)
            if any(glob_match_path(cp, str(pat)) for pat in applies_to)
        ]
        if matched_files:
            impacts.append(
                {
                    "signal_id": "DOC-IMPACT",
                    "doc": rel_doc,
                    "owner": str(fm.get("owner", "") or ""),
                    "matched_files": matched_files[:8],
                    "applies_to": [str(p) for p in applies_to],
                }
            )
    return impacts


def scan_docs(
    repo_path: str,
    stale_days: int = 90,
    bloat_lines: int = 300,
    map_max_lines: int = 120,
    plan_active_stale_days: int = 30,
) -> Dict[str, Any]:
    """Scan all Markdown files in repo_path for broken links, staleness, map bloat, and plan lifecycle."""
    abs_repo = os.path.abspath(repo_path)
    ignore_patterns = load_guardignore(abs_repo)
    existing_top_dirs: Set[str] = set()
    try:
        for entry in os.listdir(abs_repo):
            if os.path.isdir(os.path.join(abs_repo, entry)) and entry not in GLOBAL_TOOL_DIRS:
                existing_top_dirs.add(entry)
    except OSError as exc:
        fail_open("doc_gardener.listdir_root", exc)

    is_git = is_git_repo(abs_repo)
    repo_latest_ts = git_last_commit_ts(abs_repo) if is_git else 0
    all_rel_files = _walk_repo_files(abs_repo, ignore_patterns)

    broken_links: List[Dict[str, Any]] = []
    stale_docs: List[Dict[str, Any]] = []
    code_bound_stale_docs: List[Dict[str, Any]] = []
    bloated_docs: List[Dict[str, Any]] = []
    bloated_maps: List[Dict[str, Any]] = []
    plan_docs: List[str] = []
    stale_active_plans: List[Dict[str, Any]] = []
    total_docs = 0
    now_ts = int(time.time())

    for rel_path in all_rel_files:
        if not rel_path.lower().endswith(".md"):
            continue
        full_path = os.path.join(abs_repo, rel_path)
        fn = os.path.basename(rel_path)
        doc_dir = os.path.dirname(full_path)
        total_docs += 1

        is_done_plan = "/plans/done/" in f"/{rel_path}"
        is_active_plan = "/plans/active/" in f"/{rel_path}"
        if not is_done_plan and _PLAN_DOC_RE.search(rel_path):
            plan_docs.append(rel_path)

        try:
            with open(full_path, "r", encoding="utf-8", errors="replace") as fp:
                content = fp.read()
        except OSError as exc:
            fail_open(f"doc_gardener.read:{rel_path}", exc)
            continue

        lines = content.splitlines()
        if fn.upper() in _MAP_DOC_NAMES and len(lines) > map_max_lines:
            bloated_maps.append({"file": rel_path, "lines": len(lines), "limit": map_max_lines})
        if len(lines) > bloat_lines:
            bloated_docs.append({"file": rel_path, "lines": len(lines)})

        # Skip fenced code blocks when scanning links/references
        in_fence = False
        for idx, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue

            for lm in _MD_LINK_RE.finditer(line):
                target = lm.group(1).strip().strip('"').strip("'")
                if _should_skip_ref(target):
                    continue
                if not _resolve_ref_exists(abs_repo, doc_dir, target):
                    broken_links.append(
                        {
                            "file": rel_path,
                            "line_no": idx,
                            "ref": target,
                            "kind": "markdown_link",
                        }
                    )

            for bm in _BACKTICK_RE.finditer(line):
                token = bm.group(1).strip()
                if _should_skip_ref(token) or " " in token or "/" not in token:
                    continue
                if token.startswith("/"):
                    continue
                top_seg = token.split("/", 1)[0]
                ext = os.path.splitext(token.split("#", 1)[0])[1]
                if top_seg in existing_top_dirs and ext in _CODE_EXTS:
                    if not _resolve_ref_exists(abs_repo, doc_dir, token):
                        broken_links.append(
                            {
                                "file": rel_path,
                                "line_no": idx,
                                "ref": token,
                                "kind": "code_path_ref",
                            }
                        )

        doc_ts = git_last_commit_ts(abs_repo, rel_path) if is_git else 0

        # A5: Active plan staleness check (docs/plans/active/*.md)
        if is_active_plan:
            ref_ts = doc_ts
            if ref_ts <= 0:
                try:
                    ref_ts = int(os.path.getmtime(full_path))
                except OSError:
                    ref_ts = now_ts
            age_days = int(max(0, now_ts - ref_ts) / 86400)
            if age_days >= plan_active_stale_days:
                stale_active_plans.append({"file": rel_path, "age_days": age_days})

        # A4: Semantic code-bound staleness via front matter `applies_to`
        fm = parse_doc_front_matter(content)
        applies_to = fm.get("applies_to")
        if is_git and doc_ts > 0 and isinstance(applies_to, list) and applies_to:
            newer_code: List[str] = []
            for candidate in all_rel_files:
                if candidate == rel_path:
                    continue
                if any(glob_match_path(candidate, str(pat)) for pat in applies_to):
                    c_ts = git_last_commit_ts(abs_repo, candidate)
                    if c_ts > doc_ts:
                        newer_code.append(candidate)
            if newer_code:
                code_bound_stale_docs.append(
                    {
                        "file": rel_path,
                        "owner": str(fm.get("owner", "") or ""),
                        "newer_code_files": newer_code[:6],
                    }
                )
        elif is_git and repo_latest_ts > 0 and doc_ts > 0:
            lag_days = int((repo_latest_ts - doc_ts) / 86400)
            if lag_days >= stale_days:
                stale_docs.append(
                    {
                        "file": rel_path,
                        "lag_days": lag_days,
                    }
                )

    return {
        "total_docs": total_docs,
        "is_git_repo": is_git,
        "broken_links": broken_links,
        "stale_docs": stale_docs,
        "code_bound_stale_docs": code_bound_stale_docs,
        "bloated_docs": bloated_docs,
        "bloated_maps": bloated_maps,
        "plan_doc_sprawl": plan_docs if len(plan_docs) >= 5 else [],
        "stale_active_plans": stale_active_plans,
    }

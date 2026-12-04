# -*- coding: utf-8 -*-
"""
Diff Review Gate & Cross-Review / Bug-Triage Packet Generator (v3.1)
--------------------------------------------------------------------
Implements Notebook practices:
- Independent Code Review against changed lines (duplication, fallback, trivial tests, redlines)
- Diff-aware duplicate helper check against existing repository *Util/*Helper modules
- Stale documentation drift check when files are deleted/renamed
- Multi-model Cross-Review & Confidence-Based Bug Stop-Loss prompt packets
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from guard_lib.core.audit import log_review_run
from guard_lib.core.config import load_repo_config
from guard_lib.core.i18n import t
from guard_lib.core.git_utils import (
    EMPTY_TREE_SHA,
    GLOBAL_TOOL_DIRS,
    ROOT_BUILD_DIRS,
    detect_repo_java_stack,
    is_git_repo,
    is_ignored,
    load_guardignore,
    run_git,
)
from guard_lib.core.safe_mode import fail_open
from guard_lib.core.scanner import (
    _parse_diff_added_lines,
    scan_git_commit,
    scan_git_staged,
    scan_text,
)
from guard_lib.hygiene.critical_paths import (
    evaluate_diff_critical_paths,
    load_critical_paths,
    match_critical_paths,
)
from guard_lib.hygiene.design_signals import analyze_file_diff_design_signals
from guard_lib.hygiene.doc_gardener import find_doc_impacts_for_files
from guard_lib.hygiene.infra_indexer import scan_dup_utils
from guard_lib.hygiene.review_state import (
    compute_diff_fingerprint,
    get_review_state,
    record_review_round,
    resolve_incremental_base,
)
from guard_lib.hygiene.test_regression import INDEX_REF, detect_test_regressions

_IGNORED_HELPERS: Set[str] = {
    "of", "valueOf", "getInstance", "main", "builder", "toString",
    "from", "get", "set", "init", "create", "run", "test", "apply",
}
_JAVA_ADDED_STATIC_RE = re.compile(
    r"\bpublic\s+static\s+(?:<[^>]+>\s+)?[a-zA-Z0-9_<>\[\],\s]+\s+([a-zA-Z0-9_]+)\s*\("
)
_JAVA_PUBLIC_METHOD_RE = re.compile(
    r"\bpublic\s+(?:static\s+)?(?:final\s+)?(?:synchronized\s+)?(?:<[^>]+>\s+)?"
    r"[A-Za-z_][\w<>\[\].,\s?]*\s+([a-z_][A-Za-z0-9_]{2,})\s*\("
)
_TS_ADDED_EXPORT_RE = re.compile(
    r"^\s*export\s+(?:async\s+)?(?:function|const)\s+([a-zA-Z_][a-zA-Z0-9_]*)\b"
)
_PY_PUBLIC_DEF_RE = re.compile(r"^\s*(?:async\s+)?def\s+([a-zA-Z][a-zA-Z0-9_]{2,})\s*\(")


LIGHT_PROFILE_MAX_FILES = 3
LIGHT_PROFILE_MAX_LINES = 80
DEEP_TIER_MIN_FILES = 10
DEEP_TIER_MIN_LINES = 300
_REVIEW_POLICY_CANDIDATES = (
    os.path.join(".ai-guard", "REVIEW.md"),
    "REVIEW.md",
)


def load_review_policy(repo_path: str) -> Dict[str, Any]:
    """Load repository-level REVIEW.md contract if present (prefer .ai-guard/REVIEW.md)."""
    abs_repo = os.path.abspath(repo_path)
    cfg = load_repo_config(abs_repo)
    max_lines = int(cfg.get("thresholds", {}).get("doc_map_max_lines", 120) or 120)
    for rel in _REVIEW_POLICY_CANDIDATES:
        full = os.path.join(abs_repo, rel)
        if not os.path.isfile(full):
            continue
        try:
            with open(full, "r", encoding="utf-8", errors="replace") as fp:
                content = fp.read()
        except OSError as exc:
            fail_open(f"review_helper.load_review_policy:{rel}", exc)
            continue
        line_count = len(content.splitlines())
        return {
            "found": True,
            "path": rel.replace("\\", "/"),
            "lines": line_count,
            "max_lines": max_lines,
            "over_limit": line_count > max_lines,
            "content": content,
        }
    return {
        "found": False,
        "path": "",
        "lines": 0,
        "max_lines": max_lines,
        "over_limit": False,
        "content": "",
    }


def classify_review_findings(
    violations: List[Dict[str, Any]],
    test_regressions: List[Dict[str, Any]],
    critical_path_findings: List[Dict[str, Any]],
    design_signals: List[Dict[str, Any]],
    duplicate_infra_candidates: List[Dict[str, Any]],
    stale_doc_refs: List[Dict[str, Any]],
    doc_impacts: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Classify findings into Important / Nit / Pre-existing and group repeated rules by class."""
    important: List[Dict[str, Any]] = []
    nit: List[Dict[str, Any]] = []
    pre_existing: List[Dict[str, Any]] = []

    def _mk_item(
        tier: str,
        rule_id: str,
        file_path: str,
        line_no: int,
        message: str,
        source: str,
    ) -> Dict[str, Any]:
        return {
            "tier": tier,
            "rule_id": rule_id,
            "file_path": file_path,
            "line_no": line_no,
            "message": message,
            "source": source,
            "fingerprint": f"{rule_id}:{file_path}:{line_no}",
        }

    for v in violations:
        rid = str(v.get("rule_id") or "")
        fp = str(v.get("file_path") or "")
        ln = int(v.get("line_no") or 0)
        msg = str(v.get("message") or "")
        is_imp = (
            v.get("severity") == "ERROR"
            or rid.startswith("SECURITY-")
            or bool(v.get("strict_upgrade", False))
        )
        if is_imp:
            important.append(_mk_item("Important", rid, fp, ln, msg, "violation"))
        else:
            nit.append(_mk_item("Nit", rid, fp, ln, msg, "violation"))

    for tr in test_regressions:
        important.append(
            _mk_item(
                "Important",
                str(tr.get("rule_id") or "TEST-REGRESSION"),
                str(tr.get("file_path") or ""),
                int(tr.get("line_no") or 0),
                str(tr.get("message") or ""),
                "test_regression",
            )
        )

    for cf in critical_path_findings:
        important.append(
            _mk_item(
                "Important",
                str(cf.get("rule_id") or "CRITICAL-PATH"),
                str(cf.get("file_path") or ""),
                int(cf.get("line_no") or 0),
                str(cf.get("message") or ""),
                "critical_path",
            )
        )

    for sig in design_signals:
        nit.append(
            _mk_item(
                "Nit",
                str(sig.get("signal_id") or "DESIGN-SIGNAL"),
                str(sig.get("file_path") or ""),
                int(sig.get("line_no") or 0),
                str(sig.get("message") or ""),
                "design_signal",
            )
        )

    for d in duplicate_infra_candidates:
        nit.append(
            _mk_item(
                "Nit",
                "DUP-INFRA",
                str(d.get("file") or ""),
                0,
                t(
                    "hygiene.review_helper.dup_infra_msg",
                    "Added `{method}()` duplicates an existing utility",
                    method=d.get("method", ""),
                ),
                "dup_infra",
            )
        )

    for sd in stale_doc_refs:
        nit.append(
            _mk_item(
                "Nit",
                "STALE-DOC-REF",
                str(sd.get("doc") or ""),
                int(sd.get("line_no") or 0),
                t(
                    "hygiene.review_helper.stale_doc_msg",
                    "Still references deleted/renamed path `{stale_ref}`",
                    stale_ref=sd.get("stale_ref", ""),
                ),
                "stale_doc",
            )
        )

    for di in doc_impacts:
        nit.append(
            _mk_item(
                "Nit",
                "DOC-IMPACT",
                str(di.get("doc") or ""),
                0,
                t(
                    "hygiene.review_helper.doc_impact_msg",
                    "Bound to changed files: {files}",
                    files=", ".join(di.get("matched_files") or []),
                ),
                "doc_impact",
            )
        )

    # Aggregate repeated occurrences of the same rule class (>= 2 hits) so authors fix by class
    by_rule: Dict[str, Dict[str, Any]] = {}
    for item in important + nit:
        rid = item["rule_id"]
        bucket = by_rule.setdefault(
            rid,
            {"rule_id": rid, "tier": item["tier"], "count": 0, "files": []},
        )
        bucket["count"] += 1
        if item["tier"] == "Important":
            bucket["tier"] = "Important"
        if item["file_path"] and item["file_path"] not in bucket["files"]:
            bucket["files"].append(item["file_path"])

    grouped_by_rule = sorted(
        (b for b in by_rule.values() if b["count"] >= 2),
        key=lambda x: (0 if x["tier"] == "Important" else 1, -x["count"], x["rule_id"]),
    )

    return {
        "important": important,
        "nit": nit,
        "pre_existing": pre_existing,
        "grouped_by_rule": grouped_by_rule,
        "counts": {
            "important": len(important),
            "nit": len(nit),
            "pre_existing": len(pre_existing),
        },
    }


def resolve_review_tier(tier: str, diff_analysis: Optional[Dict[str, Any]] = None) -> str:
    """Resolve review rigor tier: quick | standard | deep."""
    norm = (tier or "auto").strip().lower()
    if norm in ("quick", "standard", "deep"):
        return norm
    da = diff_analysis or {}
    if da.get("critical_path_findings") or da.get("test_regressions"):
        return "deep"
    for v in da.get("violations", []):
        if str(v.get("rule_id") or "").startswith("SECURITY-") or v.get("severity") == "ERROR":
            return "deep"
    changed_count = len(da.get("changed_files") or [])
    changed_lines = int(da.get("changed_lines_total") or 0)
    if changed_count >= DEEP_TIER_MIN_FILES or changed_lines >= DEEP_TIER_MIN_LINES:
        return "deep"
    if da.get("profile") == "light":
        return "quick"
    return "standard"


def _resolve_profile(profile: str, changed_count: int, changed_lines: int, has_critical_hit: bool) -> str:
    """`auto` picks the light track for tiny diffs; critical-path hits always force the full track."""
    if profile != "auto":
        return profile
    is_small = changed_count <= LIGHT_PROFILE_MAX_FILES and changed_lines <= LIGHT_PROFILE_MAX_LINES
    return "light" if is_small and not has_critical_hit else "full"


def _get_diff_range_for_commit(repo_path: str, commit_ref: str) -> List[str]:
    parent = run_git(repo_path, ["rev-parse", "--verify", f"{commit_ref}^"])
    if parent.returncode == 0:
        return [f"{commit_ref}^", commit_ref]
    return [EMPTY_TREE_SHA, commit_ref]


def _extract_added_lines_text(diff_text: str) -> List[str]:
    added: List[str] = []
    for line in diff_text.splitlines():
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            added.append(line[1:])
    return added


def _read_verify_receipt(repo_path: str) -> Dict[str, Any]:
    r = run_git(repo_path, ["rev-parse", "--git-dir"])
    if r.returncode != 0 or not r.stdout.strip():
        return {"present": False, "matches_head": False}
    git_dir = r.stdout.strip()
    if not os.path.isabs(git_dir):
        git_dir = os.path.join(repo_path, git_dir)
    receipt_path = os.path.join(git_dir, ".ai_guard_verified")
    if not os.path.isfile(receipt_path):
        return {"present": False, "matches_head": False}

    try:
        with open(receipt_path, "r", encoding="utf-8") as fp:
            data = json.load(fp)
    except (OSError, ValueError) as exc:
        fail_open("review_helper.read_verify_receipt", exc)
        return {"present": True, "matches_head": False, "error": "invalid_json"}

    head_sha = run_git(repo_path, ["rev-parse", "-q", "--verify", "HEAD"]).stdout.strip()
    head_tree = run_git(repo_path, ["rev-parse", "-q", "--verify", "HEAD^{tree}"]).stdout.strip()
    matches = bool(
        (head_tree and data.get("tree") == head_tree)
        or (head_tree and data.get("worktree_tree") == head_tree)
        or (head_sha and data.get("head") == head_sha)
    )
    return {
        "present": True,
        "matches_head": matches,
        "mode": data.get("mode", ""),
        "timestamp": data.get("timestamp", ""),
        "test_classes": data.get("test_classes", []),
        "executed_test_files": data.get("executed_test_files", []),
    }


def _find_public_method_callers(
    repo_path: str,
    modified_symbols: List[Tuple[str, str]],
    ignore_patterns: List[str],
    max_symbols: int = 10,
    max_callers_per_symbol: int = 8,
) -> List[Dict[str, Any]]:
    """
    B4: Grep-level impact report listing callers of modified public methods/functions
    across the repository.
    """
    if not modified_symbols:
        return []
    unique_syms: List[Tuple[str, str]] = []
    seen_sym: Set[str] = set()
    for rel_p, sym in modified_symbols:
        if sym in seen_sym or sym in _IGNORED_HELPERS:
            continue
        seen_sym.add(sym)
        unique_syms.append((rel_p, sym))
        if len(unique_syms) >= max_symbols:
            break

    if not unique_syms:
        return []

    patterns = {sym: re.compile(rf"\b{re.escape(sym)}\s*\(") for _p, sym in unique_syms}
    callers_by_sym: Dict[str, List[str]] = {sym: [] for _p, sym in unique_syms}
    origin_by_sym: Dict[str, str] = {sym: rel_p for rel_p, sym in unique_syms}

    for root, dirs, files in os.walk(repo_path):
        rel_root = os.path.relpath(root, repo_path).replace("\\", "/")
        is_root = rel_root == "."
        dirs[:] = [
            d
            for d in dirs
            if d not in GLOBAL_TOOL_DIRS
            and not (is_root and d in ROOT_BUILD_DIRS)
            and not (ignore_patterns and is_ignored(os.path.join(root, d), ignore_patterns, repo_root=repo_path))
        ]
        for fn in sorted(files):
            if not fn.endswith((".java", ".py", ".ts", ".tsx", ".js")):
                continue
            full = os.path.join(root, fn)
            if ignore_patterns and is_ignored(full, ignore_patterns, repo_root=repo_path):
                continue
            rel = os.path.relpath(full, repo_path).replace("\\", "/")
            try:
                with open(full, "r", encoding="utf-8", errors="replace") as fp:
                    text = fp.read()
            except OSError as exc:
                fail_open(f"review_helper.impact_read:{rel}", exc)
                continue
            for sym, pat in patterns.items():
                if rel == origin_by_sym[sym]:
                    continue
                if len(callers_by_sym[sym]) >= max_callers_per_symbol:
                    continue
                if pat.search(text):
                    callers_by_sym[sym].append(rel)

    report: List[Dict[str, Any]] = []
    for rel_p, sym in unique_syms:
        callers = callers_by_sym.get(sym, [])
        if callers:
            report.append(
                {
                    "symbol": sym,
                    "defined_in": rel_p,
                    "callers": callers,
                }
            )
    return report


def _find_stale_doc_refs(repo_path: str, removed_paths: List[str]) -> List[Dict[str, str]]:
    if not removed_paths:
        return []
    targets: List[Tuple[str, str]] = []
    for p in removed_paths:
        norm = p.replace("\\", "/").lstrip("./")
        base = os.path.basename(norm)
        targets.append((norm, base))

    ignore_patterns = load_guardignore(repo_path)
    findings: List[Dict[str, str]] = []
    for root, dirs, files in os.walk(repo_path):
        rel_root = os.path.relpath(root, repo_path).replace("\\", "/")
        is_root = rel_root == "."
        dirs[:] = [
            d
            for d in dirs
            if d not in GLOBAL_TOOL_DIRS
            and not (is_root and d in ROOT_BUILD_DIRS)
            and not (ignore_patterns and is_ignored(os.path.join(root, d), ignore_patterns, repo_root=repo_path))
        ]
        for fn in sorted(files):
            if not fn.lower().endswith(".md"):
                continue
            full = os.path.join(root, fn)
            rel_doc = os.path.relpath(full, repo_path).replace("\\", "/")
            try:
                with open(full, "r", encoding="utf-8", errors="replace") as fp:
                    lines = fp.read().splitlines()
            except OSError as exc:
                fail_open(f"review_helper.stale_doc_read:{rel_doc}", exc)
                continue
            for idx, line in enumerate(lines, 1):
                for orig_path, base in targets:
                    if orig_path in line or (len(base) >= 6 and base in line):
                        findings.append(
                            {
                                "doc": rel_doc,
                                "line_no": str(idx),
                                "stale_ref": orig_path,
                            }
                        )
                        break
    return findings


def detect_regressions_for_mode(
    abs_repo: str, commit_ref: Optional[str], base_ref: Optional[str], staged: bool
) -> List[Dict[str, Any]]:
    """Run the test-regression comparison with the same baseline `analyze_diff` selected."""
    if commit_ref:
        old_ref, new_ref = _get_diff_range_for_commit(abs_repo, commit_ref)
        return detect_test_regressions(abs_repo, old_ref, new_ref)
    if base_ref:
        return detect_test_regressions(abs_repo, base_ref, None)
    if run_git(abs_repo, ["rev-parse", "-q", "--verify", "HEAD"]).returncode != 0:
        return []
    return detect_test_regressions(abs_repo, "HEAD", INDEX_REF if staged else None)


def analyze_diff(
    repo_path: str,
    staged: bool = False,
    base_ref: Optional[str] = None,
    commit_ref: Optional[str] = None,
    enabled_packs: Optional[Set[str]] = None,
    profile: str = "full",
    incremental: bool = False,
    track_round: bool = False,
) -> Dict[str, Any]:
    """Analyze git diff for static violations, duplicate utils, stale doc refs, and verify receipt.

    `profile`: `full` (default), `light` (skip repo-wide duplicate/design/doc/caller scans) or `auto`.
    `incremental`: when True and no explicit base/commit/staged is given, narrow diff to commits
        since the previous tracked review round (`last_reviewed_sha`).
    `track_round`: when True, persist branch review round state for convergence tracking.
    """
    abs_repo = os.path.abspath(repo_path)
    review_policy = load_review_policy(abs_repo)
    if not is_git_repo(abs_repo):
        return {
            "is_git_repo": False,
            "repo_path": abs_repo,
            "error": t(
                "hygiene.review_helper.not_git_repo",
                "Target directory is not a Git repository.",
            ),
            "changed_files": [],
            "changed_lines_total": 0,
            "violations": [],
            "design_signals": [],
            "duplicate_infra_candidates": [],
            "stale_doc_refs": [],
            "doc_impacts": [],
            "critical_path_findings": [],
            "test_regressions": [],
            "profile": profile,
            "impact_callers": [],
            "verify_receipt": {"present": False, "matches_head": False},
            "review_policy": review_policy,
            "classified_findings": classify_review_findings([], [], [], [], [], [], []),
            "convergence": {},
            "incremental_base": "",
        }

    ignore_patterns = load_guardignore(abs_repo)
    repo_stack = detect_repo_java_stack(abs_repo)

    incremental_base = ""
    if incremental and not commit_ref and not base_ref and not staged:
        inc_sha = resolve_incremental_base(abs_repo)
        if inc_sha:
            base_ref = inc_sha
            incremental_base = inc_sha

    # 1. Collect changed files (--name-status) and line stats (--numstat)
    if commit_ref:
        diff_range = _get_diff_range_for_commit(abs_repo, commit_ref)
        ns_res = run_git(abs_repo, ["diff", "--name-status"] + diff_range)
        num_res = run_git(abs_repo, ["diff", "--numstat"] + diff_range)
        mode_label = f"commit:{commit_ref}"
    elif base_ref:
        ns_res = run_git(abs_repo, ["diff", "--name-status", base_ref])
        num_res = run_git(abs_repo, ["diff", "--numstat", base_ref])
        mode_label = f"incremental:{base_ref[:8]}" if incremental_base else f"base:{base_ref}"
    elif staged:
        ns_res = run_git(abs_repo, ["diff", "--cached", "--name-status"])
        num_res = run_git(abs_repo, ["diff", "--cached", "--numstat"])
        mode_label = "staged"
    else:
        has_head = run_git(abs_repo, ["rev-parse", "-q", "--verify", "HEAD"]).returncode == 0
        if has_head:
            ns_res = run_git(abs_repo, ["diff", "--name-status", "HEAD"])
            num_res = run_git(abs_repo, ["diff", "--numstat", "HEAD"])
            mode_label = "worktree"
        else:
            ns_res = run_git(abs_repo, ["diff", "--cached", "--name-status"])
            num_res = run_git(abs_repo, ["diff", "--cached", "--numstat"])
            mode_label = "staged"

    changed_files: List[Dict[str, str]] = []
    removed_paths: List[str] = []
    active_rel_paths: List[str] = []

    for line in ns_res.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        status = parts[0].strip()
        if status.startswith("R") and len(parts) >= 3:
            old_p, new_p = parts[1].strip(), parts[2].strip()
            changed_files.append({"status": status, "path": new_p, "old_path": old_p})
            removed_paths.append(old_p)
            active_rel_paths.append(new_p)
        else:
            p = parts[1].strip()
            changed_files.append({"status": status, "path": p})
            if status.startswith("D"):
                removed_paths.append(p)
            else:
                active_rel_paths.append(p)

    # B2 inputs: per-file line stats (also drives the light/full profile decision)
    numstat_by_path: Dict[str, Tuple[int, int]] = {}
    for line in num_res.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        a = int(parts[0]) if parts[0].isdigit() else 0
        d = int(parts[1]) if parts[1].isdigit() else 0
        numstat_by_path[parts[-1].strip()] = (a, d)

    changed_stats = [
        {
            "path": item["path"],
            "status": item.get("status", "M"),
            "added": numstat_by_path.get(item["path"], (0, 0))[0],
            "deleted": numstat_by_path.get(item["path"], (0, 0))[1],
        }
        for item in changed_files
        if item.get("path")
    ]
    critical_path_findings = evaluate_diff_critical_paths(abs_repo, changed_stats)
    cp_entries = load_critical_paths(abs_repo)
    touches_critical = bool(critical_path_findings) or any(
        match_critical_paths(item["path"], abs_repo, entries=cp_entries)
        for item in changed_files
        if item.get("path")
    )
    changed_lines_total = sum(a + d for a, d in numstat_by_path.values())
    resolved_profile = _resolve_profile(
        profile,
        len(changed_files),
        changed_lines_total,
        touches_critical,
    )
    is_light = resolved_profile == "light"

    # 2. Static scan on changed lines
    violations = []
    if commit_ref:
        violations = scan_git_commit(
            commit_ref,
            ignore_patterns=ignore_patterns,
            repo_path=abs_repo,
            enabled_packs=enabled_packs,
        )
    elif staged:
        violations = scan_git_staged(
            ignore_patterns=ignore_patterns,
            repo_path=abs_repo,
            enabled_packs=enabled_packs,
        )
    else:
        for rel_p in active_rel_paths:
            if ignore_patterns and is_ignored(rel_p, ignore_patterns, repo_root=abs_repo):
                continue
            full_p = os.path.join(abs_repo, rel_p)
            if not os.path.isfile(full_p):
                continue
            if base_ref:
                d_res = run_git(abs_repo, ["diff", "-U0", base_ref, "--", rel_p])
            else:
                d_res = run_git(abs_repo, ["diff", "-U0", "HEAD", "--", rel_p])
            changed_lines = _parse_diff_added_lines(d_res.stdout)
            if not changed_lines:
                continue
            try:
                with open(full_p, "r", encoding="utf-8", errors="replace") as fp:
                    content = fp.read()
                violations.extend(
                    scan_text(
                        rel_p,
                        content,
                        target_lines=changed_lines,
                        repo_stack=repo_stack,
                        is_commit_mode=True,
                        enabled_packs=enabled_packs,
                        repo_path=abs_repo,
                    )
                )
            except OSError as exc:
                fail_open(f"review_helper.scan_worktree:{rel_p}", exc)

    # 3. Diff-aware duplicate utility check against existing repo *Util/*Helper
    dup_scan = {} if is_light else scan_dup_utils(abs_repo)
    existing_method_map: Dict[str, List[str]] = {}
    for u in dup_scan.get("util_classes", []):
        for m in u.get("methods", []):
            if m not in _IGNORED_HELPERS:
                existing_method_map.setdefault(m, []).append(u["file"])

    status_by_path: Dict[str, str] = {
        item["path"]: item.get("status", "") for item in changed_files if item.get("path")
    }
    duplicate_infra_candidates: List[Dict[str, Any]] = []
    design_signals: List[Dict[str, Any]] = []
    modified_public_symbols: List[Tuple[str, str]] = []
    seen_dup: Set[Tuple[str, str]] = set()
    for rel_p in ([] if is_light else active_rel_paths):
        if commit_ref:
            diff_range = _get_diff_range_for_commit(abs_repo, commit_ref)
            d_res = run_git(abs_repo, ["diff", "-U3"] + diff_range + ["--", rel_p])
        elif base_ref:
            d_res = run_git(abs_repo, ["diff", "-U3", base_ref, "--", rel_p])
        elif staged:
            d_res = run_git(abs_repo, ["diff", "--cached", "-U3", "--", rel_p])
        else:
            d_res = run_git(abs_repo, ["diff", "-U3", "HEAD", "--", rel_p])

        diff_text = d_res.stdout
        added_lines = _extract_added_lines_text(diff_text)
        for line in added_lines:
            candidates = []
            if rel_p.endswith(".java"):
                candidates.extend(m.group(1) for m in _JAVA_ADDED_STATIC_RE.finditer(line))
                for pm in _JAVA_PUBLIC_METHOD_RE.finditer(line):
                    modified_public_symbols.append((rel_p, pm.group(1)))
            elif rel_p.endswith((".ts", ".tsx", ".js")):
                for tm in _TS_ADDED_EXPORT_RE.finditer(line):
                    candidates.append(tm.group(1))
                    modified_public_symbols.append((rel_p, tm.group(1)))
            elif rel_p.endswith(".py"):
                for pym in _PY_PUBLIC_DEF_RE.finditer(line):
                    modified_public_symbols.append((rel_p, pym.group(1)))

            for sym in candidates:
                if sym in _IGNORED_HELPERS:
                    continue
                other_files = [f for f in existing_method_map.get(sym, []) if f != rel_p]
                if other_files and (rel_p, sym) not in seen_dup:
                    seen_dup.add((rel_p, sym))
                    duplicate_infra_candidates.append(
                        {
                            "file": rel_p,
                            "method": sym,
                            "existing_files": sorted(set(other_files)),
                        }
                    )

        # 3b. Architecture & hotpath design signals on Java diff
        if rel_p.endswith(".java") and diff_text and not (
            ignore_patterns and is_ignored(rel_p, ignore_patterns, repo_root=abs_repo)
        ):
            file_content = ""
            if commit_ref:
                show_res = run_git(abs_repo, ["show", f"{commit_ref}:{rel_p}"])
                if show_res.returncode == 0:
                    file_content = show_res.stdout
            elif staged:
                show_res = run_git(abs_repo, ["show", f":{rel_p}"])
                if show_res.returncode == 0:
                    file_content = show_res.stdout
            else:
                full_p = os.path.join(abs_repo, rel_p)
                if os.path.isfile(full_p):
                    try:
                        with open(full_p, "r", encoding="utf-8", errors="replace") as fp:
                            file_content = fp.read()
                    except OSError as exc:
                        file_content = fail_open(f"review_helper.read_java:{rel_p}", exc, default="")
            if file_content:
                design_signals.extend(
                    analyze_file_diff_design_signals(
                        rel_p,
                        diff_text,
                        file_content,
                        repo_root=abs_repo,
                        include_layer_leak=True,
                        is_new_file=status_by_path.get(rel_p, "").startswith("A"),
                    )
                )

    stale_doc_refs = _find_stale_doc_refs(abs_repo, removed_paths)
    doc_impacts = [] if is_light else find_doc_impacts_for_files(abs_repo, active_rel_paths)

    impact_callers = (
        [] if is_light else _find_public_method_callers(abs_repo, modified_public_symbols, ignore_patterns)
    )
    test_regressions = detect_regressions_for_mode(abs_repo, commit_ref, base_ref, staged)
    verify_receipt = _read_verify_receipt(abs_repo)
    violation_dicts = [v.to_dict() for v in violations]
    classified = classify_review_findings(
        violation_dicts,
        test_regressions,
        critical_path_findings,
        design_signals,
        duplicate_infra_candidates,
        stale_doc_refs,
        doc_impacts,
    )

    if track_round:
        fp_info = compute_diff_fingerprint(abs_repo, staged=staged)
        imp_fps = [item["fingerprint"] for item in classified["important"]]
        all_fps = imp_fps + [item["fingerprint"] for item in classified["nit"]]
        convergence = record_review_round(
            abs_repo,
            important_fingerprints=imp_fps,
            all_fingerprints=all_fps,
            head_sha=fp_info["head_sha"],
            diff_hash=fp_info["diff_hash"],
        )
        log_review_run(
            repo_path=abs_repo,
            branch=str(convergence.get("branch", "unknown")),
            round_num=int(convergence.get("round", 1)),
            converged=bool(convergence.get("converged", False)),
            important_count=classified["counts"]["important"],
            nit_count=classified["counts"]["nit"],
            profile=resolved_profile,
            incremental=bool(incremental_base),
        )
    else:
        convergence = get_review_state(abs_repo)

    return {
        "is_git_repo": True,
        "repo_path": abs_repo,
        "mode": mode_label,
        "changed_files": changed_files,
        "changed_lines_total": changed_lines_total,
        "violations": violation_dicts,
        "design_signals": design_signals,
        "duplicate_infra_candidates": duplicate_infra_candidates,
        "stale_doc_refs": stale_doc_refs,
        "doc_impacts": doc_impacts,
        "critical_path_findings": critical_path_findings,
        "test_regressions": test_regressions,
        "profile": resolved_profile,
        "impact_callers": impact_callers,
        "verify_receipt": verify_receipt,
        "review_policy": review_policy,
        "classified_findings": classified,
        "convergence": convergence,
        "incremental_base": incremental_base,
        "existing_utils_count": dup_scan.get("total_utils", 0),
        "existing_utils_sample": [
            {"file": u["file"], "methods": u["methods"][:6]}
            for u in dup_scan.get("util_classes", [])[:12]
        ],
    }


def render_review_packet(
    mode: str,
    repo_path: str,
    diff_analysis: Optional[Dict[str, Any]] = None,
    issue: str = "",
    tier: str = "auto",
) -> str:
    """Render an independent Cross-Review, Code-Review, PR-Summary, or Bug-Triage prompt packet."""
    abs_repo = os.path.abspath(repo_path)
    if mode == "plan":
        lines = [
            "# Cross-Review Plan Packet",
            "",
            f"- **Target Repo**: `{abs_repo}`",
            f"- **Proposal / Scope**: {issue or '(paste design proposal or PLAN.md here)'}",
            "",
            "## Reviewer Role (Adversarial / Edge-Case Focus)",
            "Review this plan as an independent principal architect. Implementation must wait until all high-risk boundaries reach consensus:",
            "1. **Clarity & Scope**: Does the plan clearly explain UI/API changes, core data flow, expected file list, and explicit Non-Goals in plain terms?",
            "2. **Reuse & License Compliance**: Did it check and reuse existing `*Util`/`*Helper`/components first? For any new OSS dependency, were license (MIT/Apache vs GPL/AGPL) and stack compatibility verified?",
            "3. **Concurrency & Edge Cases**: Probe race conditions, null/error paths, legacy data compatibility, end-to-end timeouts, and environment isolation.",
            "4. **Human Decisions & Rollback**: Are open product/engineering decisions explicit, along with tiered verification (scoped unit -> E2E/manual -> full regression) and rollback / Safe Mode?",
            "",
            "## Output Format",
            "- **Output Language**: Deliver your final review summary and recommendations in the user's / local machine's language.",
            "- `Verdict`: `[APPROVE / REVISE BEFORE CODING]`",
            "- `Blocking Risks` (with concrete trigger conditions and fixes)",
            "- `Questions Requiring Human Sign-Off`",
        ]
        return "\n".join(lines)

    if mode == "bug-triage":
        lines = [
            "# Independent Bug Triage & Stop-Loss Packet",
            "",
            f"- **Target Repo**: `{abs_repo}`",
            f"- **Symptom / Failure**: {issue or '(describe repro steps, error logs, and failed fix rounds)'}",
            "",
            "## Analysis Constraints (No Blind Edits)",
            "When the same bug fails to converge after 2-3 fix rounds, switch to independent root-cause and confidence triage:",
            "1. **Primary Root-Cause Hypothesis**: State the most likely firsthand root cause in 2-3 sentences.",
            "2. **Direct Code / Log Evidence**: Cite only verified `file:line` paths and log excerpts actually read; never guess unverified details.",
            "3. **Confidence Score (0-100%)**: State your root-cause confidence and list unresolved uncertainties.",
            "4. **Stop-Loss Thresholds**:",
            "   - **>= 90%**: Provide a minimal targeted fix and exact scoped verification command.",
            "   - **70% - 89%**: Add only a minimal reproduction or diagnostic log without widening code changes.",
            "   - **< 70% (Hard Stop-Loss)**: Stop patching immediately. Recommend cutting/degrading the feature or pivoting to a safer workaround instead of destabilizing working code.",
            "",
            "- **Output Language**: Deliver your final triage summary and recommendation in the user's / local machine's language.",
        ]
        return "\n".join(lines)

    if mode == "characterize":
        lines = [
            "# Legacy Critical-Path Characterization / Golden Master Packet (B5)",
            "",
            f"- **Target Repo**: `{abs_repo}`",
            f"- **Target Method / Path**: {issue or '(specify target class and method signature)'}",
            "",
            "## Discipline (Lock Existing Behavior Before Changing Logic)",
            "Before modifying any critical path or under-tested legacy Java 8 method, lock down its **current observed behavior** with characterization tests:",
            "1. **Test-Only Pre-Commit**: Add characterization tests first with zero production-code changes; run them to confirm they faithfully capture current behavior (boundaries, nulls, timezones, exceptions).",
            "2. **Pure JUnit 4 + Mockito 2 (optional JDK 8-compatible ApprovalTests.Java)**:",
            "   - Never introduce JUnit 5 (`org.junit.jupiter.*`) or PowerMock.",
            "   - If using `ApprovalTests.Java`, pin a JDK 8-compatible version and verify its Apache-2.0 license; otherwise use JUnit 4 parameterized table-driven assertions (zero new deps).",
            "3. **Required Input Matrix**:",
            "   - Typical happy-path samples",
            "   - Critical boundary cases (`null`, empty string, boundary timestamps, threshold edges, dialed vs undialed, etc.)",
            "   - Grayscale switch on/off and env differences (`tcsprod` vs `sigprod`)",
            "4. **Post-Change Verification**: After editing production code, run `agent-verify --changed-tests`; only the intended branch snapshots may change while all other legacy behavior stays 100% unchanged.",
            "",
            "- **Output Language**: Deliver your final summary in the user's / local machine's language.",
        ]
        return "\n".join(lines)

    if mode == "pr-summary":
        da = diff_analysis or {}
        changed = da.get("changed_files", [])
        cp_findings = da.get("critical_path_findings", [])
        receipt = da.get("verify_receipt", {})
        classified = da.get("classified_findings") or {}
        counts = classified.get("counts") or {"important": 0, "nit": 0, "pre_existing": 0}
        resolved_tier = resolve_review_tier(tier, da)
        test_classes = receipt.get("test_classes") or []
        exec_files = receipt.get("executed_test_files") or []
        tested_items = test_classes or exec_files
        risk_label = {"deep": "High (Deep Review)", "standard": "Medium (Standard)", "quick": "Low (Quick)"}[resolved_tier]

        lines = [
            "# PR / MR Delivery Summary (Testing / Risk / How to Revert)",
            "",
            f"- **Target Repo**: `{abs_repo}` (Diff: `{da.get('mode', 'worktree')}` | Changed files: {len(changed)} | Changed lines: {da.get('changed_lines_total', 0)})",
            f"- **Finding Tiers**: `Important: {counts.get('important', 0)} | Nit: {counts.get('nit', 0)} | Pre-existing: {counts.get('pre_existing', 0)}`",
            "",
            "## Testing",
            f"- **Verify Receipt (`agent-verify`)**: {'Matched current tree' if receipt.get('matches_head') else 'Not matched (run `agent-verify --changed-tests` before merge)'}",
        ]
        if tested_items:
            lines.append(f"- **Executed Tests**: {', '.join(f'`{t_item}`' for t_item in tested_items[:10])}")
        else:
            lines.append("- **Executed Tests**: (fill in actual test commands, key scenarios, or verification evidence)")
        if issue:
            lines.append(f"- **Additional Notes**: {issue}")

        lines.extend(
            [
                "",
                "## Risk",
                f"- **Risk Level**: `{risk_label}`",
            ]
        )
        if cp_findings:
            lines.append(f"- **Critical-Path Hits**: {len(cp_findings)} (requires owner review and mandatory critical-path tests)")
            for cf in cp_findings[:8]:
                lines.append(f"  - `{cf['rule_id']}` `{cf['file_path']}` — {cf['message']}")
        else:
            lines.append("- **Critical-Path Hits**: None")
        if counts.get("important", 0) > 0:
            lines.append(f"- **Open Blockers (`[Important]`)**: {counts['important']} (must fix or document exemption before merge)")
        else:
            lines.append("- **Blocker Status**: `No Important Issues Found`")

        lines.extend(
            [
                "",
                "## How to revert",
                "- **Feature Flag / Grayscale**: Disable the Apollo / Feature Flag first for instant mitigation if gated.",
                "- **Code Revert**: Run `git revert <merge_commit_sha>` or follow `guard-release rollback-plan --dir .` to restore the previous release snapshot.",
                "- **Data / Schema Impact**: (note any irreversible DDL or cache schema changes; otherwise state 'No persistent schema changes; safe to revert directly')",
                "",
                "- **Output Language**: When polishing this summary for reviewers, write the final user-facing PR description in the user's / local machine's language.",
            ]
        )
        return "\n".join(lines)

    # Default: mode == "code"
    da = diff_analysis or {}
    changed = da.get("changed_files", [])
    violations = da.get("violations", [])
    design_signals = da.get("design_signals", [])
    dups = da.get("duplicate_infra_candidates", [])
    stale_docs = da.get("stale_doc_refs", [])
    doc_impacts = da.get("doc_impacts", [])
    cp_findings = da.get("critical_path_findings", [])
    impact_callers = da.get("impact_callers", [])
    receipt = da.get("verify_receipt", {})
    utils_sample = da.get("existing_utils_sample", [])
    review_policy = da.get("review_policy") or load_review_policy(abs_repo)
    classified = da.get("classified_findings") or classify_review_findings(
        violations,
        da.get("test_regressions", []),
        cp_findings,
        design_signals,
        dups,
        stale_docs,
        doc_impacts,
    )
    counts = classified.get("counts") or {"important": 0, "nit": 0, "pre_existing": 0}
    grouped_rules = classified.get("grouped_by_rule") or []
    convergence = da.get("convergence") or {}
    resolved_tier = resolve_review_tier(tier, da)
    verdict_hint = (
        "No Important Issues Found (static/rule layer)"
        if counts.get("important", 0) == 0
        else f"{counts['important']} [Important] blocking issue(s) to resolve"
    )

    lines = [
        "# Independent Code Review Packet",
        "",
        f"- **Target Repo**: `{abs_repo}` (Diff mode: `{da.get('mode', 'worktree')}` | Tier: `{resolved_tier}`)",
        f"- **Tier Summary**: `Important: {counts.get('important', 0)} | Nit: {counts.get('nit', 0)} | Pre-existing: {counts.get('pre_existing', 0)}` — {verdict_hint}",
        f"- **Changed Files**: {len(changed)} | **Static Hits**: {len(violations)} | **Design/Hotpath Signals**: {len(design_signals)} | **Duplicate Helpers**: {len(dups)} | **Doc Impact/Stale**: {len(doc_impacts) + len(stale_docs)} | **Critical-Path Alerts**: {len(cp_findings)}",
        f"- **Verify Receipt (`agent-verify`)**: {'Matched current tree' if receipt.get('matches_head') else 'Not matched or missing'}",
    ]
    if convergence.get("round"):
        round_no = convergence["round"]
        max_rounds = convergence.get("max_rounds", 3)
        rep_cnt = len(convergence.get("repeated_fingerprints") or [])
        lines.append(
            f"- **Review Convergence Round**: `{round_no}/{max_rounds}`"
            + (f" | Repeated hits across rounds: `{rep_cnt}`" if rep_cnt else "")
        )
        if convergence.get("limit_reached"):
            lines.extend(
                [
                    "",
                    f"> [!CAUTION] **Review convergence limit reached (round {round_no}/{max_rounds})**: Stop review-fix ping-pong! Re-evaluate the approach or run `guard-review packet --mode bug-triage` for stop-loss triage, and use `--incremental` for follow-up diffs.",
                ]
            )

    lines.extend(["", "## 1. Changed Files"])
    if changed:
        for item in changed[:30]:
            old = f" (from `{item['old_path']}`)" if item.get("old_path") else ""
            lines.append(f"- `{item['status']}` `{item['path']}`{old}")
    else:
        lines.append("- (No diff changes detected in the requested scope)")

    if grouped_rules:
        lines.extend(["", "## 1e. Grouped Findings by Rule Class (Fix by Class, Not Line-by-Line)"])
        for grp in grouped_rules[:10]:
            f_list = ", ".join(f"`{f}`" for f in grp["files"][:5])
            lines.append(
                f"- `[{grp['tier']}]` `{grp['rule_id']}` hit **{grp['count']}** times ({f_list}) — fix all occurrences together"
            )

    regressions = da.get("test_regressions", [])
    if regressions:
        lines.extend(["", "## 1a. Test Regression Alerts (Deleted Tests / Weakened Assertions)"])
        for tr in regressions:
            lines.append(f"- `[{tr['rule_id']}]` `{tr['file_path']}` — {tr['message']}")

    if cp_findings:
        lines.extend(["", "## 1b. Critical-Path Gate Alerts"])
        for cf in cp_findings:
            lines.append(f"- `[{cf['rule_id']}]` `{cf['file_path']}` — {cf['message']} (Fix: {cf['fix_suggestion']})")

    if impact_callers:
        lines.extend(["", "## 1c. Upstream Callers of Modified Public Symbols (Impact Report)"])
        for ic in impact_callers:
            lines.append(
                f"- `{ic['symbol']}()` (`{ic['defined_in']}`) referenced by: {', '.join(f'`{c}`' for c in ic['callers'])}"
            )

    if doc_impacts:
        lines.extend(["", "## 1d. Code-Bound Documentation Impact (DOC-IMPACT)"])
        for di in doc_impacts:
            lines.append(
                f"- `[DOC-IMPACT]` `{di['doc']}` covers {', '.join(f'`{f}`' for f in di['matched_files'])}; check whether docs need updating"
            )

    if design_signals:
        lines.extend(["", "## 2. Architecture & Hot-Path Design Signals"])
        for sig in design_signals[:20]:
            lines.append(
                f"- `[{sig['signal_id']}]` `{sig['file_path']}:{sig['line_no']}` — {sig['message']} (Fix: {sig['fix_suggestion']})"
            )

    if dups:
        lines.extend(["", "## 3. Possible Duplicate Utility Alerts"])
        for d in dups:
            lines.append(
                f"- `{d['file']}` adds `{d['method']}()`, duplicating existing utility: {', '.join(d['existing_files'])}"
            )

    if stale_docs:
        lines.extend(["", "## 4. Stale Doc References from Deleted/Renamed Files"])
        for sd in stale_docs[:15]:
            lines.append(f"- `{sd['doc']}:{sd['line_no']}` still references deleted/renamed path `{sd['stale_ref']}`")

    if utils_sample:
        lines.extend(["", "## 5. Existing Repo Utilities (Verify Reuse)"])
        for u in utils_sample[:8]:
            ms = ", ".join(f"`{m}()`" for m in u["methods"]) or "-"
            lines.append(f"- `{u['file']}`: {ms}")

    if review_policy.get("found"):
        policy_lines = review_policy["content"].splitlines()[:80]
        truncated_note = " (truncated to first 80 lines)" if review_policy["lines"] > 80 else ""
        lines.extend(
            [
                "",
                f"## 6. Repo Review Contract (`{review_policy['path']}`{truncated_note})",
                *policy_lines,
            ]
        )

    sec_line = (
        "6. **Deep Security Audit (Required in Deep Tier)**: Check authn/authz bypass, SQL/SpEL injection, unsafe deserialization, credential leaks, and untrusted input validation."
        if resolved_tier == "deep"
        else "6. **Baseline Security Check**: Confirm no plaintext secrets, SQL/SpEL injection, or unsafe deserialization."
    )
    lines.extend(
        [
            "",
            f"## 7. Two-Stage Independent Review & Evidence-Filter Protocol (Tier: `{resolved_tier}`)",
            "### Stage 1: Real Defect & Contract Inspection",
            "1. **Non-Intrusive Legacy Paths**: Do new pre-guards leave pass-through paths state-free without skipping legacy interception/cleanup via implicit cross-method flags?",
            "2. **Data-Driven & Hot-Reloadable**: Are locale/tenant/channel lexicons and thresholds placed in `*Registry`/`*Config`/`*Spec` with independent fallback switches?",
            "3. **Hot-Path Short-Circuit Cost**: Are O(1) length/null/env guards placed before regexes, allocations, or duplicate Unicode normalization?",
            "4. **Boundary Contracts & Cleanup**: Do `null`/error edges honor fail-open (or explicit contracts), with no redundant `fallback` branches or empty `catch` blocks?",
            "5. **End-to-End Closure & Test Quality**: Is the core flow verified, existing infra reused, and free of trivial/fake-green tests?",
            sec_line,
            "",
            "### Stage 2: Evidence Filtering & Tiered Output (No Noise-Driven Loops)",
            "- **Source Evidence Required**: Verify every finding against actual source with exact `file:line` evidence and trigger path; drop speculative claims.",
            "- **Three Tiers**: Label each item `[Important]` (blocking bug/security/contract break), `[Nit]` (optional cleanup, non-blocking), or `[Pre-existing]` (pre-existing issue outside this diff).",
            "- **Group by Class**: Merge repeated occurrences of the same issue class into one entry with file/line scope.",
            "- **Top-Line Verdict**: Begin with `Important: N | Nit: M | Pre-existing: K`; if no blockers exist, explicitly write `No Important Issues Found`.",
            "- **Output Language**: Write your final review summary and findings in the user's / local machine's language.",
        ]
    )
    return "\n".join(lines)

# -*- coding: utf-8 -*-
"""
Critical Paths Guardrail (B1, B2, B3)
-------------------------------------
Loads `<repo>/.ai-guard/critical-paths.json` (or `critical_paths` in `.ai-guard/config.json`)
to protect high-risk business flows with:
- B1: Just-in-time invariant context injection on PreToolUse edits
- B2: Staged / Diff size limit (`max_changed_lines`), mixed-refactor warning, and Plan/Ack reminder
- B3: Pre-push verification that matching critical-path tests were actually executed in agent-verify
"""

import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from guard_lib.core.config import load_repo_config
from guard_lib.core.git_utils import is_git_repo, run_git
from guard_lib.core.i18n import t
from guard_lib.core.models import Violation
from guard_lib.core.safe_mode import fail_open


def _glob_to_regex(pattern: str) -> re.Pattern:
    """Convert a glob pattern supporting `**`, `*`, and `?` into a compiled regex."""
    norm = pattern.replace("\\", "/").lstrip("./")
    if norm.startswith("/"):
        norm = norm[1:]
    parts: List[str] = []
    i = 0
    n = len(norm)
    while i < n:
        ch = norm[i]
        if ch == "*":
            if i + 1 < n and norm[i + 1] == "*":
                if i + 2 < n and norm[i + 2] == "/":
                    parts.append("(?:.+/)?")
                    i += 3
                else:
                    parts.append(".*")
                    i += 2
            else:
                parts.append("[^/]*")
                i += 1
        elif ch == "?":
            parts.append("[^/]")
            i += 1
        else:
            parts.append(re.escape(ch))
            i += 1
    return re.compile("^" + "".join(parts) + "$")


def glob_match_path(rel_path: str, pattern: str) -> bool:
    """Match a repo-relative path against a glob pattern supporting `**`."""
    norm_path = rel_path.replace("\\", "/").lstrip("./").lstrip("/")
    if not norm_path or not pattern:
        return False
    regex = _glob_to_regex(pattern)
    if regex.match(norm_path):
        return True
    # Also allow matching basename when pattern has no '/'
    if "/" not in pattern.replace("\\", "/"):
        return bool(regex.match(os.path.basename(norm_path)))
    return False


def load_critical_paths(repo_path: str) -> List[Dict[str, Any]]:
    """Load critical path entries for repo_path (merged from critical-paths.json & config.json)."""
    cfg = load_repo_config(repo_path)
    raw = cfg.get("critical_paths") or []
    return [item for item in raw if isinstance(item, dict) and item.get("paths")]


def match_critical_paths(
    file_path: str,
    repo_path: str,
    entries: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Return all critical-path definitions matching file_path."""
    items = load_critical_paths(repo_path) if entries is None else entries
    if not items:
        return []

    abs_repo = os.path.abspath(repo_path)
    if os.path.isabs(file_path):
        try:
            rel = os.path.relpath(file_path, abs_repo).replace("\\", "/")
            if rel.startswith("../"):
                return []
        except ValueError:
            return []
    else:
        rel = file_path.replace("\\", "/").lstrip("./")

    matched: List[Dict[str, Any]] = []
    for entry in items:
        paths = entry.get("paths") or []
        if any(glob_match_path(rel, str(pat)) for pat in paths):
            matched.append(entry)
    return matched


def format_critical_context_notice(
    rel_path: str,
    matched: List[Dict[str, Any]],
) -> Tuple[str, str]:
    """Format (model_message, user_markdown) injecting invariants before editing a critical file."""
    ids = ", ".join(str(m.get("id", "critical")) for m in matched)
    model_lines = [
        f"[ai-guard critical-path guard (B1)] Editing critical-path file `{rel_path}` (matched: {ids}). Follow all invariants strictly:"
    ]
    user_lines = [
        t(
            "hygiene.critical_paths.user_banner",
            "> [!IMPORTANT] **Critical-path guard triggered**: `{rel_path}` (`{ids}`)",
            rel_path=rel_path,
            ids=ids,
        ),
        "",
    ]
    for m in matched:
        cid = str(m.get("id", "critical"))
        owner = str(m.get("owner", "") or "-")
        max_lines = m.get("max_changed_lines")
        invariants = [str(inv) for inv in (m.get("invariants") or []) if str(inv).strip()]
        tests = [str(item) for item in (m.get("tests") or []) if str(item).strip()]
        reqs = [str(r) for r in (m.get("require") or []) if str(r).strip()]

        model_header = f"- **Path `{cid}`** (Owner: `{owner}`"
        if max_lines:
            model_header += f", recommended max diff <= {max_lines} lines"
        model_header += ")"
        model_lines.append(model_header)

        if max_lines:
            user_header = t(
                "hygiene.critical_paths.user_entry_with_max",
                "- **Path `{cid}`** (Owner: `{owner}`, max diff <= {max_lines} lines)",
                cid=cid,
                owner=owner,
                max_lines=max_lines,
            )
        else:
            user_header = t(
                "hygiene.critical_paths.user_entry",
                "- **Path `{cid}`** (Owner: `{owner}`)",
                cid=cid,
                owner=owner,
            )
        user_lines.append(user_header)

        for inv in invariants:
            model_lines.append(f"  - Invariant: {inv}")
            user_lines.append(
                t("hygiene.critical_paths.user_invariant", "  - Invariant: {inv}", inv=inv)
            )
        if tests:
            t_str = ", ".join(f"`{item}`" for item in tests)
            model_lines.append(f"  - Required tests: {t_str}")
            user_lines.append(
                t("hygiene.critical_paths.user_tests", "  - Required tests: {tests}", tests=t_str)
            )
        if reqs:
            req_str = ", ".join(reqs)
            model_lines.append(f"  - Gate requirements: {req_str}")
            user_lines.append(
                t(
                    "hygiene.critical_paths.user_requirements",
                    "  - Gate requirements: `{reqs}`",
                    reqs=req_str,
                )
            )

    return "\n".join(model_lines), "\n".join(user_lines)


def evaluate_diff_critical_paths(
    repo_path: str,
    changed_file_stats: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Evaluate changed files against critical-paths.json rules (B2).
    `changed_file_stats`: list of {"path": str, "status": str, "added": int, "deleted": int}
    Returns structured advisory finding dicts.
    """
    entries = load_critical_paths(repo_path)
    if not entries or not changed_file_stats:
        return []

    findings: List[Dict[str, Any]] = []
    by_cp: Dict[str, Dict[str, Any]] = {}

    for item in changed_file_stats:
        rel_p = str(item.get("path", "") or "")
        if not rel_p:
            continue
        matched = match_critical_paths(rel_p, repo_path, entries=entries)
        for cp in matched:
            cid = str(cp.get("id", "critical"))
            bucket = by_cp.setdefault(
                cid,
                {
                    "entry": cp,
                    "files": [],
                    "statuses": set(),
                    "changed_lines": 0,
                },
            )
            bucket["files"].append(rel_p)
            bucket["statuses"].add(str(item.get("status", "M") or "M")[:1])
            bucket["changed_lines"] += int(item.get("added", 0) or 0) + int(item.get("deleted", 0) or 0)

    for cid, info in by_cp.items():
        cp = info["entry"]
        files = info["files"]
        first_file = files[0]
        changed_lines = info["changed_lines"]
        max_lines = int(cp.get("max_changed_lines") or 150)

        if changed_lines > max_lines:
            findings.append(
                {
                    "rule_id": "CRITICAL-PATH-MAX-LINES",
                    "critical_id": cid,
                    "file_path": first_file,
                    "changed_lines": changed_lines,
                    "max_changed_lines": max_lines,
                    "files": files,
                    "message": (
                        f"[Oversized critical-path diff] Critical path `{cid}` changed {changed_lines} lines "
                        f"(exceeds limit of {max_lines} lines across {len(files)} files)"
                    ),
                    "fix_suggestion": "Split critical-path changes into smaller atomic commits (separate refactors from behavior changes) for easier review and rollback.",
                }
            )

        statuses: Set[str] = info["statuses"]
        if "R" in statuses and ("M" in statuses or "A" in statuses):
            findings.append(
                {
                    "rule_id": "CRITICAL-PATH-MIXED-REFACTOR",
                    "critical_id": cid,
                    "file_path": first_file,
                    "files": files,
                    "message": (
                        f"[Mixed critical-path commit] Critical path `{cid}` combines file renames (R) with logic edits (M/A) in one change"
                    ),
                    "fix_suggestion": "Commit pure renames/formatting separately before applying business logic changes to keep diffs reviewable.",
                }
            )

    return findings


def check_staged_critical_paths(repo_path: str) -> List[Violation]:
    """Inspect git staged diff against critical-paths.json and return advisory WARN Violations (B2)."""
    if not repo_path or not is_git_repo(repo_path):
        return []
    if not load_critical_paths(repo_path):
        return []

    try:
        ns_res = run_git(repo_path, ["diff", "--cached", "--name-status"])
        num_res = run_git(repo_path, ["diff", "--cached", "--numstat"])
    except OSError as exc:
        return fail_open("critical_paths.check_staged", exc, default=[])

    if ns_res.returncode != 0:
        return []

    status_map: Dict[str, str] = {}
    for line in ns_res.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        st = parts[0].strip()
        path = parts[2].strip() if st.startswith("R") and len(parts) >= 3 else parts[1].strip()
        status_map[path] = st

    stats: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for line in num_res.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        added = int(parts[0]) if parts[0].isdigit() else 0
        deleted = int(parts[1]) if parts[1].isdigit() else 0
        path = parts[-1].strip()
        seen.add(path)
        stats.append(
            {
                "path": path,
                "status": status_map.get(path, "M"),
                "added": added,
                "deleted": deleted,
            }
        )
    for path, st in status_map.items():
        if path not in seen:
            stats.append({"path": path, "status": st, "added": 0, "deleted": 0})

    findings = evaluate_diff_critical_paths(repo_path, stats)
    return [
        Violation(
            rule_id=f["rule_id"],
            file_path=f["file_path"],
            line_no=1,
            line_content=f"critical-path:{f['critical_id']}",
            message=f["message"],
            fix_suggestion=f["fix_suggestion"],
            severity="WARN",
            pack="core",
            strict_upgrade=False,
        )
        for f in findings
    ]


def verify_critical_paths_receipt(
    repo_path: str,
    changed_files: List[str],
    receipt: Optional[Dict[str, Any]],
) -> Tuple[bool, List[str]]:
    """
    Verify that when pushed commits touch a critical path requiring tests,
    the agent-verify receipt actually executed at least one matching test (B3).
    """
    entries = load_critical_paths(repo_path)
    if not entries or not changed_files:
        return True, []

    touched_cps: Dict[str, Dict[str, Any]] = {}
    for rel_p in changed_files:
        for cp in match_critical_paths(rel_p, repo_path, entries=entries):
            cid = str(cp.get("id", "critical"))
            touched_cps[cid] = cp

    if not touched_cps:
        return True, []

    data = receipt or {}
    mode = str(data.get("mode", "") or "")
    ran_tests = bool(data.get("ran_tests", mode in ("full", "changed-tests") and bool(data.get("test_classes"))))
    executed_files = [str(p) for p in (data.get("executed_test_files") or []) if str(p).strip()]
    executed_classes = [str(c) for c in (data.get("test_classes") or []) if str(c).strip()]

    failures: List[str] = []
    for cid, cp in touched_cps.items():
        reqs = [str(r) for r in (cp.get("require") or [])]
        test_globs = [str(t) for t in (cp.get("tests") or []) if str(t).strip()]
        needs_tests = "tests_touched_or_run" in reqs or bool(test_globs)
        if not needs_tests:
            continue

        if mode == "full":
            continue

        if not ran_tests and not executed_files and not executed_classes:
            failures.append(
                t(
                    "hygiene.critical_paths.receipt_no_tests",
                    "Critical path `{cid}` requires running related tests ({tests}) before push, but the current verify receipt ran no tests (mode={mode}).",
                    cid=cid,
                    tests=", ".join(test_globs) or t("hygiene.critical_paths.any_matching_test", "any matching test"),
                    mode=mode or "missing",
                )
            )
            continue

        if test_globs:
            matched_test = False
            for tf in executed_files:
                if any(glob_match_path(tf, pat) for pat in test_globs):
                    matched_test = True
                    break
            if not matched_test:
                for tc in executed_classes:
                    cand = tc if tc.endswith(".java") else f"{tc}.java"
                    if any(glob_match_path(cand, pat) for pat in test_globs):
                        matched_test = True
                        break
            if not matched_test:
                failures.append(
                    t(
                        "hygiene.critical_paths.receipt_missing_match",
                        "Changes to critical path `{cid}` must execute unit tests matching {test_globs}; current receipt ran {executed}.",
                        cid=cid,
                        test_globs=test_globs,
                        executed=executed_classes or executed_files or [t("hygiene.critical_paths.none", "(none)")],
                    )
                )

    return len(failures) == 0, failures

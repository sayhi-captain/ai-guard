# -*- coding: utf-8 -*-
"""
Critical Paths Guardrail (B1, B2, B3)
-------------------------------------
Loads `<repo>/.java-guard/critical-paths.json` (or `critical_paths` in `.java-guard/config.json`)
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
        f"[java-guard 核心链路保护提示 (B1)] 即将修改核心链路文件 `{rel_path}` (命中清单: {ids})，请严格遵守以下不变量:"
    ]
    user_lines = [
        f"> [!IMPORTANT] **核心链路保护触发**: `{rel_path}` (`{ids}`)",
        "",
    ]
    for m in matched:
        cid = str(m.get("id", "critical"))
        owner = str(m.get("owner", "") or "-")
        max_lines = m.get("max_changed_lines")
        invariants = [str(inv) for inv in (m.get("invariants") or []) if str(inv).strip()]
        tests = [str(t) for t in (m.get("tests") or []) if str(t).strip()]
        reqs = [str(r) for r in (m.get("require") or []) if str(r).strip()]

        header = f"- **链路 `{cid}`** (Owner: `{owner}`"
        if max_lines:
            header += f", 单次改动建议 ≤ {max_lines} 行"
        header += ")"
        model_lines.append(header)
        user_lines.append(header)

        for inv in invariants:
            model_lines.append(f"  - 不变量: {inv}")
            user_lines.append(f"  - 不变量: {inv}")
        if tests:
            t_str = ", ".join(f"`{t}`" for t in tests)
            model_lines.append(f"  - 必跑关联测试: {t_str}")
            user_lines.append(f"  - 必跑关联测试: {t_str}")
        if reqs:
            model_lines.append(f"  - 门禁要求: {', '.join(reqs)}")
            user_lines.append(f"  - 门禁要求: `{', '.join(reqs)}`")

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
                        f"【核心链路变更过大】核心链路 `{cid}` 本次改动 {changed_lines} 行 "
                        f"(超过阈值 {max_lines} 行，涉及 {len(files)} 个文件)"
                    ),
                    "fix_suggestion": "建议将核心链路改动拆分为更小的原子提交（重构与行为变更分离），便于评审与回滚。",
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
                        f"【核心链路混杂提交】核心链路 `{cid}` 在同一次变更中同时包含文件重命名 (R) 与逻辑修改 (M/A)"
                    ),
                    "fix_suggestion": "请先单独提交重命名/格式化重构，再提交业务逻辑变更，保持 Diff 清晰可审。",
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
            pack="common",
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
                f"核心链路 `{cid}` 要求推送前执行关联测试 ({', '.join(test_globs) or '任意匹配测试'})，但当前验证凭证未执行任何测试 (mode={mode or 'missing'})。"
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
                    f"核心链路 `{cid}` 改动必须运行匹配 {test_globs} 的单测；当前凭证已执行测试为 {executed_classes or executed_files or ['(无)']}。"
                )

    return len(failures) == 0, failures

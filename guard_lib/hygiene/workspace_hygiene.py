# -*- coding: utf-8 -*-
"""
Workspace Hygiene Auditor (`guard-hygiene workspace`)
-----------------------------------------------------
Detects workspace entropy that builds up during multi-agent / multi-worktree sessions:
1. Linked git worktrees that are prunable, already merged into HEAD, or stale (>= N days)
2. Stray intermediate artifacts (`*.orig`, `*.rej`, `*.hprof`, `hs_err_pid*.log`,
   unignored `__pycache__` / `*.pyc` / `target` / `build` / `dist`) and `.gitignore` gaps
3. Orphan / stale branch ledger entries
4. Registered local test processes that are dead or stale relative to current code
"""

import os
import time
from typing import Any, Dict, List, Set

from guard_lib.core.git_utils import git_last_commit_ts, is_git_repo, run_git
from guard_lib.core.i18n import t
from guard_lib.hygiene.branch_ledger import list_branches
from guard_lib.hygiene.process_ledger import check_processes

_ALWAYS_STRAY_SUFFIXES = (".orig", ".rej", ".hprof", ".heapdump", "~")
_UNIGNORED_STRAY_SUFFIXES = (".pyc", ".pyo")
_STRAY_PREFIXES = ("hs_err_pid",)
_STRAY_DIR_NAMES = ("__pycache__",)
_BUILD_DIR_NAMES = ("target", "build", "dist", "out")
_SKIP_WALK_DIRS = {".git", "node_modules", ".venv", "venv", ".idea", ".gradle"}


def _parse_worktrees(repo_path: str, stale_days: int) -> List[Dict[str, Any]]:
    if not is_git_repo(repo_path):
        return []
    res = run_git(repo_path, ["worktree", "list", "--porcelain"])
    if res.returncode != 0:
        return []

    merged_res = run_git(repo_path, ["branch", "--merged", "HEAD"])
    merged_branches: Set[str] = {
        ln.lstrip("*+ ").strip()
        for ln in merged_res.stdout.splitlines()
        if ln.strip() and not ln.strip().startswith("(")
    }

    blocks: List[Dict[str, Any]] = []
    cur: Dict[str, Any] = {}
    for line in res.stdout.splitlines() + [""]:
        if not line.strip():
            if cur.get("path"):
                blocks.append(cur)
            cur = {}
            continue
        parts = line.split(" ", 1)
        key = parts[0]
        val = parts[1].strip() if len(parts) > 1 else True
        if key == "worktree":
            cur["path"] = val
        elif key == "branch":
            cur["branch"] = val[len("refs/heads/"):] if str(val).startswith("refs/heads/") else str(val)
        elif key == "HEAD":
            cur["head"] = str(val)
        elif key == "prunable":
            cur["prunable"] = True
        elif key == "locked":
            cur["locked"] = True

    now = time.time()
    findings: List[Dict[str, Any]] = []
    # First entry in `git worktree list` is always the main worktree; inspect linked ones
    for wt in blocks[1:]:
        wt_path = str(wt.get("path", ""))
        wt_branch = str(wt.get("branch", ""))
        exists = os.path.isdir(wt_path)
        prunable = bool(wt.get("prunable")) or not exists
        merged = bool(wt_branch and wt_branch in merged_branches)
        clean = True
        age_days = 0
        if exists:
            st = run_git(wt_path, ["status", "--porcelain"])
            clean = st.returncode == 0 and not st.stdout.strip()
            last_ts = git_last_commit_ts(wt_path)
            if last_ts > 0:
                age_days = int((now - last_ts) / 86400)

        reasons: List[str] = []
        if prunable:
            reasons.append(
                t(
                    "hygiene.workspace_hygiene.wt_prunable",
                    "Missing directory / prunable (git worktree prune)",
                )
            )
        if merged:
            reasons.append(
                t(
                    "hygiene.workspace_hygiene.wt_merged",
                    "Branch already merged into HEAD",
                )
            )
        if age_days >= stale_days:
            reasons.append(
                t(
                    "hygiene.workspace_hygiene.wt_stale",
                    "No new commits for {age_days} days",
                    age_days=age_days,
                )
            )

        findings.append(
            {
                "path": wt_path,
                "branch": wt_branch or "(detached)",
                "exists": exists,
                "prunable": prunable,
                "merged": merged,
                "clean": clean,
                "age_days": age_days,
                "needs_cleanup": bool(reasons),
                "reasons": reasons,
            }
        )
    return findings


def _scan_stray_artifacts(repo_path: str) -> Dict[str, Any]:
    """Detect stray temp/build artifacts and missing .gitignore rules."""
    abs_repo = os.path.abspath(repo_path)
    is_git = is_git_repo(abs_repo)

    # Check git-untracked & unignored files first if git repo
    untracked: List[str] = []
    if is_git:
        r = run_git(abs_repo, ["ls-files", "--others", "--exclude-standard"])
        if r.returncode == 0:
            untracked = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]

    stray_files: List[Dict[str, str]] = []
    stray_dirs: List[str] = []
    gitignore_gaps: Set[str] = set()

    for dp, dirnames, filenames in os.walk(abs_repo):
        rel_dir = os.path.relpath(dp, abs_repo).replace("\\", "/")
        if rel_dir == ".":
            rel_dir = ""

        kept_dirs: List[str] = []
        for dn in sorted(dirnames):
            if dn in _SKIP_WALK_DIRS:
                continue
            rel_sub = f"{rel_dir}/{dn}" if rel_dir else dn
            if dn in _STRAY_DIR_NAMES:
                has_unignored = (not is_git) or any(u.startswith(rel_sub + "/") for u in untracked)
                if has_unignored:
                    stray_dirs.append(rel_sub)
                    if is_git:
                        gitignore_gaps.add("__pycache__/")
                continue
            if dn in _BUILD_DIR_NAMES:
                if is_git and any(u.startswith(rel_sub + "/") for u in untracked):
                    stray_dirs.append(rel_sub)
                    gitignore_gaps.add(f"{dn}/")
                continue
            kept_dirs.append(dn)
        dirnames[:] = kept_dirs

        for fn in sorted(filenames):
            rel_f = f"{rel_dir}/{fn}" if rel_dir else fn
            if fn.endswith(_ALWAYS_STRAY_SUFFIXES) or fn.startswith(_STRAY_PREFIXES):
                stray_files.append({"path": rel_f, "kind": "stray_artifact"})
                if is_git and fn.endswith(".orig") and rel_f in untracked:
                    gitignore_gaps.add("*.orig")
            elif fn.endswith(_UNIGNORED_STRAY_SUFFIXES):
                if (not is_git) or (rel_f in untracked):
                    stray_files.append({"path": rel_f, "kind": "stray_artifact"})
                    if is_git:
                        gitignore_gaps.add("*.pyc")

    return {
        "stray_dirs": sorted(set(stray_dirs))[:30],
        "stray_files": stray_files[:30],
        "gitignore_gaps": sorted(gitignore_gaps),
    }


def scan_workspace(repo_path: str, stale_worktree_days: int = 14) -> Dict[str, Any]:
    """Run workspace hygiene audit covering worktrees, stray artifacts, branch ledger, and processes."""
    abs_repo = os.path.abspath(repo_path)
    worktrees = _parse_worktrees(abs_repo, stale_days=stale_worktree_days)
    artifacts = _scan_stray_artifacts(abs_repo)
    branches = list_branches(abs_repo, include_closed=False)
    processes = check_processes(abs_repo)

    cleanup_worktrees = [w for w in worktrees if w["needs_cleanup"]]
    stale_branch_entries = [e for e in branches["entries"] if e.get("stale_entry")]

    issue_count = (
        len(cleanup_worktrees)
        + len(artifacts["stray_dirs"])
        + len(artifacts["stray_files"])
        + len(artifacts["gitignore_gaps"])
        + len(stale_branch_entries)
        + processes["dead_count"]
        + processes["stale_count"]
    )

    return {
        "repo_path": abs_repo,
        "worktrees": worktrees,
        "cleanup_worktrees": cleanup_worktrees,
        "stray_dirs": artifacts["stray_dirs"],
        "stray_files": artifacts["stray_files"],
        "gitignore_gaps": artifacts["gitignore_gaps"],
        "branch_ledger": {
            "active_count": len(branches["entries"]),
            "stale_entries": stale_branch_entries,
            "untracked_local_branches": branches["untracked_local_branches"],
        },
        "processes": processes,
        "issue_count": issue_count,
    }

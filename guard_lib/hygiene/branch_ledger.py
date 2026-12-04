# -*- coding: utf-8 -*-
"""
Branch Ledger (LSN-008 & Orphan Branch Prevention)
--------------------------------------------------
Tracks branch intent, parent branch, and exact base SHA inside
`<git-common-dir>/ai-guard/branch_ledger.json` (shared across all worktrees).

- `post-checkout` automatically registers newly checked-out feature/fix branches
- `post-merge` automatically closes active ledger entries merged into HEAD
- `guard-release check` validates branch baseline against allowed parent branches
  (e.g. `tcsprod`, `sigprod`, `main`, `master`, `develop`)
"""

import datetime
import os
import re
from typing import Any, Dict, List, Optional, Set

from guard_lib.core.config import load_repo_config
from guard_lib.core.git_utils import is_git_repo, run_git
from guard_lib.core.i18n import t
from guard_lib.core.state_store import guard_state_dir, read_json, update_json

_LEDGER_FILENAME = "branch_ledger.json"
DEFAULT_BASELINE_BRANCHES: List[str] = ["tcsprod", "sigprod", "main", "master", "develop"]
_DISALLOWED_PARENT_RE = re.compile(r"^(?:origin/)?release[/\-]", re.IGNORECASE)


def _ledger_path(repo_path: str) -> str:
    return os.path.join(guard_state_dir(repo_path), _LEDGER_FILENAME)


def _now_str() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _current_branch(repo_path: str) -> str:
    r = run_git(repo_path, ["rev-parse", "--abbrev-ref", "HEAD"])
    return r.stdout.strip() if r.returncode == 0 else ""


def _head_sha(repo_path: str, ref: str = "HEAD") -> str:
    r = run_git(repo_path, ["rev-parse", "-q", "--verify", ref])
    return r.stdout.strip() if r.returncode == 0 else ""


def _local_branches(repo_path: str) -> Set[str]:
    r = run_git(repo_path, ["for-each-ref", "--format=%(refname:short)", "refs/heads"])
    if r.returncode != 0:
        return set()
    return {ln.strip() for ln in r.stdout.splitlines() if ln.strip()}


def _infer_parent_from_reflog(repo_path: str, current_branch: str) -> str:
    """Infer parent branch from `git reflog` checkout message (`moving from <prev> to <cur>`)."""
    r = run_git(repo_path, ["reflog", "-1", "--format=%gs"])
    if r.returncode != 0:
        return ""
    m = re.match(r"checkout:\s+moving\s+from\s+(\S+)\s+to\s+(\S+)", r.stdout.strip())
    if m and m.group(1) != current_branch:
        return m.group(1)
    return ""


def get_allowed_parents(repo_path: str) -> List[str]:
    cfg = load_repo_config(repo_path)
    bl_cfg = cfg.get("branch_ledger") or {}
    rel_cfg = cfg.get("release") or {}
    configured = bl_cfg.get("allowed_parents") or rel_cfg.get("allowed_base_branches")
    if isinstance(configured, list) and configured:
        return [str(b).strip() for b in configured if str(b).strip()]
    return list(DEFAULT_BASELINE_BRANCHES)


def register_branch(
    repo_path: str,
    branch: Optional[str] = None,
    parent: str = "",
    base_sha: str = "",
    intent: str = "",
    auto_from_hook: bool = False,
) -> Optional[Dict[str, Any]]:
    """Register or update a branch entry in the repository ledger."""
    abs_repo = os.path.abspath(repo_path)
    if not is_git_repo(abs_repo):
        return None

    br = (branch or _current_branch(abs_repo)).strip()
    if not br or br == "HEAD":
        return None

    allowed = set(get_allowed_parents(abs_repo))
    if auto_from_hook and br in allowed:
        return None

    resolved_parent = parent.strip() or _infer_parent_from_reflog(abs_repo, br)
    resolved_sha = base_sha.strip() or _head_sha(abs_repo, "HEAD")
    now = _now_str()
    saved: Dict[str, Any] = {}

    def mutate(state: Dict[str, Any]) -> Dict[str, Any]:
        branches = state.setdefault("branches", {})
        existing = branches.get(br)
        if isinstance(existing, dict) and auto_from_hook and existing.get("status") == "active":
            # Keep original parent/base_sha/intent when switching back to an already-tracked branch
            existing["updated_at"] = now
            saved.update(existing)
            return state

        entry = {
            "branch": br,
            "parent": resolved_parent or (existing.get("parent", "") if isinstance(existing, dict) else ""),
            "base_sha": resolved_sha or (existing.get("base_sha", "") if isinstance(existing, dict) else ""),
            "intent": intent.strip() or (existing.get("intent", "") if isinstance(existing, dict) else ""),
            "status": "active",
            "created_at": existing.get("created_at", now) if isinstance(existing, dict) else now,
            "updated_at": now,
            "closed_at": "",
            "merged_into": "",
        }
        branches[br] = entry
        saved.update(entry)
        return state

    update_json(_ledger_path(abs_repo), {"branches": {}}, mutate)
    return saved


def handle_post_checkout_hook(
    repo_path: str, prev_head: str, new_head: str, is_branch_checkout: str
) -> Optional[Dict[str, Any]]:
    """Called by `hooks/post-checkout`; only tracks branch checkouts (`is_branch_checkout == '1'`)."""
    if str(is_branch_checkout).strip() != "1":
        return None
    abs_repo = os.path.abspath(repo_path)
    if not is_git_repo(abs_repo):
        return None
    br = _current_branch(abs_repo)
    if not br or br == "HEAD":
        return None
    parent = _infer_parent_from_reflog(abs_repo, br)
    base_sha = new_head.strip() if new_head and not set(new_head.strip()) <= {"0"} else prev_head.strip()
    return register_branch(
        abs_repo,
        branch=br,
        parent=parent,
        base_sha=base_sha,
        auto_from_hook=True,
    )


def close_branch(
    repo_path: str, branch: Optional[str] = None, merged_into: str = ""
) -> Optional[Dict[str, Any]]:
    """Mark a branch entry as closed in the ledger."""
    abs_repo = os.path.abspath(repo_path)
    if not is_git_repo(abs_repo):
        return None
    br = (branch or _current_branch(abs_repo)).strip()
    if not br:
        return None

    now = _now_str()
    closed_entry: Dict[str, Any] = {}

    def mutate(state: Dict[str, Any]) -> Dict[str, Any]:
        branches = state.setdefault("branches", {})
        existing = branches.get(br)
        if not isinstance(existing, dict):
            existing = {
                "branch": br,
                "parent": "",
                "base_sha": _head_sha(abs_repo, br),
                "intent": "",
                "created_at": now,
            }
        existing["status"] = "closed"
        existing["closed_at"] = now
        existing["updated_at"] = now
        if merged_into:
            existing["merged_into"] = merged_into.strip()
        branches[br] = existing
        closed_entry.update(existing)
        return state

    update_json(_ledger_path(abs_repo), {"branches": {}}, mutate)
    return closed_entry


def close_merged_branches(repo_path: str, current_branch: str = "") -> List[str]:
    """Close any active ledger branch now merged into HEAD (called by `hooks/post-merge`)."""
    abs_repo = os.path.abspath(repo_path)
    if not is_git_repo(abs_repo):
        return []
    target = (current_branch or _current_branch(abs_repo)).strip()
    merged_res = run_git(abs_repo, ["branch", "--merged", "HEAD"])
    if merged_res.returncode != 0:
        return []

    merged_names: Set[str] = set()
    for ln in merged_res.stdout.splitlines():
        name = ln.lstrip("*+ ").strip()
        if name and name != target and not name.startswith("("):
            merged_names.add(name)

    if not merged_names:
        return []

    allowed = set(get_allowed_parents(abs_repo))
    closed_names: List[str] = []
    now = _now_str()

    def mutate(state: Dict[str, Any]) -> Dict[str, Any]:
        branches = state.setdefault("branches", {})
        for name in sorted(merged_names):
            if name in allowed:
                continue
            entry = branches.get(name)
            if isinstance(entry, dict) and entry.get("status") == "active":
                entry["status"] = "closed"
                entry["closed_at"] = now
                entry["updated_at"] = now
                entry["merged_into"] = target or "HEAD"
                closed_names.append(name)
        return state

    update_json(_ledger_path(abs_repo), {"branches": {}}, mutate)
    return closed_names


def list_branches(repo_path: str, include_closed: bool = False) -> Dict[str, Any]:
    """Return tracked ledger entries plus unregistered orphan local branches."""
    abs_repo = os.path.abspath(repo_path)
    state = read_json(_ledger_path(abs_repo), {"branches": {}}) if is_git_repo(abs_repo) else {"branches": {}}
    raw_branches = state.get("branches") or {}
    local = _local_branches(abs_repo) if is_git_repo(abs_repo) else set()
    allowed = set(get_allowed_parents(abs_repo))

    entries: List[Dict[str, Any]] = []
    for name in sorted(raw_branches):
        item = raw_branches[name]
        if not isinstance(item, dict):
            continue
        if not include_closed and item.get("status") == "closed":
            continue
        enriched = dict(item)
        enriched["exists_in_git"] = name in local
        enriched["stale_entry"] = item.get("status") == "active" and name not in local
        entries.append(enriched)

    untracked_local = sorted(
        b for b in local if b not in raw_branches and b not in allowed
    )
    return {
        "repo_path": abs_repo,
        "current_branch": _current_branch(abs_repo) if is_git_repo(abs_repo) else "",
        "entries": entries,
        "untracked_local_branches": untracked_local,
    }


def check_branch_baseline(
    repo_path: str,
    branch: Optional[str] = None,
    allowed_parents: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Validate current branch against ledger registration and allowed baseline parents."""
    abs_repo = os.path.abspath(repo_path)
    if not is_git_repo(abs_repo):
        return {
            "ok": True,
            "status": "SKIP",
            "branch": "",
            "detail": t(
                "hygiene.branch_ledger.not_git_repo",
                "Not a Git repository; skipped branch baseline check.",
            ),
        }

    br = (branch or _current_branch(abs_repo)).strip()
    allowed = allowed_parents if allowed_parents is not None else get_allowed_parents(abs_repo)
    allowed_set = set(allowed)

    if not br or br == "HEAD":
        return {
            "ok": True,
            "status": "SKIP",
            "branch": br,
            "detail": t(
                "hygiene.branch_ledger.detached_head",
                "Currently in detached HEAD state; skipped branch baseline check.",
            ),
        }

    if br in allowed_set:
        return {
            "ok": True,
            "status": "PASS",
            "branch": br,
            "detail": t(
                "hygiene.branch_ledger.on_baseline",
                "Currently on controlled baseline branch `{branch}`.",
                branch=br,
            ),
        }

    state = read_json(_ledger_path(abs_repo), {"branches": {}})
    entry = (state.get("branches") or {}).get(br)
    if not isinstance(entry, dict):
        return {
            "ok": False,
            "registered": False,
            "status": "WARN",
            "branch": br,
            "allowed_parents": allowed,
            "detail": t(
                "hygiene.branch_ledger.unregistered",
                "Branch `{branch}` is not registered in the branch ledger; run `guard-ledger branch register --intent \"...\" --parent <parent>` to record intent and parent.",
                branch=br,
            ),
        }

    parent = str(entry.get("parent") or "").strip()
    base_sha = str(entry.get("base_sha") or "").strip()
    intent = str(entry.get("intent") or "").strip()

    if parent and _DISALLOWED_PARENT_RE.match(parent):
        return {
            "ok": False,
            "registered": True,
            "disallowed_parent": True,
            "status": "FAIL",
            "branch": br,
            "parent": parent,
            "base_sha": base_sha,
            "allowed_parents": allowed,
            "detail": t(
                "hygiene.branch_ledger.disallowed_release_parent",
                "[LSN-008 branch baseline alert] Branch `{branch}` was cut from release branch `{parent}` (branching feature/fix branches from release/* is forbidden); recreate from {allowed}.",
                branch=br,
                parent=parent,
                allowed=", ".join(allowed),
            ),
        }

    parent_short = parent[len("origin/"):] if parent.startswith("origin/") else parent
    parent_ok = bool(parent_short and parent_short in allowed_set)
    if not parent_ok and base_sha:
        # Fallback: verify whether base_sha is an ancestor of any allowed baseline ref present locally
        for cand in allowed:
            for ref in (cand, f"origin/{cand}"):
                chk = run_git(abs_repo, ["merge-base", "--is-ancestor", base_sha, ref])
                if chk.returncode == 0:
                    parent_ok = True
                    break
            if parent_ok:
                break

    if not parent_ok and parent:
        return {
            "ok": False,
            "registered": True,
            "disallowed_parent": True,
            "status": "WARN",
            "branch": br,
            "parent": parent,
            "base_sha": base_sha,
            "allowed_parents": allowed,
            "detail": t(
                "hygiene.branch_ledger.parent_not_allowed",
                "Branch `{branch}` recorded parent `{parent}`, which is not in the allowed baseline list ({allowed}); verify baseline.",
                branch=br,
                parent=parent,
                allowed=", ".join(allowed),
            ),
        }

    intent_note = (
        t("hygiene.branch_ledger.intent_filled", ", intent: {intent}", intent=intent)
        if intent
        else t("hygiene.branch_ledger.intent_missing", " (intent not set)")
    )
    return {
        "ok": True,
        "registered": True,
        "status": "PASS",
        "branch": br,
        "parent": parent or "(verified by ancestor)",
        "base_sha": base_sha,
        "intent": intent,
        "detail": t(
            "hygiene.branch_ledger.registered_ok",
            "Branch `{branch}` is registered (parent `{parent}`, base `{base_sha}`{intent_note}).",
            branch=br,
            parent=parent or "-",
            base_sha=base_sha[:8] or "-",
            intent_note=intent_note,
        ),
    }

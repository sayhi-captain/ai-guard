# -*- coding: utf-8 -*-
"""Shared on-disk state helpers for per-repo ledgers (branch ledger, verify breaker, frozen paths).

State lives in `<git-common-dir>/ai-guard/` so every linked worktree of one repository
shares the same ledger; non-git directories fall back to `<dir>/.ai-guard/state/`.
"""

import json
import os
from typing import Any, Callable, Optional

try:
    import fcntl
    HAS_FCNTL = True
except ImportError:
    HAS_FCNTL = False

from guard_lib.core.git_utils import get_git_context, is_git_repo, run_git
from guard_lib.core.safe_mode import fail_open


def resolve_branch(repo_path: str, branch: Optional[str] = None) -> str:
    """Resolve explicit branch name or fall back to current git branch."""
    if branch and branch.strip():
        return branch.strip()
    ctx = get_git_context(repo_path)
    return ctx.get("branch") or "unknown"


def guard_state_dir(repo_path: str) -> str:
    """Return (and create) the shared state directory for repo_path."""
    abs_repo = os.path.abspath(repo_path)
    base = os.path.join(abs_repo, ".ai-guard", "state")
    if is_git_repo(abs_repo):
        res = run_git(abs_repo, ["rev-parse", "--git-common-dir"])
        common = res.stdout.strip()
        if res.returncode == 0 and common:
            if not os.path.isabs(common):
                common = os.path.join(abs_repo, common)
            base = os.path.join(os.path.normpath(common), "ai-guard")
    os.makedirs(base, exist_ok=True)
    return base


def read_json(path: str, default: Any) -> Any:
    if not os.path.isfile(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as fp:
            return json.load(fp)
    except (OSError, ValueError) as exc:
        return fail_open(f"state_store.read_json:{os.path.basename(path)}", exc, default=default)


def update_json(path: str, default: Any, mutate: Callable[[Any], Any]) -> Any:
    """Read-modify-write `path` atomically under an advisory lock; returns the mutated state."""
    lock_path = path + ".lock"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(lock_path, "a", encoding="utf-8") as lock_fp:
        if HAS_FCNTL:
            fcntl.flock(lock_fp.fileno(), fcntl.LOCK_EX)
        try:
            state = mutate(read_json(path, default))
            tmp_path = f"{path}.tmp.{os.getpid()}"
            with open(tmp_path, "w", encoding="utf-8") as fp:
                json.dump(state, fp, ensure_ascii=False, indent=2, sort_keys=True)
            os.replace(tmp_path, path)
            return state
        finally:
            if HAS_FCNTL:
                fcntl.flock(lock_fp.fileno(), fcntl.LOCK_UN)

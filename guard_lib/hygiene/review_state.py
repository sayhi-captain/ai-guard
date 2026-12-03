# -*- coding: utf-8 -*-
"""
Review Convergence State Tracker
--------------------------------
Prevents infinite Agent-Author <-> Agent-Reviewer ping-pong loops by tracking
per-branch review rounds, reviewed HEAD/tree baselines (for incremental re-review),
and previously seen finding fingerprints.

State is stored in `<git-common-dir>/ai-guard/review_state.json` via `state_store`.
"""

import datetime
import hashlib
import os
from typing import Any, Dict, Optional, Sequence

from guard_lib.core.config import load_repo_config
from guard_lib.core.git_utils import is_git_repo, run_git
from guard_lib.core.state_store import guard_state_dir, read_json, resolve_branch, update_json

_STATE_FILENAME = "review_state.json"
_MAX_STORED_FINGERPRINTS = 200


def _state_path(repo_path: str) -> str:
    return os.path.join(guard_state_dir(repo_path), _STATE_FILENAME)


def compute_diff_fingerprint(repo_path: str, staged: bool = False) -> Dict[str, str]:
    """Return current HEAD SHA and a compact hash of the active diff for idempotency."""
    abs_repo = os.path.abspath(repo_path)
    if not is_git_repo(abs_repo):
        return {"head_sha": "", "diff_hash": ""}
    head_res = run_git(abs_repo, ["rev-parse", "-q", "--verify", "HEAD"])
    head_sha = head_res.stdout.strip() if head_res.returncode == 0 else ""

    if staged:
        diff_res = run_git(abs_repo, ["diff", "--cached", "--no-color"])
    elif head_sha:
        diff_res = run_git(abs_repo, ["diff", "HEAD", "--no-color"])
    else:
        diff_res = run_git(abs_repo, ["diff", "--cached", "--no-color"])
    digest = hashlib.sha256(diff_res.stdout.encode("utf-8", errors="ignore")).hexdigest()[:16]
    return {"head_sha": head_sha, "diff_hash": digest}


def get_review_state(repo_path: str, branch: Optional[str] = None) -> Dict[str, Any]:
    """Read current branch review convergence state without mutating disk."""
    abs_repo = os.path.abspath(repo_path)
    cfg = load_repo_config(abs_repo)
    max_rounds = int(cfg.get("thresholds", {}).get("review_max_rounds", 3) or 3)
    br = resolve_branch(abs_repo, branch)
    state = read_json(_state_path(abs_repo), {"branches": {}})
    entry = (state.get("branches") or {}).get(br)
    if not isinstance(entry, dict):
        return {
            "branch": br,
            "round": 0,
            "max_rounds": max_rounds,
            "limit_reached": False,
            "converged": False,
            "last_reviewed_sha": "",
            "last_diff_hash": "",
            "seen_fingerprints": [],
            "repeated_fingerprints": [],
            "updated_at": "",
        }
    out = dict(entry)
    out["max_rounds"] = max_rounds
    out["limit_reached"] = (
        int(out.get("round", 0) or 0) >= max_rounds and not bool(out.get("converged", False))
    )
    return out


def record_review_round(
    repo_path: str,
    important_fingerprints: Sequence[str],
    all_fingerprints: Sequence[str],
    head_sha: str = "",
    diff_hash: str = "",
    branch: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Record a review pass for the branch.
    - Idempotent when `(head_sha, diff_hash)` is unchanged from the previous round.
    - Resets round counter when a previous cycle already converged and a new diff starts.
    - Tracks repeated finding fingerprints across rounds and flags convergence limit.
    """
    abs_repo = os.path.abspath(repo_path)
    cfg = load_repo_config(abs_repo)
    max_rounds = int(cfg.get("thresholds", {}).get("review_max_rounds", 3) or 3)
    br = resolve_branch(abs_repo, branch)
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    imp_set = sorted({fp for fp in important_fingerprints if fp})
    all_set = sorted({fp for fp in all_fingerprints if fp})
    result_holder: Dict[str, Any] = {}

    def mutate(state: Dict[str, Any]) -> Dict[str, Any]:
        branches = state.setdefault("branches", {})
        prev = branches.get(br) if isinstance(branches.get(br), dict) else {}
        prev_round = int(prev.get("round", 0) or 0)
        prev_converged = bool(prev.get("converged", False))
        prev_seen = set(prev.get("seen_fingerprints") or [])
        same_snapshot = bool(
            prev_round > 0
            and head_sha == prev.get("last_reviewed_sha", "")
            and diff_hash == prev.get("last_diff_hash", "")
        )

        if same_snapshot:
            cur_round = prev_round
            repeated = sorted(set(prev.get("repeated_fingerprints") or []))
            merged_seen = sorted(prev_seen | set(all_set))[:_MAX_STORED_FINGERPRINTS]
        elif prev_converged:
            cur_round = 1
            repeated = []
            merged_seen = all_set[:_MAX_STORED_FINGERPRINTS]
        else:
            cur_round = prev_round + 1
            repeated = sorted(set(all_set) & prev_seen) if prev_round > 0 else []
            merged_seen = sorted(prev_seen | set(all_set))[:_MAX_STORED_FINGERPRINTS]

        converged = len(imp_set) == 0
        limit_reached = (not converged) and cur_round >= max_rounds
        entry = {
            "branch": br,
            "round": cur_round,
            "max_rounds": max_rounds,
            "limit_reached": limit_reached,
            "converged": converged,
            "important_count": len(imp_set),
            "total_findings": len(all_set),
            "last_reviewed_sha": head_sha,
            "last_diff_hash": diff_hash,
            "seen_fingerprints": merged_seen,
            "repeated_fingerprints": repeated,
            "updated_at": now_str,
        }
        branches[br] = entry
        result_holder.update(entry)
        return state

    update_json(_state_path(abs_repo), {"branches": {}}, mutate)
    return result_holder


def reset_review_state(repo_path: str, branch: Optional[str] = None) -> Dict[str, Any]:
    """Clear tracked review round state for the given branch."""
    abs_repo = os.path.abspath(repo_path)
    br = resolve_branch(abs_repo, branch)
    cfg = load_repo_config(abs_repo)
    max_rounds = int(cfg.get("thresholds", {}).get("review_max_rounds", 3) or 3)

    def mutate(state: Dict[str, Any]) -> Dict[str, Any]:
        branches = state.setdefault("branches", {})
        branches.pop(br, None)
        return state

    update_json(_state_path(abs_repo), {"branches": {}}, mutate)
    return {
        "branch": br,
        "round": 0,
        "max_rounds": max_rounds,
        "limit_reached": False,
        "converged": False,
        "reset": True,
    }


def resolve_incremental_base(repo_path: str, branch: Optional[str] = None) -> Optional[str]:
    """Return last_reviewed_sha if it is a valid ancestor of current HEAD (for incremental re-review)."""
    abs_repo = os.path.abspath(repo_path)
    if not is_git_repo(abs_repo):
        return None
    st = get_review_state(abs_repo, branch=branch)
    last_sha = str(st.get("last_reviewed_sha") or "").strip()
    if not last_sha or st.get("converged"):
        return None
    # Verify commit still exists and is reachable
    verify = run_git(abs_repo, ["cat-file", "-e", f"{last_sha}^{{commit}}"])
    if verify.returncode != 0:
        return None
    anc = run_git(abs_repo, ["merge-base", "--is-ancestor", last_sha, "HEAD"])
    if anc.returncode != 0:
        return None
    return last_sha

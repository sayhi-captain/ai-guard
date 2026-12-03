# -*- coding: utf-8 -*-
"""
Verify Circuit Breaker
----------------------
Tracks consecutive `agent-verify` failures per branch/changed-file scope.
Once failures reach `thresholds.breaker_max_fails` (default: 2), the breaker trips
and instructs the AI to stop blind edit-retry loops and run
`guard-review packet --mode bug-triage` for independent root-cause & stop-loss triage.
"""

import datetime
import os
from typing import Any, Dict, List, Optional, Tuple

from guard_lib.core.config import load_repo_config
from guard_lib.core.state_store import guard_state_dir, read_json, resolve_branch, update_json

_BREAKER_FILENAME = "verify_breaker.json"


def _breaker_path(repo_path: str) -> str:
    return os.path.join(guard_state_dir(repo_path), _BREAKER_FILENAME)


def _normalize_files(files: Optional[List[str]]) -> List[str]:
    if not files:
        return []
    return sorted({f.strip().replace("\\", "/") for f in files if f and f.strip()})[:30]


def _scopes_overlap(prev_files: List[str], cur_files: List[str]) -> bool:
    if not prev_files or not cur_files:
        return True
    return bool(set(prev_files) & set(cur_files))


def record_verify_result(
    repo_path: str,
    passed: bool,
    mode: str = "",
    files: Optional[List[str]] = None,
    error_summary: str = "",
    branch: Optional[str] = None,
) -> Dict[str, Any]:
    """Record a verify run outcome and return the updated breaker state for the branch."""
    abs_repo = os.path.abspath(repo_path)
    cfg = load_repo_config(abs_repo)
    threshold = int(cfg.get("thresholds", {}).get("breaker_max_fails", 2) or 2)
    br = resolve_branch(abs_repo, branch)
    norm_files = _normalize_files(files)
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    result_holder: Dict[str, Any] = {}

    def mutate(state: Dict[str, Any]) -> Dict[str, Any]:
        branches = state.setdefault("branches", {})
        prev = branches.get(br) or {}
        if passed:
            entry = {
                "branch": br,
                "consecutive_fails": 0,
                "threshold": threshold,
                "tripped": False,
                "files": norm_files,
                "last_mode": mode,
                "last_status": "pass",
                "updated_at": now_str,
                "error_summary": "",
            }
        else:
            prev_fails = int(prev.get("consecutive_fails", 0) or 0)
            prev_files = list(prev.get("files") or [])
            fails = (prev_fails + 1) if _scopes_overlap(prev_files, norm_files) else 1
            entry = {
                "branch": br,
                "consecutive_fails": fails,
                "threshold": threshold,
                "tripped": fails >= threshold,
                "files": norm_files or prev_files,
                "last_mode": mode,
                "last_status": "fail",
                "updated_at": now_str,
                "error_summary": (error_summary or "")[:240],
            }
        branches[br] = entry
        result_holder.update(entry)
        return state

    update_json(_breaker_path(abs_repo), {"branches": {}}, mutate)
    return result_holder


def get_breaker_status(repo_path: str, branch: Optional[str] = None) -> Dict[str, Any]:
    """Read current breaker status for branch without mutating state."""
    abs_repo = os.path.abspath(repo_path)
    cfg = load_repo_config(abs_repo)
    threshold = int(cfg.get("thresholds", {}).get("breaker_max_fails", 2) or 2)
    br = resolve_branch(abs_repo, branch)
    state = read_json(_breaker_path(abs_repo), {"branches": {}})
    entry = (state.get("branches") or {}).get(br)
    if not isinstance(entry, dict):
        return {
            "branch": br,
            "consecutive_fails": 0,
            "threshold": threshold,
            "tripped": False,
            "files": [],
            "last_mode": "",
            "last_status": "none",
            "updated_at": "",
            "error_summary": "",
        }
    out = dict(entry)
    out["threshold"] = threshold
    out["tripped"] = int(out.get("consecutive_fails", 0) or 0) >= threshold
    return out


def reset_breaker(repo_path: str, branch: Optional[str] = None) -> Dict[str, Any]:
    """Reset consecutive failure count for branch (e.g. after root-cause triage or rollback)."""
    return record_verify_result(repo_path, passed=True, mode="manual-reset", branch=branch)


def format_breaker_notice(status: Dict[str, Any]) -> Tuple[str, str]:
    """Return (model_message, user_markdown) when breaker has tripped."""
    br = status.get("branch", "unknown")
    fails = status.get("consecutive_fails", 0)
    threshold = status.get("threshold", 2)
    files = status.get("files") or []
    files_str = ", ".join(f"`{f}`" for f in files[:6]) or "(当前改动范围)"

    model_msg = (
        f"[ai-guard 验证熔断触发] 分支 `{br}` 上 `agent-verify` 已连续失败 {fails} 次"
        f"（阈值 {threshold}，涉及 {files_str}）。禁止继续盲目试错硬改！"
        "请立即停止重复修补，执行 `guard-review packet --mode bug-triage --issue \"...\"` "
        "进行独立根因与置信度评估（<70% 果断止损/回滚重开，并在复盘后执行 `guard-ledger breaker reset` 或通过验证解除熔断）。"
    )
    user_md = (
        f"> [!CAUTION] **验证熔断已触发**（分支 `{br}` 连续失败 **{fails}/{threshold}** 次）\n\n"
        f"- 涉及文件: {files_str}\n"
        "- 建议动作: 停止盲目重试，运行 `guard-review packet --mode bug-triage` 做置信度止损评估。"
    )
    return model_msg, user_md

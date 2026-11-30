# -*- coding: utf-8 -*-
"""Structured audit event logging and manual lesson recording."""

import datetime
import json
import os
import sys
import tempfile
from typing import Any, Dict, List, Optional

try:
    import fcntl
    HAS_FCNTL = True
except ImportError:
    HAS_FCNTL = False

from guard_lib import BASE_DIR
from guard_lib.core.git_utils import get_git_context, is_guard_fixture_path
from guard_lib.core.models import Violation
from guard_lib.core.safe_mode import fail_open

MAX_LOG_SIZE_BYTES = 10 * 1024 * 1024  # 10MB 自动轮转阈值

_OS_TEMP_PREFIXES = (
    "/var/folders/",
    "/private/var/folders/",
)


def classify_audit_source(repo_path: Optional[str] = None, file_path: Optional[str] = None) -> str:
    """
    Classify audit event origin as 'test', 'adhoc', or 'real'.
    Respects JAVA_GUARD_AUDIT_SOURCE env override, detects fixture paths and OS temp dirs.
    """
    env_src = os.environ.get("JAVA_GUARD_AUDIT_SOURCE", "").strip().lower()
    if env_src in ("test", "adhoc", "real"):
        return env_src

    if file_path and is_guard_fixture_path(file_path):
        return "test"

    if repo_path:
        norm = os.path.abspath(repo_path).replace("\\", "/")
        if any(norm.startswith(p) for p in _OS_TEMP_PREFIXES):
            return "test"
        try:
            sys_tmp = os.path.realpath(tempfile.gettempdir()).replace("\\", "/")
            real_repo = os.path.realpath(repo_path).replace("\\", "/")
            if sys_tmp and sys_tmp != "/tmp" and (real_repo == sys_tmp or real_repo.startswith(sys_tmp + "/")):
                return "test"
        except OSError as exc:
            fail_open("audit.classify_source_realpath", exc)

    return "real"


def get_audit_dir() -> str:
    """Resolve current audit directory dynamically from JAVA_GUARD_AUDIT_DIR."""
    return os.environ.get("JAVA_GUARD_AUDIT_DIR") or os.path.join(BASE_DIR, "audit")


def rotate_log_if_needed(log_file: str) -> None:
    """当审计日志文件超过阈值 (10MB) 时，自动安全轮转归档至 audit/archive/ 目录"""
    try:
        if os.path.exists(log_file) and os.path.getsize(log_file) >= MAX_LOG_SIZE_BYTES:
            audit_dir = get_audit_dir()
            archive_dir = os.path.join(audit_dir, "archive")
            os.makedirs(archive_dir, exist_ok=True)
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            base = os.path.basename(log_file)
            prefix, ext = os.path.splitext(base)
            dest = os.path.join(archive_dir, f"{prefix}_{ts}{ext}")
            os.rename(log_file, dest)
    except OSError as exc:
        fail_open("audit.rotate_log", exc)


def _write_jsonl_records(log_file: str, records: List[Dict[str, Any]]) -> None:
    """Append structured records to a JSONL file with advisory file locking."""
    audit_dir = os.path.dirname(log_file)
    os.makedirs(audit_dir, exist_ok=True)
    rotate_log_if_needed(log_file)

    with open(log_file, "a", encoding="utf-8") as fp:
        if HAS_FCNTL:
            try:
                fcntl.flock(fp.fileno(), fcntl.LOCK_EX)
            except (IOError, OSError) as exc:
                fail_open("audit.flock_lock", exc)
        try:
            for record in records:
                fp.write(json.dumps(record, ensure_ascii=False) + "\n")
            fp.flush()
        finally:
            if HAS_FCNTL:
                try:
                    fcntl.flock(fp.fileno(), fcntl.LOCK_UN)
                except (IOError, OSError) as exc:
                    fail_open("audit.flock_unlock", exc)


def log_audit_events(
    event_type: str,
    violations: List[Violation],
    bypass_reason: Optional[str] = None,
    repo_path: Optional[str] = None,
    source: Optional[str] = None,
) -> None:
    """记录结构化审计事件到 audit/ 目录 (带文件锁保护、自动轮转、source 标记与 fixture 污染过滤)"""
    try:
        clean_violations = [v for v in violations if not is_guard_fixture_path(v.file_path)]
        if not clean_violations:
            return

        audit_dir = get_audit_dir()
        ctx = get_git_context(repo_path)
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        filename = "bypasses.jsonl" if event_type == "BYPASS" else "interceptions.jsonl"
        log_file = os.path.join(audit_dir, filename)

        records = []
        for v in clean_violations:
            rec_source = source or classify_audit_source(ctx["repo_path"], v.file_path)
            records.append(
                {
                    "timestamp": now_str,
                    "event_type": event_type,
                    "source": rec_source,
                    "severity": v.severity,
                    "pack": v.pack,
                    "repo_path": ctx["repo_path"],
                    "branch": ctx["branch"],
                    "commit_user": ctx["commit_user"],
                    "rule_id": v.rule_id,
                    "file_path": v.file_path,
                    "line_no": v.line_no,
                    "line_content": v.line_content,
                    "message": v.message,
                    "bypass_reason": bypass_reason,
                }
            )
        _write_jsonl_records(log_file, records)
    except Exception as exc:
        fail_open("audit.log_audit_events", exc)
        print(f"[java-guard] Audit logging warning: {exc}", file=sys.stderr)


def log_agent_hook_event(
    client: str,
    event: str,
    decision: str,
    reason: str,
    target: str = "",
    rule_ids: Optional[List[str]] = None,
    severity: str = "ERROR",
    repo_path: Optional[str] = None,
    duration_ms: Optional[float] = None,
    source: Optional[str] = None,
) -> None:
    """记录 AI Agent 编辑期实时拦截/提醒遥测事件到 audit/agent_hooks.jsonl (含耗时 duration_ms)"""
    try:
        if target and is_guard_fixture_path(target):
            return
        if repo_path and os.path.isdir(repo_path):
            ctx = get_git_context(repo_path)
        else:
            ctx = {
                "repo_path": repo_path or "",
                "branch": "unknown",
                "commit_user": "unknown",
            }
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        rec_source = source or classify_audit_source(ctx.get("repo_path", ""), target)
        record: Dict[str, Any] = {
            "timestamp": now_str,
            "event_type": "AGENT_HOOK",
            "source": rec_source,
            "client": (client or "unknown").strip(),
            "hook_event": (event or "").strip(),
            "decision": (decision or "deny").strip(),
            "severity": (severity or "ERROR").strip(),
            "rule_ids": list(rule_ids or []),
            "target": (target or "")[:240],
            "reason": (reason or "")[:400],
            "repo_path": ctx.get("repo_path", ""),
            "branch": ctx.get("branch", "unknown"),
            "commit_user": ctx.get("commit_user", "unknown"),
        }
        if duration_ms is not None:
            record["duration_ms"] = round(float(duration_ms), 2)
        log_file = os.path.join(get_audit_dir(), "agent_hooks.jsonl")
        _write_jsonl_records(log_file, [record])
    except Exception as exc:
        fail_open("audit.log_agent_hook_event", exc)


def record_manual_lesson(
    tag: str,
    summary: str,
    scope: str = "team",
    repo_path: Optional[str] = None,
) -> Dict[str, Any]:
    """记录人工/Review 发现的高频踩坑事件，用于 >=2 次聚类沉淀"""
    audit_dir = get_audit_dir()
    ctx = get_git_context(repo_path)
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    record = {
        "timestamp": now_str,
        "source": classify_audit_source(ctx["repo_path"]),
        "tag": tag.strip(),
        "summary": summary.strip(),
        "scope": scope.strip(),
        "repo_path": ctx["repo_path"],
        "branch": ctx["branch"],
        "commit_user": ctx["commit_user"],
    }
    log_file = os.path.join(audit_dir, "lessons.jsonl")
    _write_jsonl_records(log_file, [record])
    return record

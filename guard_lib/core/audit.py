# -*- coding: utf-8 -*-
"""Structured audit event logging and manual lesson recording."""

import datetime
import json
import os
import sys
import tempfile
import uuid
from typing import Any, Dict, List, Optional

try:
    import fcntl
    HAS_FCNTL = True
except ImportError:
    HAS_FCNTL = False

from guard_lib import BASE_DIR
from guard_lib.core.git_utils import get_git_context, is_guard_fixture_path, run_git
from guard_lib.core.models import Violation
from guard_lib.core.safe_mode import fail_open

MAX_LOG_SIZE_BYTES = 10 * 1024 * 1024  # 10MB auto-rotation threshold

_OS_TEMP_PREFIXES = (
    "/var/folders/",
    "/private/var/folders/",
)


def classify_audit_source(repo_path: Optional[str] = None, file_path: Optional[str] = None) -> str:
    """
    Classify audit event origin as 'test', 'adhoc', or 'real'.
    Respects AI_GUARD_AUDIT_SOURCE env override, detects fixture paths and OS temp dirs.
    """
    env_src = os.environ.get("AI_GUARD_AUDIT_SOURCE", "").strip().lower()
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
    """Resolve current audit directory dynamically from AI_GUARD_AUDIT_DIR."""
    return os.environ.get("AI_GUARD_AUDIT_DIR") or os.path.join(BASE_DIR, "audit")


def rotate_log_if_needed(log_file: str) -> None:
    """Safely rotate an audit log into audit/archive/ when it reaches the 10MB threshold."""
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
    """Record structured audit events under audit/ with file locking, rotation, source tagging, and fixture filtering."""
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
        print(f"[ai-guard] Audit logging warning: {exc}", file=sys.stderr)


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
    """Record AI agent edit-time hook telemetry (including duration_ms) into audit/agent_hooks.jsonl."""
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


def _resolve_head_commit(repo_path: str) -> str:
    if not repo_path or not os.path.isdir(repo_path):
        return ""
    try:
        r = run_git(repo_path, ["rev-parse", "-q", "--verify", "HEAD"])
        return r.stdout.strip() if r.returncode == 0 else ""
    except OSError as exc:
        return str(fail_open("audit.resolve_head_commit", exc, default=""))


def supersede_lesson(
    target_id_or_tag: str,
    superseded_by: str = "",
    audit_dir: Optional[str] = None,
) -> int:
    """Mark matching active lesson(s) (by id or tag) in lessons.jsonl as superseded; returns updated count."""
    target = (target_id_or_tag or "").strip()
    if not target:
        return 0
    log_file = os.path.join(audit_dir or get_audit_dir(), "lessons.jsonl")
    if not os.path.isfile(log_file):
        return 0

    updated = 0
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(log_file, "r+", encoding="utf-8") as fp:
        if HAS_FCNTL:
            fcntl.flock(fp.fileno(), fcntl.LOCK_EX)
        try:
            lines = fp.read().splitlines()
            new_lines: List[str] = []
            for raw in lines:
                stripped = raw.strip()
                if not stripped:
                    continue
                try:
                    rec = json.loads(stripped)
                except ValueError:
                    new_lines.append(raw)
                    continue
                if (
                    isinstance(rec, dict)
                    and rec.get("status", "active") != "superseded"
                    and (rec.get("id") == target or rec.get("tag") == target)
                ):
                    rec["status"] = "superseded"
                    rec["superseded_by"] = superseded_by.strip() or "manual"
                    rec["superseded_at"] = now_str
                    updated += 1
                new_lines.append(json.dumps(rec, ensure_ascii=False))
            if updated:
                fp.seek(0)
                fp.write("\n".join(new_lines) + "\n")
                fp.truncate()
                fp.flush()
        finally:
            if HAS_FCNTL:
                try:
                    fcntl.flock(fp.fileno(), fcntl.LOCK_UN)
                except (IOError, OSError) as exc:
                    fail_open("audit.supersede_unlock", exc)
    return updated


def record_manual_lesson(
    tag: str,
    summary: str,
    scope: str = "team",
    repo_path: Optional[str] = None,
    applies_to: Optional[List[str]] = None,
    commit: str = "",
    supersedes: str = "",
) -> Dict[str, Any]:
    """Record a manual/review lesson with optional commit/applies_to metadata and automatic superseding."""
    audit_dir = get_audit_dir()
    ctx = get_git_context(repo_path)
    now = datetime.datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    lesson_id = f"LS-{now.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4]}"
    resolved_commit = commit.strip() or _resolve_head_commit(ctx["repo_path"])
    norm_applies = [p.strip() for p in (applies_to or []) if p and p.strip()]

    superseded_count = 0
    if supersedes and supersedes.strip():
        superseded_count = supersede_lesson(
            supersedes.strip(), superseded_by=lesson_id, audit_dir=audit_dir
        )

    record: Dict[str, Any] = {
        "id": lesson_id,
        "timestamp": now_str,
        "source": classify_audit_source(ctx["repo_path"]),
        "tag": tag.strip(),
        "summary": summary.strip(),
        "scope": scope.strip(),
        "status": "active",
        "superseded_by": "",
        "commit": resolved_commit,
        "applies_to": norm_applies,
        "repo_path": ctx["repo_path"],
        "branch": ctx["branch"],
        "commit_user": ctx["commit_user"],
    }
    if supersedes and supersedes.strip():
        record["supersedes"] = supersedes.strip()
        record["superseded_count"] = superseded_count

    log_file = os.path.join(audit_dir, "lessons.jsonl")
    _write_jsonl_records(log_file, [record])
    return record


VALID_FEEDBACK_DISPOSITIONS = ("fixed", "rejected", "intentional", "ignored")


def log_review_run(
    repo_path: str,
    branch: str,
    round_num: int,
    converged: bool,
    important_count: int,
    nit_count: int,
    profile: str = "full",
    incremental: bool = False,
    source: Optional[str] = None,
) -> None:
    """Record a tracked review round in audit/review_runs.jsonl for cycles-to-pass analytics."""
    try:
        ctx = get_git_context(repo_path) if repo_path and os.path.isdir(repo_path) else {
            "repo_path": repo_path or "",
            "branch": branch or "unknown",
            "commit_user": "unknown",
        }
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        rec_source = source or classify_audit_source(ctx.get("repo_path", ""))
        record = {
            "timestamp": now_str,
            "event_type": "REVIEW_RUN",
            "source": rec_source,
            "repo_path": ctx.get("repo_path", ""),
            "branch": branch or ctx.get("branch", "unknown"),
            "commit_user": ctx.get("commit_user", "unknown"),
            "round": int(round_num),
            "converged": bool(converged),
            "important_count": int(important_count),
            "nit_count": int(nit_count),
            "profile": profile or "full",
            "incremental": bool(incremental),
        }
        log_file = os.path.join(get_audit_dir(), "review_runs.jsonl")
        _write_jsonl_records(log_file, [record])
    except Exception as exc:
        fail_open("audit.log_review_run", exc)


def record_review_feedback(
    rule_id: str,
    disposition: str,
    note: str = "",
    file_path: str = "",
    repo_path: Optional[str] = None,
    source: Optional[str] = None,
) -> Dict[str, Any]:
    """Record human disposition (fixed/rejected/intentional/ignored) for a review or rule finding."""
    disp = (disposition or "").strip().lower()
    if disp not in VALID_FEEDBACK_DISPOSITIONS:
        raise ValueError(
            f"Invalid disposition '{disposition}'. Must be one of: {', '.join(VALID_FEEDBACK_DISPOSITIONS)}"
        )
    audit_dir = get_audit_dir()
    ctx = get_git_context(repo_path) if repo_path and os.path.isdir(repo_path) else {
        "repo_path": os.path.abspath(repo_path) if repo_path else os.getcwd(),
        "branch": "unknown",
        "commit_user": "unknown",
    }
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    record = {
        "timestamp": now_str,
        "event_type": "REVIEW_FEEDBACK",
        "source": source or classify_audit_source(ctx.get("repo_path", ""), file_path),
        "rule_id": (rule_id or "").strip(),
        "disposition": disp,
        "note": (note or "").strip()[:300],
        "file_path": (file_path or "").strip()[:240],
        "repo_path": ctx.get("repo_path", ""),
        "branch": ctx.get("branch", "unknown"),
        "commit_user": ctx.get("commit_user", "unknown"),
    }
    log_file = os.path.join(audit_dir, "review_feedback.jsonl")
    _write_jsonl_records(log_file, [record])
    return record


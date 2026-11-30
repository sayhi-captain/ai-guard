# -*- coding: utf-8 -*-
"""Isolated JSONL storage, deduplication, and 90-day retention management for user prompts."""

import datetime
import hashlib
import json
import os
import re
import tempfile
from typing import Any, Dict, List, Optional, Tuple

from guard_lib.core.audit import get_audit_dir
from guard_lib.core.safe_mode import fail_open

DEFAULT_RETENTION_DAYS = 90
DEFAULT_MAX_PROMPT_CHARS = 4000
SUPPORTED_CLIENTS = ("antigravity", "codex")

_TS_FORMAT = "%Y-%m-%d %H:%M:%S"


def get_prompts_dir() -> str:
    """Resolve prompt storage directory (overridable via JAVA_GUARD_PROMPTS_DIR)."""
    override = os.environ.get("JAVA_GUARD_PROMPTS_DIR", "").strip()
    if override:
        return os.path.abspath(override)
    return os.path.join(get_audit_dir(), "prompts")


def get_prompts_file(prompts_dir: Optional[str] = None) -> str:
    return os.path.join(prompts_dir or get_prompts_dir(), "user_prompts.jsonl")


def get_sync_state_file(prompts_dir: Optional[str] = None) -> str:
    return os.path.join(prompts_dir or get_prompts_dir(), "sync_state.json")


def normalize_for_hash(text: str) -> str:
    """Normalize whitespace for stable deduplication hashing."""
    return re.sub(r"\s+", " ", (text or "").strip())


def compute_text_hash(text: str) -> str:
    norm = normalize_for_hash(text)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def make_event_id(client: str, session_id: str, turn_index: int, text_hash: str) -> str:
    raw = f"{client}|{session_id}|{turn_index}|{text_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _ensure_private_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _atomic_write_text(dest_path: str, content: str) -> None:
    parent = os.path.dirname(os.path.abspath(dest_path))
    _ensure_private_dir(parent)
    fd, tmp_path = tempfile.mkstemp(prefix=".jg_prompts_", dir=parent)
    try:
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            fp.write(content)
            fp.flush()
        os.replace(tmp_path, dest_path)
    except Exception:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def _parse_record_ts(ts_str: Optional[str]) -> Optional[datetime.datetime]:
    if not ts_str or not isinstance(ts_str, str):
        return None
    try:
        return datetime.datetime.strptime(ts_str.strip(), _TS_FORMAT)
    except ValueError:
        return None


def load_prompts(
    since_cutoff: Optional[datetime.datetime] = None,
    client: Optional[str] = None,
    repo: Optional[str] = None,
    include_noise: bool = True,
    prompts_dir: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Load stored user prompt records with optional filtering."""
    path = get_prompts_file(prompts_dir)
    if not os.path.isfile(path):
        return []

    norm_client = client.strip().lower() if client and client.strip().lower() != "all" else None
    norm_repo = os.path.abspath(repo.strip()) if repo and repo.strip() else None

    records: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8", errors="ignore") as fp:
        for line in fp:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError as exc:
                fail_open("prompts.store.parse_jsonl_line", exc)
                continue
            if not isinstance(rec, dict):
                continue

            if since_cutoff:
                dt = _parse_record_ts(rec.get("timestamp"))
                if dt and dt < since_cutoff:
                    continue

            if norm_client and str(rec.get("client", "")).lower() != norm_client:
                continue

            if norm_repo:
                rec_repo = rec.get("repo_path") or ""
                if not rec_repo or os.path.abspath(rec_repo) != norm_repo:
                    continue

            if not include_noise and bool(rec.get("is_noise")):
                continue

            records.append(rec)
    return records


def merge_and_prune_prompts(
    new_records: List[Dict[str, Any]],
    retention_days: int = DEFAULT_RETENTION_DAYS,
    prompts_dir: Optional[str] = None,
    now_dt: Optional[datetime.datetime] = None,
    overwrite_on_conflict: bool = False,
) -> Dict[str, int]:
    """Merge new prompt records with existing store, deduplicate, prune expired records, and save atomically."""
    target_dir = prompts_dir or get_prompts_dir()
    prompts_file = get_prompts_file(target_dir)
    existing = load_prompts(include_noise=True, prompts_dir=target_dir)

    cutoff = None
    if retention_days and retention_days > 0:
        ref_now = now_dt or datetime.datetime.now()
        cutoff = ref_now - datetime.timedelta(days=retention_days)

    kept_by_id: Dict[str, Dict[str, Any]] = {}
    id_by_session_key: Dict[Tuple[str, str, str], str] = {}
    pruned = 0
    deduped = 0
    added = 0

    def _record_session_key(rec: Dict[str, Any]) -> Tuple[str, str, str]:
        return (
            str(rec.get("client", "")),
            str(rec.get("session_id", "")),
            str(rec.get("text_hash", "") or compute_text_hash(str(rec.get("prompt_text", "")))),
        )

    for rec in existing:
        dt = _parse_record_ts(rec.get("timestamp"))
        if cutoff and dt and dt < cutoff:
            pruned += 1
            continue
        eid = str(rec.get("event_id", "") or "")
        skey = _record_session_key(rec)
        if not eid or eid in kept_by_id or skey in id_by_session_key:
            continue
        kept_by_id[eid] = rec
        id_by_session_key[skey] = eid

    for rec in new_records:
        dt = _parse_record_ts(rec.get("timestamp"))
        if cutoff and dt and dt < cutoff:
            pruned += 1
            continue
        eid = str(rec.get("event_id", "") or "")
        if not eid:
            th = str(rec.get("text_hash", "") or compute_text_hash(str(rec.get("prompt_text", ""))))
            eid = make_event_id(
                str(rec.get("client", "")),
                str(rec.get("session_id", "")),
                int(rec.get("turn_index", 0) or 0),
                th,
            )
            rec["event_id"] = eid
        skey = _record_session_key(rec)
        conflict_eid = eid if eid in kept_by_id else id_by_session_key.get(skey)
        if conflict_eid:
            if overwrite_on_conflict:
                kept_by_id.pop(conflict_eid, None)
                kept_by_id[eid] = rec
                id_by_session_key[skey] = eid
            deduped += 1
            continue
        kept_by_id[eid] = rec
        id_by_session_key[skey] = eid
        added += 1

    ordered = sorted(
        kept_by_id.values(),
        key=lambda r: (
            str(r.get("timestamp", "")),
            str(r.get("session_id", "")),
            int(r.get("turn_index", 0) or 0),
        ),
    )

    lines = [json.dumps(r, ensure_ascii=False) for r in ordered]
    payload = ("\n".join(lines) + "\n") if lines else ""
    _atomic_write_text(prompts_file, payload)

    return {
        "added": added,
        "deduped": deduped,
        "pruned": pruned,
        "total": len(ordered),
    }


def load_sync_state(prompts_dir: Optional[str] = None) -> Dict[str, Any]:
    path = get_sync_state_file(prompts_dir)
    if not os.path.isfile(path):
        return {"files": {}, "last_sync": ""}
    try:
        with open(path, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        if isinstance(data, dict):
            data.setdefault("files", {})
            return data
    except (OSError, ValueError) as exc:
        fail_open("prompts.store.load_sync_state", exc)
    return {"files": {}, "last_sync": ""}


def save_sync_state(state: Dict[str, Any], prompts_dir: Optional[str] = None) -> None:
    path = get_sync_state_file(prompts_dir)
    _atomic_write_text(path, json.dumps(state, indent=2, ensure_ascii=False) + "\n")


def purge_prompts(
    older_than_days: Optional[int] = None,
    purge_all: bool = False,
    prompts_dir: Optional[str] = None,
    now_dt: Optional[datetime.datetime] = None,
) -> Dict[str, int]:
    """Purge all captured prompt data or entries older than N days."""
    target_dir = prompts_dir or get_prompts_dir()
    prompts_file = get_prompts_file(target_dir)
    sync_file = get_sync_state_file(target_dir)

    existing = load_prompts(include_noise=True, prompts_dir=target_dir)
    if purge_all:
        removed = len(existing)
        for p in (prompts_file, sync_file):
            if os.path.isfile(p):
                os.remove(p)
        return {"removed": removed, "remaining": 0}

    if older_than_days is None or older_than_days <= 0:
        return {"removed": 0, "remaining": len(existing)}

    ref_now = now_dt or datetime.datetime.now()
    cutoff = ref_now - datetime.timedelta(days=older_than_days)

    kept: List[Dict[str, Any]] = []
    removed = 0
    for rec in existing:
        dt = _parse_record_ts(rec.get("timestamp"))
        if dt and dt < cutoff:
            removed += 1
        else:
            kept.append(rec)

    lines = [json.dumps(r, ensure_ascii=False) for r in kept]
    payload = ("\n".join(lines) + "\n") if lines else ""
    _atomic_write_text(prompts_file, payload)
    return {"removed": removed, "remaining": len(kept)}


def get_prompt_store_stats(prompts_dir: Optional[str] = None) -> Dict[str, Any]:
    """Return metadata and basic counts for the local prompt store."""
    target_dir = prompts_dir or get_prompts_dir()
    prompts_file = get_prompts_file(target_dir)
    exists = os.path.isfile(prompts_file)
    size_bytes = os.path.getsize(prompts_file) if exists else 0

    records = load_prompts(include_noise=True, prompts_dir=target_dir) if exists else []
    by_client: Dict[str, int] = {}
    oldest_ts = ""
    newest_ts = ""
    for rec in records:
        c = str(rec.get("client", "unknown") or "unknown")
        by_client[c] = by_client.get(c, 0) + 1
        ts = str(rec.get("timestamp", "") or "")
        if ts:
            if not oldest_ts or ts < oldest_ts:
                oldest_ts = ts
            if not newest_ts or ts > newest_ts:
                newest_ts = ts

    sync_state = load_sync_state(target_dir)
    return {
        "prompts_dir": target_dir,
        "prompts_file": prompts_file,
        "exists": exists,
        "size_bytes": size_bytes,
        "total_records": len(records),
        "by_client": by_client,
        "oldest_ts": oldest_ts,
        "newest_ts": newest_ts,
        "last_sync": str(sync_state.get("last_sync", "") or ""),
        "retention_days": DEFAULT_RETENTION_DAYS,
    }

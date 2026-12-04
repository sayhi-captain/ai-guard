# -*- coding: utf-8 -*-
"""Offline read-only ingestors for Antigravity and Codex user prompts."""

import datetime
import glob
import json
import os
import re
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from guard_lib.prompts.analyzer import classify_prompt_signals
from guard_lib.prompts.redactor import redact_secrets
from guard_lib.prompts.store import (
    DEFAULT_MAX_PROMPT_CHARS,
    DEFAULT_RETENTION_DAYS,
    SUPPORTED_CLIENTS,
    compute_text_hash,
    get_prompts_dir,
    load_sync_state,
    make_event_id,
    merge_and_prune_prompts,
    save_sync_state,
)

_USER_REQUEST_RE = re.compile(r"<USER_REQUEST>\s*([\s\S]*?)\s*</USER_REQUEST>", re.IGNORECASE)
_QUESTION_REPLY_RE = re.compile(
    r"<send_user_message_question_reply>\s*([\s\S]*?)\s*</send_user_message_question_reply>",
    re.IGNORECASE,
)
_STRIP_WRAPPER_BLOCKS_RE = re.compile(
    r"<(?:ADDITIONAL_METADATA|USER_SETTINGS_CHANGE|SYSTEM_MESSAGE|USER_INFORMATION)>[\s\S]*?</(?:ADDITIONAL_METADATA|USER_SETTINGS_CHANGE|SYSTEM_MESSAGE|USER_INFORMATION)>",
    re.IGNORECASE,
)

_CODEX_BOILERPLATE_PREFIXES = (
    "# agents.md",
    "<environment_context>",
    "<instructions>",
    "<permissions instructions>",
    "<collaboration_mode>",
    "<turn_aborted>",
    "<user_instructions>",
    "<agents_md>",
    "<skill>",
    "<subagent",
)

_AGY_INTERNAL_PREFIXES = (
    "[plan review",
    "[system",
)

_PATH_ARG_KEYS = ("Path", "AbsolutePath", "DirectoryPath", "Cwd", "SearchPath", "TargetFile")
_TS_FORMAT = "%Y-%m-%d %H:%M:%S"


def _parse_timestamp(raw_val: Any) -> Optional[datetime.datetime]:
    """Parse ISO-8601 (with Z or offset) or Unix epoch timestamps in Python 3.7+ safe manner."""
    if raw_val is None:
        return None
    if isinstance(raw_val, (int, float)):
        try:
            val = float(raw_val)
            if val > 1e12:
                val /= 1000.0
            return datetime.datetime.fromtimestamp(val)
        except Exception:
            return None
    if not isinstance(raw_val, str):
        return None

    s = raw_val.strip()
    if not s:
        return None

    # Normalize trailing 'Z' -> '+00:00' for Python 3.7-3.10 fromisoformat compatibility
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"

    # Trim sub-second precision > 6 digits if present (e.g. nanoseconds)
    s = re.sub(r"\.(\d{6})\d+([+-]\d{2}:\d{2})?$", r".\1\2", s)

    try:
        dt = datetime.datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            dt = dt.astimezone().replace(tzinfo=None)
        return dt
    except Exception:
        pass

    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.datetime.strptime(s[:19], fmt)
        except ValueError:
            pass
    return None


def _format_ts(dt: Optional[datetime.datetime], fallback_mtime: float = 0.0) -> str:
    if dt is not None:
        return dt.strftime(_TS_FORMAT)
    if fallback_mtime > 0:
        return datetime.datetime.fromtimestamp(fallback_mtime).strftime(_TS_FORMAT)
    return datetime.datetime.now().strftime(_TS_FORMAT)


def _is_ignored_workspace_path(path_str: str) -> bool:
    if not path_str or not isinstance(path_str, str):
        return True
    norm = os.path.abspath(os.path.expanduser(path_str))
    for rel_dir in ("~/.gemini", "~/.agents", "~/.codex", "~/.claude"):
        ignored = os.path.abspath(os.path.expanduser(rel_dir))
        if norm == ignored or norm.startswith(ignored + os.sep):
            return True
    return False


def _is_non_repo_fallback_dir(path_str: str) -> bool:
    norm = os.path.abspath(os.path.expanduser(path_str))
    home = os.path.abspath(os.path.expanduser("~"))
    exact_ignored = {
        home,
        os.path.join(home, "Desktop"),
        os.path.join(home, "Documents"),
    }
    if norm in exact_ignored:
        return True
    prefix_ignored = (
        "/tmp",
        "/private/tmp",
        "/var/folders",
        os.path.join(home, "Downloads"),
    )
    for pref in prefix_ignored:
        if norm == pref or norm.startswith(pref + os.sep):
            return True
    return False


def _infer_repo_candidate(path_str: str, cache: Dict[str, Tuple[str, bool]]) -> Tuple[str, bool]:
    """Walk parent directories to find Git repo root; returns (repo_or_dir, is_git_repo)."""
    if not path_str or not isinstance(path_str, str):
        return "", False
    cleaned = path_str.strip()
    if not os.path.isabs(cleaned):
        return "", False
    if _is_ignored_workspace_path(cleaned):
        return "", False

    start_dir = cleaned if os.path.isdir(cleaned) else os.path.dirname(cleaned)
    if not start_dir:
        return "", False

    abs_start = os.path.abspath(start_dir)
    if abs_start in cache:
        found_path, is_git = cache[abs_start]
    else:
        curr = abs_start
        visited: List[str] = []
        found_path = ""
        is_git = False
        while True:
            if curr in cache:
                found_path, is_git = cache[curr]
                break
            visited.append(curr)
            if os.path.exists(os.path.join(curr, ".git")):
                found_path = curr
                is_git = True
                break
            parent = os.path.dirname(curr)
            if parent == curr:
                break
            curr = parent

        # Cache only git-root resolution (never pollute ancestor directories with a child non-git fallback path)
        git_cache_val = (found_path, True) if is_git else ("", False)
        for v in visited:
            cache[v] = git_cache_val

    if is_git:
        return found_path, True
    if os.path.isdir(abs_start) and not _is_non_repo_fallback_dir(abs_start):
        return abs_start, False
    return "", False


def _unwrap_json_string(val: Any) -> str:
    if not isinstance(val, str):
        return ""
    s = val.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            decoded = json.loads(s)
            if isinstance(decoded, str):
                return decoded.strip()
        except Exception:
            return s[1:-1].strip()
    return s


def _clean_user_prompt(
    raw_text: str,
    max_chars: int = DEFAULT_MAX_PROMPT_CHARS,
    redact: bool = True,
) -> Tuple[str, int, bool, int]:
    text = (raw_text or "").replace("\r\n", "\n").strip()
    text = re.sub(r"\n{4,}", "\n\n", text)
    redacted_count = 0
    if redact and text:
        text, redacted_count = redact_secrets(text)
    orig_len = len(text)
    truncated = False
    if max_chars > 0 and orig_len > max_chars:
        text = text[: max_chars - 3].rstrip() + "..."
        truncated = True
    return text, orig_len, truncated, redacted_count


def _build_record(
    client: str,
    session_id: str,
    turn_index: int,
    timestamp_str: str,
    repo_path: str,
    prompt_text: str,
    orig_len: int,
    truncated: bool,
    redacted_count: int,
    prev_tools: List[str],
    transcript_path: str,
    line_no: int,
) -> Dict[str, Any]:
    th = compute_text_hash(prompt_text)
    eid = make_event_id(client, session_id, turn_index, th)
    sig = classify_prompt_signals(prompt_text, turn_index=turn_index, prev_tools=prev_tools)
    return {
        "event_id": eid,
        "timestamp": timestamp_str,
        "client": client,
        "session_id": session_id,
        "turn_index": turn_index,
        "repo_path": repo_path,
        "prompt_text": prompt_text,
        "text_hash": th,
        "char_len": orig_len,
        "truncated": truncated,
        "redacted_secrets": redacted_count,
        "prev_tools": list(prev_tools),
        "is_noise": sig["is_noise"],
        "is_translation": sig.get("is_translation", False),
        "correction_score": sig["correction_score"],
        "is_correction": sig["is_correction"],
        "is_opening_constraint": sig["is_opening_constraint"],
        "matched_cues": sig["matched_cues"],
        "categories": sig["categories"],
        "transcript_ref": f"{transcript_path}:{line_no}",
    }


def _default_antigravity_roots() -> List[str]:
    env_roots = os.environ.get("AI_GUARD_AGY_ROOTS", "").strip()
    if env_roots:
        return [os.path.abspath(os.path.expanduser(p)) for p in env_roots.split(os.pathsep) if p.strip()]
    home = os.path.expanduser("~")
    return [
        os.path.join(home, ".gemini", "antigravity", "brain"),
        os.path.join(home, ".gemini", "antigravity-cli", "brain"),
        os.path.join(home, ".gemini", "antigravity-ide", "brain"),
    ]


def discover_antigravity_transcripts(roots: Optional[List[str]] = None) -> List[str]:
    """Find Antigravity transcript.jsonl files across configured brain directories."""
    search_roots = roots if roots is not None else _default_antigravity_roots()
    found: List[str] = []
    seen: Set[str] = set()
    for root in search_roots:
        if not os.path.isdir(root):
            continue
        pattern = os.path.join(root, "*", ".system_generated", "logs", "transcript.jsonl")
        for path in sorted(glob.glob(pattern)):
            abs_p = os.path.abspath(path)
            if abs_p not in seen and os.path.isfile(abs_p):
                seen.add(abs_p)
                found.append(abs_p)
    return found


def _extract_antigravity_user_text(raw_content: str) -> str:
    if not raw_content:
        return ""
    m = _USER_REQUEST_RE.search(raw_content)
    if m:
        return m.group(1).strip()
    stripped = _STRIP_WRAPPER_BLOCKS_RE.sub("", raw_content).strip()
    return stripped


def parse_antigravity_transcript(
    transcript_path: str,
    cutoff_dt: Optional[datetime.datetime] = None,
    max_chars: int = DEFAULT_MAX_PROMPT_CHARS,
    redact: bool = True,
    repo_cache: Optional[Dict[str, Tuple[str, bool]]] = None,
) -> List[Dict[str, Any]]:
    """Extract ONLY explicit user prompts and non-content tool-name/repo metadata from Antigravity transcript."""
    if not os.path.isfile(transcript_path):
        return []

    cache = repo_cache if repo_cache is not None else {}
    # Path layout: .../<conv_id>/.system_generated/logs/transcript.jsonl
    conv_id = os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(transcript_path)))) or "unknown"
    mtime = os.path.getmtime(transcript_path)

    records: List[Dict[str, Any]] = []
    recent_tools: List[str] = []
    git_repo_votes: Dict[str, int] = {}
    fallback_dir_votes: Dict[str, int] = {}
    turn_index = 0

    with open(transcript_path, "r", encoding="utf-8", errors="ignore") as fp:
        for line_no, line in enumerate(fp, 1):
            raw = line.strip()
            if not raw:
                continue
            try:
                entry = json.loads(raw)
            except Exception:
                continue
            if not isinstance(entry, dict):
                continue

            etype = entry.get("type")
            if etype == "PLANNER_RESPONSE":
                # Collect ONLY tool names & target file paths for repo inference — never store AI text/thinking.
                for tc in entry.get("tool_calls") or []:
                    if not isinstance(tc, dict):
                        continue
                    tname = str(tc.get("name", "") or "").strip()
                    if tname and tname not in recent_tools:
                        recent_tools.append(tname)
                        if len(recent_tools) > 8:
                            recent_tools = recent_tools[-8:]
                    args = tc.get("args")
                    if isinstance(args, dict):
                        for k in _PATH_ARG_KEYS:
                            cand = _unwrap_json_string(args.get(k))
                            if cand:
                                repo_root, is_git = _infer_repo_candidate(cand, cache)
                                if repo_root:
                                    if is_git:
                                        git_repo_votes[repo_root] = git_repo_votes.get(repo_root, 0) + 1
                                    else:
                                        fallback_dir_votes[repo_root] = fallback_dir_votes.get(repo_root, 0) + 1
                                    break
                continue

            if etype != "USER_INPUT" or entry.get("source") != "USER_EXPLICIT":
                continue

            raw_content = entry.get("content")
            if not isinstance(raw_content, str):
                continue
            unwrapped = _extract_antigravity_user_text(raw_content)
            if not unwrapped:
                continue
            if unwrapped.lower().startswith(_AGY_INTERNAL_PREFIXES):
                continue

            dt = _parse_timestamp(entry.get("created_at"))
            if cutoff_dt and dt and dt < cutoff_dt:
                recent_tools = []
                continue

            turn_index += 1
            cleaned, orig_len, truncated, redacted_cnt = _clean_user_prompt(
                unwrapped, max_chars=max_chars, redact=redact
            )
            if not cleaned:
                recent_tools = []
                continue

            records.append(
                _build_record(
                    client="antigravity",
                    session_id=conv_id,
                    turn_index=turn_index,
                    timestamp_str=_format_ts(dt, mtime),
                    repo_path="",
                    prompt_text=cleaned,
                    orig_len=orig_len,
                    truncated=truncated,
                    redacted_count=redacted_cnt,
                    prev_tools=list(recent_tools),
                    transcript_path=transcript_path,
                    line_no=line_no,
                )
            )
            recent_tools = []

    if records:
        if git_repo_votes:
            best_repo = max(git_repo_votes.items(), key=lambda kv: kv[1])[0]
            for rec in records:
                rec["repo_path"] = best_repo
        elif fallback_dir_votes:
            best_repo = max(fallback_dir_votes.items(), key=lambda kv: kv[1])[0]
            for rec in records:
                rec["repo_path"] = best_repo

    return records


def _default_codex_root() -> str:
    env_root = os.environ.get("AI_GUARD_CODEX_ROOT", "").strip()
    if env_root:
        return os.path.abspath(os.path.expanduser(env_root))
    return os.path.join(os.path.expanduser("~"), ".codex")


def discover_codex_files(codex_root: Optional[str] = None) -> Tuple[List[str], Optional[str]]:
    """Return (session_jsonl_files, history_jsonl_path) under codex_root."""
    root = codex_root or _default_codex_root()
    if not os.path.isdir(root):
        return [], None

    session_files: List[str] = []
    seen: Set[str] = set()
    for sub in ("sessions", "archived_sessions"):
        sub_dir = os.path.join(root, sub)
        if not os.path.isdir(sub_dir):
            continue
        for path in sorted(glob.glob(os.path.join(sub_dir, "**", "*.jsonl"), recursive=True)):
            abs_p = os.path.abspath(path)
            if abs_p not in seen and os.path.isfile(abs_p):
                seen.add(abs_p)
                session_files.append(abs_p)

    history_path = os.path.join(root, "history.jsonl")
    return session_files, (os.path.abspath(history_path) if os.path.isfile(history_path) else None)


def _is_codex_boilerplate(text: str) -> bool:
    low = (text or "").lstrip().lower()
    if not low:
        return True
    return any(low.startswith(pref) for pref in _CODEX_BOILERPLATE_PREFIXES)


def _unwrap_codex_user_text(text: str) -> str:
    s = (text or "").strip()
    m = _QUESTION_REPLY_RE.match(s)
    if m:
        return m.group(1).strip()
    return s


def parse_codex_session(
    session_path: str,
    cutoff_dt: Optional[datetime.datetime] = None,
    max_chars: int = DEFAULT_MAX_PROMPT_CHARS,
    redact: bool = True,
    repo_cache: Optional[Dict[str, Tuple[str, bool]]] = None,
) -> Tuple[Optional[str], List[Dict[str, Any]]]:
    """Extract ONLY real user prompts from a Codex session JSONL (skipping subagents & AGENTS.md boilerplate)."""
    if not os.path.isfile(session_path):
        return None, []

    cache = repo_cache if repo_cache is not None else {}
    mtime = os.path.getmtime(session_path)
    session_id = os.path.splitext(os.path.basename(session_path))[0]
    repo_path = ""
    recent_tools: List[str] = []
    records: List[Dict[str, Any]] = []
    seen_hashes: Set[str] = set()
    turn_index = 0

    with open(session_path, "r", encoding="utf-8", errors="ignore") as fp:
        for line_no, line in enumerate(fp, 1):
            raw = line.strip()
            if not raw:
                continue
            try:
                entry = json.loads(raw)
            except Exception:
                continue
            if not isinstance(entry, dict):
                continue

            etype = entry.get("type")
            payload = entry.get("payload") if isinstance(entry.get("payload"), dict) else {}

            if etype == "session_meta":
                sid = payload.get("id") or payload.get("session_id")
                if isinstance(sid, str) and sid.strip():
                    session_id = sid.strip()
                src = payload.get("source")
                if (
                    payload.get("thread_source") == "subagent"
                    or bool(payload.get("parent_thread_id"))
                    or bool(payload.get("agent_role"))
                    or isinstance(src, dict)
                ):
                    # Subagent transcript: skip entire file
                    return session_id, []
                cwd = payload.get("cwd")
                if not cwd and isinstance(payload.get("runtime_workspace_roots"), list) and payload["runtime_workspace_roots"]:
                    cwd = payload["runtime_workspace_roots"][0]
                if isinstance(cwd, str) and cwd.strip():
                    repo_path, _ = _infer_repo_candidate(cwd.strip(), cache)
                continue

            if etype == "turn_context":
                if not repo_path and isinstance(payload.get("cwd"), str):
                    repo_path, _ = _infer_repo_candidate(payload["cwd"].strip(), cache)
                continue

            if etype == "response_item":
                ptype = payload.get("type")
                if ptype in ("function_call", "custom_tool_call"):
                    tname = str(payload.get("name", "") or "").strip()
                    if tname and tname not in recent_tools:
                        recent_tools.append(tname)
                        if len(recent_tools) > 8:
                            recent_tools = recent_tools[-8:]
                    continue

                if ptype == "message" and payload.get("role") == "user":
                    content_items = payload.get("content")
                    if not isinstance(content_items, list):
                        continue
                    icm = payload.get("internal_chat_message_metadata_passthrough")
                    kinds = icm.get("content_item_kinds") if isinstance(icm, dict) and isinstance(icm.get("content_item_kinds"), list) else []
                    has_matching_kinds = len(kinds) == len(content_items) and len(kinds) > 0

                    user_parts: List[str] = []
                    for idx, item in enumerate(content_items):
                        if not isinstance(item, dict):
                            continue
                        if has_matching_kinds and kinds[idx] != "user.text":
                            continue
                        txt = item.get("text")
                        if not isinstance(txt, str):
                            continue
                        if _is_codex_boilerplate(txt):
                            continue
                        unwrapped = _unwrap_codex_user_text(txt)
                        if unwrapped:
                            user_parts.append(unwrapped)

                    if not user_parts:
                        continue

                    combined = "\n\n".join(user_parts)
                    dt = _parse_timestamp(entry.get("timestamp"))
                    if cutoff_dt and dt and dt < cutoff_dt:
                        recent_tools = []
                        continue

                    cleaned, orig_len, truncated, redacted_cnt = _clean_user_prompt(
                        combined, max_chars=max_chars, redact=redact
                    )
                    if not cleaned:
                        recent_tools = []
                        continue
                    th = compute_text_hash(cleaned)
                    if th in seen_hashes:
                        continue
                    seen_hashes.add(th)
                    turn_index += 1
                    records.append(
                        _build_record(
                            client="codex",
                            session_id=session_id,
                            turn_index=turn_index,
                            timestamp_str=_format_ts(dt, mtime),
                            repo_path=repo_path,
                            prompt_text=cleaned,
                            orig_len=orig_len,
                            truncated=truncated,
                            redacted_count=redacted_cnt,
                            prev_tools=list(recent_tools),
                            transcript_path=session_path,
                            line_no=line_no,
                        )
                    )
                    recent_tools = []
                continue

            if etype == "event_msg" and payload.get("type") == "user_message":
                raw_msg = payload.get("message") or payload.get("text")
                if not isinstance(raw_msg, str) or _is_codex_boilerplate(raw_msg):
                    continue
                unwrapped = _unwrap_codex_user_text(raw_msg)
                if not unwrapped:
                    continue
                dt = _parse_timestamp(entry.get("timestamp"))
                if cutoff_dt and dt and dt < cutoff_dt:
                    recent_tools = []
                    continue
                cleaned, orig_len, truncated, redacted_cnt = _clean_user_prompt(
                    unwrapped, max_chars=max_chars, redact=redact
                )
                if not cleaned:
                    recent_tools = []
                    continue
                th = compute_text_hash(cleaned)
                if th in seen_hashes:
                    continue
                seen_hashes.add(th)
                turn_index += 1
                records.append(
                    _build_record(
                        client="codex",
                        session_id=session_id,
                        turn_index=turn_index,
                        timestamp_str=_format_ts(dt, mtime),
                        repo_path=repo_path,
                        prompt_text=cleaned,
                        orig_len=orig_len,
                        truncated=truncated,
                        redacted_count=redacted_cnt,
                        prev_tools=list(recent_tools),
                        transcript_path=session_path,
                        line_no=line_no,
                    )
                )
                recent_tools = []

    return session_id, records


def parse_codex_history(
    history_path: str,
    covered_session_ids: Set[str],
    cutoff_dt: Optional[datetime.datetime] = None,
    max_chars: int = DEFAULT_MAX_PROMPT_CHARS,
    redact: bool = True,
) -> List[Dict[str, Any]]:
    """Fallback ingest from Codex history.jsonl for older sessions absent from sessions/."""
    if not history_path or not os.path.isfile(history_path):
        return []

    records: List[Dict[str, Any]] = []
    turn_counters: Dict[str, int] = {}
    mtime = os.path.getmtime(history_path)

    with open(history_path, "r", encoding="utf-8", errors="ignore") as fp:
        for line_no, line in enumerate(fp, 1):
            raw = line.strip()
            if not raw:
                continue
            try:
                entry = json.loads(raw)
            except Exception:
                continue
            if not isinstance(entry, dict):
                continue

            sid = str(entry.get("session_id", "") or "").strip()
            text = entry.get("text")
            if not sid or sid in covered_session_ids or not isinstance(text, str):
                continue
            if _is_codex_boilerplate(text):
                continue

            dt = _parse_timestamp(entry.get("ts"))
            if cutoff_dt and dt and dt < cutoff_dt:
                continue

            cleaned, orig_len, truncated, redacted_cnt = _clean_user_prompt(
                text, max_chars=max_chars, redact=redact
            )
            if not cleaned:
                continue

            turn_counters[sid] = turn_counters.get(sid, 0) + 1
            records.append(
                _build_record(
                    client="codex",
                    session_id=sid,
                    turn_index=turn_counters[sid],
                    timestamp_str=_format_ts(dt, mtime),
                    repo_path="",
                    prompt_text=cleaned,
                    orig_len=orig_len,
                    truncated=truncated,
                    redacted_count=redacted_cnt,
                    prev_tools=[],
                    transcript_path=history_path,
                    line_no=line_no,
                )
            )

    return records


def sync_prompts(
    clients: Optional[Iterable[str]] = None,
    retention_days: int = DEFAULT_RETENTION_DAYS,
    max_chars: int = DEFAULT_MAX_PROMPT_CHARS,
    redact: bool = True,
    full_rescan: bool = False,
    prompts_dir: Optional[str] = None,
    antigravity_roots: Optional[List[str]] = None,
    codex_root: Optional[str] = None,
    now_dt: Optional[datetime.datetime] = None,
) -> Dict[str, Any]:
    """Incrementally sync user prompts from Antigravity and Codex native JSONL logs."""
    selected = tuple(c.strip().lower() for c in (clients or SUPPORTED_CLIENTS) if str(c).strip())
    for c in selected:
        if c not in SUPPORTED_CLIENTS:
            raise ValueError(f"Unsupported client '{c}'. Supported: {', '.join(SUPPORTED_CLIENTS)}")

    target_dir = prompts_dir or get_prompts_dir()
    ref_now = now_dt or datetime.datetime.now()
    cutoff_dt = (ref_now - datetime.timedelta(days=retention_days)) if retention_days and retention_days > 0 else None
    # Give mtime pre-filter 1 day slack to avoid timezone edge skips
    mtime_cutoff_ts = (cutoff_dt - datetime.timedelta(days=1)).timestamp() if cutoff_dt else 0.0

    state = {} if full_rescan else load_sync_state(target_dir)
    files_state: Dict[str, Dict[str, Any]] = dict(state.get("files") or {})
    covered_codex_sessions: Set[str] = set(state.get("codex_session_ids") or [])

    repo_cache: Dict[str, Tuple[str, bool]] = {}
    new_records: List[Dict[str, Any]] = []
    files_scanned = 0
    files_skipped = 0
    extracted_by_client: Dict[str, int] = {c: 0 for c in selected}

    def _file_unchanged(path: str) -> Tuple[bool, float, int]:
        st = os.stat(path)
        prev = files_state.get(path)
        if not full_rescan and isinstance(prev, dict):
            if prev.get("mtime") == st.st_mtime and prev.get("size") == st.st_size:
                return True, st.st_mtime, st.st_size
        return False, st.st_mtime, st.st_size

    if "antigravity" in selected:
        for tf in discover_antigravity_transcripts(antigravity_roots):
            try:
                unchanged, mt, sz = _file_unchanged(tf)
            except OSError:
                continue
            if mtime_cutoff_ts and mt < mtime_cutoff_ts:
                files_skipped += 1
                continue
            if unchanged:
                files_skipped += 1
                continue
            files_scanned += 1
            recs = parse_antigravity_transcript(
                tf,
                cutoff_dt=cutoff_dt,
                max_chars=max_chars,
                redact=redact,
                repo_cache=repo_cache,
            )
            new_records.extend(recs)
            extracted_by_client["antigravity"] += len(recs)
            files_state[tf] = {"mtime": mt, "size": sz, "client": "antigravity"}

    if "codex" in selected:
        sess_files, hist_path = discover_codex_files(codex_root)
        for sf in sess_files:
            try:
                unchanged, mt, sz = _file_unchanged(sf)
            except OSError:
                continue
            if mtime_cutoff_ts and mt < mtime_cutoff_ts:
                files_skipped += 1
                continue
            if unchanged:
                files_skipped += 1
                continue
            files_scanned += 1
            sid, recs = parse_codex_session(
                sf,
                cutoff_dt=cutoff_dt,
                max_chars=max_chars,
                redact=redact,
                repo_cache=repo_cache,
            )
            if sid:
                covered_codex_sessions.add(sid)
            new_records.extend(recs)
            extracted_by_client["codex"] += len(recs)
            files_state[sf] = {"mtime": mt, "size": sz, "client": "codex"}

        if hist_path:
            try:
                unchanged, mt, sz = _file_unchanged(hist_path)
            except OSError:
                unchanged, mt, sz = True, 0.0, 0
            if not unchanged and (not mtime_cutoff_ts or mt >= mtime_cutoff_ts):
                files_scanned += 1
                hrecs = parse_codex_history(
                    hist_path,
                    covered_session_ids=covered_codex_sessions,
                    cutoff_dt=cutoff_dt,
                    max_chars=max_chars,
                    redact=redact,
                )
                new_records.extend(hrecs)
                extracted_by_client["codex"] += len(hrecs)
                files_state[hist_path] = {"mtime": mt, "size": sz, "client": "codex"}
            elif unchanged:
                files_skipped += 1

    merge_stats = merge_and_prune_prompts(
        new_records,
        retention_days=retention_days,
        prompts_dir=target_dir,
        now_dt=ref_now,
        overwrite_on_conflict=full_rescan,
    )

    save_sync_state(
        {
            "last_sync": ref_now.strftime(_TS_FORMAT),
            "files": files_state,
            "codex_session_ids": sorted(covered_codex_sessions),
        },
        prompts_dir=target_dir,
    )

    return {
        "clients": list(selected),
        "prompts_dir": target_dir,
        "retention_days": retention_days,
        "files_scanned": files_scanned,
        "files_skipped": files_skipped,
        "extracted": len(new_records),
        "extracted_by_client": extracted_by_client,
        **merge_stats,
    }

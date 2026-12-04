# -*- coding: utf-8 -*-
"""
Frozen paths guardrail
----------------------
Lets a repository declare paths the AI must not rewrite, e.g. the black-box acceptance tests frozen
before implementation starts, or Flyway/Liquibase migrations that already shipped.

Entries (from `.ai-guard/config.json -> frozen_paths` or the dynamic `.ai-guard/frozen.json`):
    {"id": "acceptance", "paths": ["src/test/**/Order*AcceptanceTest.java"],
     "reason": "frozen before implementation", "include_new": false}

By default only files already tracked by git are frozen, so new tests/migrations can still be added;
`include_new: true` also blocks creating new files that match.
"""

import os
import re
import shlex
from typing import Any, Dict, List, Optional, Tuple

from guard_lib.core.config import FROZEN_PATHS_REL, load_repo_config
from guard_lib.core.git_utils import run_git
from guard_lib.core.i18n import t
from guard_lib.core.state_store import read_json, update_json
from guard_lib.hygiene.critical_paths import glob_match_path

_WRITE_VERB_RE = re.compile(
    r"(?:^|[\s;|&])(?:sed\s+(?:-[a-zA-Z]*i|--in-place)|perl\s+-[a-zA-Z]*i|tee|rm|mv|cp|truncate)\b"
)
_REDIRECT_TARGET_RE = re.compile(r">>?\s*([^\s;|&<>]+)")

# Built-in Java stack immutable paths (tracked files only; new versioned migrations remain allowed)
DEFAULT_FROZEN_PATHS: List[Dict[str, Any]] = [
    {
        "id": "builtin-shipped-migrations",
        "paths": [
            "**/db/migration/V*.sql",
            "db/migration/V*.sql",
            "**/db/changelog/changes/V*.sql",
        ],
        "reason": "Committed Flyway/Liquibase versioned migrations must not be modified (breaks production checksums; add a newer versioned migration instead)",
        "include_new": False,
        "builtin": True,
    },
]


def _effective_frozen_entries(repo_root: str) -> List[Dict[str, Any]]:
    cfg = load_repo_config(repo_root)
    entries = list(cfg.get("frozen_paths") or [])
    if not cfg.get("disable_default_frozen"):
        entries.extend(DEFAULT_FROZEN_PATHS)
    return entries


def find_repo_root(path: str, fallback_cwd: str) -> Optional[str]:
    """Git top-level for `path` (or fallback_cwd when the file's directory does not exist yet)."""
    probe = os.path.dirname(path)
    if not os.path.isdir(probe):
        probe = fallback_cwd
    if not os.path.isdir(probe):
        return None
    res = run_git(probe, ["rev-parse", "--show-toplevel"])
    return res.stdout.strip() if res.returncode == 0 and res.stdout.strip() else None


def _rel_to_repo(abs_path: str, repo_root: str) -> Optional[str]:
    try:
        rel = os.path.relpath(os.path.realpath(abs_path), os.path.realpath(repo_root)).replace("\\", "/")
    except ValueError:
        return None
    return None if rel.startswith("../") or rel == ".." else rel


def _is_tracked(repo_root: str, rel_path: str) -> bool:
    return run_git(repo_root, ["ls-files", "--error-unmatch", "--", rel_path]).returncode == 0


def match_frozen(abs_path: str, repo_root: str) -> Optional[Dict[str, Any]]:
    """Return the first frozen entry that forbids modifying `abs_path`, else None."""
    entries = _effective_frozen_entries(repo_root)
    rel = _rel_to_repo(abs_path, repo_root)
    if not entries or rel is None:
        return None
    for entry in entries:
        patterns = [str(p) for p in (entry.get("paths") or [])]
        if not any(glob_match_path(rel, pat) for pat in patterns):
            continue
        if entry.get("include_new") or _is_tracked(repo_root, rel):
            return entry
    return None


def frozen_denial(entry: Dict[str, Any], target: str) -> Tuple[str, str]:
    entry_id = str(entry.get("id") or "frozen")
    if entry.get("builtin") and entry_id == "builtin-shipped-migrations":
        reason = t(
            "hygiene.frozen_paths.builtin_migrations_reason",
            "Committed Flyway/Liquibase versioned migrations must not be modified (breaks production checksums; add a newer versioned migration instead)",
        )
    else:
        reason = str(entry.get("reason") or t("hygiene.frozen_paths.default_reason", "frozen"))
    return (
        t(
            "hygiene.frozen_paths.denied",
            "[Frozen-path block] `{target}` belongs to frozen list `{entry_id}` ({reason}) and cannot be modified.",
            target=target,
            entry_id=entry_id,
            reason=reason,
        ),
        t(
            "hygiene.frozen_paths.fix_hint",
            "Do not modify frozen files to make the implementation pass; if scope must change, ask the developer to run `guard-ledger freeze thaw <id>` first.",
        ),
    )


def check_frozen_file_write(file_path: str, effective_cwd: str) -> Optional[Tuple[str, str]]:
    abs_target = file_path if os.path.isabs(file_path) else os.path.join(effective_cwd, file_path)
    abs_target = os.path.abspath(abs_target)
    repo_root = find_repo_root(abs_target, effective_cwd)
    if not repo_root:
        return None
    entry = match_frozen(abs_target, repo_root)
    return frozen_denial(entry, file_path) if entry else None


def check_frozen_shell_write(cmd: str, effective_cwd: str) -> Optional[Tuple[str, str]]:
    """Block obvious shell writes (redirects, sed -i, tee, rm, mv, cp...) that hit a frozen path."""
    repo_root = find_repo_root(os.path.join(effective_cwd, "_"), effective_cwd)
    if not repo_root or not _effective_frozen_entries(repo_root):
        return None

    candidates: List[str] = list(_REDIRECT_TARGET_RE.findall(cmd))
    if _WRITE_VERB_RE.search(cmd):
        try:
            candidates.extend(t for t in shlex.split(cmd) if not t.startswith("-"))
        except ValueError:
            candidates.extend(t for t in cmd.split() if not t.startswith("-"))

    for token in candidates:
        abs_path = os.path.abspath(os.path.join(effective_cwd, token.strip("'\"")))
        entry = match_frozen(abs_path, repo_root)
        if entry:
            return frozen_denial(entry, token)
    return None


def list_frozen(repo_root: str) -> List[Dict[str, Any]]:
    return _effective_frozen_entries(repo_root)


def add_frozen(repo_root: str, entry_id: str, patterns: List[str], reason: str, include_new: bool = False) -> None:
    path = os.path.join(repo_root, FROZEN_PATHS_REL)

    def mutate(entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        kept = [e for e in entries if e.get("id") != entry_id]
        kept.append({"id": entry_id, "paths": patterns, "reason": reason, "include_new": include_new})
        return kept

    update_json(path, [], mutate)


def thaw_frozen(repo_root: str, entry_id: str) -> bool:
    """Remove a dynamic entry; returns False when no such dynamic entry exists."""
    path = os.path.join(repo_root, FROZEN_PATHS_REL)
    if not any(e.get("id") == entry_id for e in read_json(path, [])):
        return False
    update_json(path, [], lambda entries: [e for e in entries if e.get("id") != entry_id])
    return True

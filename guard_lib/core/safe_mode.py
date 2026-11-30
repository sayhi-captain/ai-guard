# -*- coding: utf-8 -*-
"""Safe-mode fail-open helper with structured diagnostics instead of silent exception swallowing."""

import datetime
import json
import os
import sys
from typing import Any, Dict, List, TypeVar

T = TypeVar("T")

_SAFE_MODE_EVENTS: List[Dict[str, Any]] = []
_MAX_IN_MEMORY_EVENTS = 200


def fail_open(
    context: str,
    exc: BaseException,
    default: T = None,  # type: ignore[assignment]
    audit: bool = False,
) -> T:
    """
    Record a non-fatal error in Safe Mode and return `default`.

    Replaces bare `except Exception: pass` so errors remain observable via
    `get_safe_mode_events()`, `JAVA_GUARD_DEBUG=1`, and optional debug audit log.
    """
    entry = {
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "context": context,
        "error_type": type(exc).__name__,
        "error": str(exc)[:300],
    }
    if len(_SAFE_MODE_EVENTS) < _MAX_IN_MEMORY_EVENTS:
        _SAFE_MODE_EVENTS.append(entry)

    if os.environ.get("JAVA_GUARD_DEBUG") == "1":
        print(
            f"[java-guard safe-mode] {context}: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )

    if audit and os.environ.get("JAVA_GUARD_NO_SAFE_MODE_AUDIT") != "1":
        try:
            from guard_lib import BASE_DIR

            audit_dir = os.environ.get("JAVA_GUARD_AUDIT_DIR") or os.path.join(BASE_DIR, "audit")
            os.makedirs(audit_dir, exist_ok=True)
            log_file = os.path.join(audit_dir, "safe_mode.jsonl")
            with open(log_file, "a", encoding="utf-8") as fp:
                fp.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass

    return default


def get_safe_mode_events() -> List[Dict[str, Any]]:
    """Return in-process recorded safe-mode fail-open events."""
    return list(_SAFE_MODE_EVENTS)


def reset_safe_mode_events() -> None:
    """Clear in-process safe-mode events (used by tests)."""
    _SAFE_MODE_EVENTS.clear()

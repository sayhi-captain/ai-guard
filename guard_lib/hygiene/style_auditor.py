# -*- coding: utf-8 -*-
"""
Style & Design Token Auditor (Hardcoded UI Styles & Inline Style Sprawl)
------------------------------------------------------------------------
Detects:
1. Repeated hardcoded hex colors across multiple UI files (signals missing shared design tokens)
2. Excessive inline `style={{...}}` concentration inside .tsx/.jsx components
"""

from collections import defaultdict
import os
import re
from typing import Any, Dict, List, Set

from guard_lib.core.git_utils import GLOBAL_TOOL_DIRS, ROOT_BUILD_DIRS, is_ignored, load_guardignore
from guard_lib.core.safe_mode import fail_open
from guard_lib.core.tokenizer import mask_comments

_UI_EXTS: Set[str] = {".css", ".scss", ".less", ".tsx", ".jsx", ".vue", ".swift"}
_TOKEN_FILE_MARKERS = ("token", "theme", "variable", "palette")
_HEX_COLOR_RE = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_INLINE_STYLE_RE = re.compile(r"\bstyle\s*=\s*\{\{")


def _is_token_file(filename: str) -> bool:
    lower = filename.lower()
    return any(marker in lower for marker in _TOKEN_FILE_MARKERS)


def scan_styles(repo_path: str, repeat_threshold: int = 3) -> Dict[str, Any]:
    """Scan UI files for repeated hardcoded hex colors and inline-style sprawl."""
    abs_repo = os.path.abspath(repo_path)
    ignore_patterns = load_guardignore(abs_repo)

    total_ui_files = 0
    color_files: Dict[str, Set[str]] = defaultdict(set)
    inline_style_files: List[Dict[str, Any]] = []

    for root, dirs, files in os.walk(abs_repo):
        rel_root = os.path.relpath(root, abs_repo).replace("\\", "/")
        is_root = rel_root == "."
        dirs[:] = [
            d
            for d in dirs
            if d not in GLOBAL_TOOL_DIRS
            and not (is_root and d in ROOT_BUILD_DIRS)
            and not (ignore_patterns and is_ignored(os.path.join(root, d), ignore_patterns, repo_root=abs_repo))
        ]

        for fn in sorted(files):
            ext = os.path.splitext(fn)[1].lower()
            if ext not in _UI_EXTS:
                continue
            full_path = os.path.join(root, fn)
            if ignore_patterns and is_ignored(full_path, ignore_patterns, repo_root=abs_repo):
                continue

            total_ui_files += 1
            if _is_token_file(fn):
                continue

            rel_path = os.path.relpath(full_path, abs_repo).replace("\\", "/")
            try:
                with open(full_path, "r", encoding="utf-8", errors="replace") as fp:
                    raw = fp.read()
            except OSError as exc:
                fail_open(f"style_auditor.read:{rel_path}", exc)
                continue

            masked = mask_comments(full_path, raw)

            for hm in _HEX_COLOR_RE.finditer(masked):
                color = hm.group(0).lower()
                color_files[color].add(rel_path)

            if ext in {".tsx", ".jsx"}:
                inline_count = len(_INLINE_STYLE_RE.findall(masked))
                if inline_count >= 5:
                    inline_style_files.append(
                        {"file": rel_path, "occurrences": inline_count}
                    )

    repeated_colors = [
        {"color": color, "count": len(paths), "files": sorted(paths)}
        for color, paths in sorted(color_files.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        if len(paths) >= repeat_threshold
    ]

    return {
        "total_ui_files": total_ui_files,
        "repeated_colors": repeated_colors,
        "inline_style_files": inline_style_files,
    }

# -*- coding: utf-8 -*-
"""
Infra Indexer & Duplicate Utility Detector (Single-Source Utility Index & Duplication Check)
--------------------------------------------------------------------------------------------
Scans *Util.java / *Utils.java / *Helper.java / *Converter.java / *Constants.java
to uncover duplicate helper classes/methods and generate an AGENT-readable index.
"""

from collections import defaultdict
import os
import re
from typing import Any, Dict, List, Set

from guard_lib.core.git_utils import GLOBAL_TOOL_DIRS, ROOT_BUILD_DIRS, is_ignored, load_guardignore
from guard_lib.core.i18n import t
from guard_lib.core.safe_mode import fail_open
from guard_lib.core.tokenizer import mask_comments
from guard_lib.hygiene.content_dedup import scan_content_duplicates

_JAVA_UTIL_SUFFIXES = (
    "Util.java",
    "Utils.java",
    "Helper.java",
    "Helpers.java",
    "Converter.java",
    "Constants.java",
)

_TS_JS_UTIL_SUFFIXES = (
    "util.ts",
    "utils.ts",
    "helper.ts",
    "helpers.ts",
    "constants.ts",
    "tokens.ts",
    "theme.ts",
    "util.js",
    "utils.js",
    "helper.js",
    "helpers.js",
    "constants.js",
    "util.tsx",
    "utils.tsx",
    "helper.tsx",
)

_IGNORED_GENERIC_METHODS: Set[str] = {
    "of", "valueOf", "getInstance", "main", "builder", "toString",
    "from", "get", "set", "init", "create",
}

_PUBLIC_STATIC_METHOD_RE = re.compile(
    r"\bpublic\s+static\s+(?:<[^>]+>\s+)?[a-zA-Z0-9_<>\[\],\s]+\s+([a-zA-Z0-9_]+)\s*\("
)
_TS_EXPORT_SYMBOL_RE = re.compile(
    r"^\s*export\s+(?:async\s+)?(?:function|const)\s+([a-zA-Z_][a-zA-Z0-9_]*)\b",
    re.MULTILINE,
)
_PACKAGE_RE = re.compile(r"^\s*package\s+([a-zA-Z0-9_\.]+)\s*;", re.MULTILINE)


def _match_util_kind(filename: str) -> str:
    """Return 'java' or 'ts' if filename matches known utility/token suffixes, else ''."""
    if filename.endswith(_JAVA_UTIL_SUFFIXES):
        return "java"
    lower_fn = filename.lower()
    if lower_fn.endswith(_TS_JS_UTIL_SUFFIXES):
        if ".test." in lower_fn or ".spec." in lower_fn:
            return ""
        return "ts"
    return ""


def scan_dup_utils(repo_path: str) -> Dict[str, Any]:
    """Scan Java & TS/JS utility classes/modules, detect duplicate names/methods, and build an infra inventory."""
    abs_repo = os.path.abspath(repo_path)
    ignore_patterns = load_guardignore(abs_repo)
    util_classes: List[Dict[str, Any]] = []
    by_class_name: Dict[str, List[str]] = defaultdict(list)
    by_method_name: Dict[str, List[Dict[str, str]]] = defaultdict(list)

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
            kind = _match_util_kind(fn)
            if not kind:
                continue
            full_path = os.path.join(root, fn)
            if ignore_patterns and is_ignored(full_path, ignore_patterns, repo_root=abs_repo):
                continue
            rel_path = os.path.relpath(full_path, abs_repo).replace("\\", "/")
            class_name = os.path.splitext(fn)[0]

            try:
                with open(full_path, "r", encoding="utf-8", errors="replace") as fp:
                    raw = fp.read()
            except OSError as exc:
                fail_open(f"infra_indexer.read:{rel_path}", exc)
                continue

            masked = mask_comments(full_path, raw)
            if kind == "java":
                pkg_m = _PACKAGE_RE.search(masked)
                package_name = pkg_m.group(1) if pkg_m else "(default)"
                symbol_re = _PUBLIC_STATIC_METHOD_RE
            else:
                rel_dir = os.path.dirname(rel_path) or "."
                package_name = rel_dir
                symbol_re = _TS_EXPORT_SYMBOL_RE

            methods = []
            seen_m: Set[str] = set()
            for mm in symbol_re.finditer(masked):
                mname = mm.group(1)
                if mname not in seen_m:
                    seen_m.add(mname)
                    methods.append(mname)
                if mname not in _IGNORED_GENERIC_METHODS:
                    by_method_name[mname].append({"class": class_name, "file": rel_path})

            util_classes.append(
                {
                    "class": class_name,
                    "lang": kind,
                    "package": package_name,
                    "file": rel_path,
                    "methods": methods,
                }
            )
            by_class_name[class_name].append(rel_path)

    duplicate_classes = [
        {"class": cname, "files": sorted(paths)}
        for cname, paths in sorted(by_class_name.items())
        if len(paths) >= 2
    ]

    duplicate_methods = []
    for mname, locs in sorted(by_method_name.items()):
        distinct_files = sorted({loc["file"] for loc in locs})
        if len(distinct_files) >= 2:
            duplicate_methods.append(
                {
                    "method": mname,
                    "files": distinct_files,
                }
            )

    content_dups = scan_content_duplicates(abs_repo)

    return {
        "total_utils": len(util_classes),
        "util_classes": util_classes,
        "duplicate_classes": duplicate_classes,
        "duplicate_methods": duplicate_methods,
        "duplicate_bodies": content_dups.get("duplicate_bodies", []),
        "content_scanned_files": content_dups.get("scanned_files", 0),
    }


def render_infra_index(scan_result: Dict[str, Any]) -> str:
    """Render a concise Markdown single-source-of-truth index of existing utilities."""
    lines = [
        t("hygiene.infra_indexer.title", "# Existing Infrastructure & Utility Index (Infra Index)"),
        "",
        t(
            "hygiene.infra_indexer.notice",
            "> AI agents **must search this index before adding new helper methods** to avoid reinventing existing utilities.",
        ),
        "",
        t(
            "hygiene.infra_indexer.table_header",
            "| Module / Class | Package / Dir | Path | Exported Methods / Symbols |",
        ),
        "| :--- | :--- | :--- | :--- |",
    ]
    for item in scan_result.get("util_classes", []):
        methods_str = ", ".join(f"`{m}()`" for m in item["methods"][:8])
        if len(item["methods"]) > 8:
            methods_str += t(
                "hygiene.infra_indexer.methods_more",
                " ({count} total)",
                count=len(item["methods"]),
            )
        if not methods_str:
            methods_str = "-"
        lines.append(
            f"| `{item['class']}` | `{item['package']}` | `{item['file']}` | {methods_str} |"
        )
    if not scan_result.get("util_classes"):
        lines.append(
            t(
                "hygiene.infra_indexer.empty_row",
                "| (No `*Util`/`*Helper` or TS/JS utility modules found) | - | - | - |",
            )
        )
    lines.append("")
    return "\n".join(lines)

# -*- coding: utf-8 -*-
"""
Test Slimmer (Repository-Wide Java Test Audit)
----------------------------------------------
Scans *Test.java / *Tests.java / *IT.java for:
- Trivial / assertion-free / tautology tests (AI-HYGIENE-001)
- Disabled / commented / skipped tests (AI-HYGIENE-005)
- Oversized test classes (> max_lines or > max_methods)
"""

import os
from typing import Any, Dict, List

from guard_lib.core.git_utils import (
    GLOBAL_TOOL_DIRS,
    ROOT_BUILD_DIRS,
    is_guard_fixture_path,
    is_ignored,
    load_guardignore,
)
from guard_lib.core.safe_mode import fail_open
from guard_lib.core.tokenizer import mask_comments
from guard_lib.packs.core.ai_hygiene_rules import (
    check_disabled_tests,
    check_trivial_tests,
    extract_junit_test_methods,
    is_java_test_file,
)


def scan_tests(
    repo_path: str,
    max_lines: int = 500,
    max_methods: int = 30,
) -> Dict[str, Any]:
    """Scan repository Java test files and collect slimming candidates."""
    abs_repo = os.path.abspath(repo_path)
    skip_fixtures = not is_guard_fixture_path(abs_repo)
    ignore_patterns = load_guardignore(abs_repo)
    total_test_files = 0
    trivial_findings: List[Dict[str, Any]] = []
    disabled_findings: List[Dict[str, Any]] = []
    oversized_classes: List[Dict[str, Any]] = []

    for root, dirs, files in os.walk(abs_repo):
        rel_root = os.path.relpath(root, abs_repo).replace("\\", "/")
        is_root = rel_root == "."
        dirs[:] = [
            d
            for d in dirs
            if d not in GLOBAL_TOOL_DIRS
            and not (is_root and d in ROOT_BUILD_DIRS)
            and not (skip_fixtures and is_guard_fixture_path(os.path.join(root, d)))
            and not (ignore_patterns and is_ignored(os.path.join(root, d), ignore_patterns, repo_root=abs_repo))
        ]

        for fn in sorted(files):
            full_path = os.path.join(root, fn)
            if skip_fixtures and is_guard_fixture_path(full_path):
                continue
            if ignore_patterns and is_ignored(full_path, ignore_patterns, repo_root=abs_repo):
                continue
            if not is_java_test_file(full_path):
                continue
            total_test_files += 1
            rel_path = os.path.relpath(full_path, abs_repo).replace("\\", "/")

            try:
                with open(full_path, "r", encoding="utf-8", errors="replace") as fp:
                    raw = fp.read()
            except OSError as exc:
                fail_open(f"test_slimmer.read:{rel_path}", exc)
                continue

            masked = mask_comments(full_path, raw)
            lines_count = len(raw.splitlines())
            methods = extract_junit_test_methods(masked)

            if lines_count > max_lines or len(methods) > max_methods:
                oversized_classes.append(
                    {
                        "file": rel_path,
                        "lines": lines_count,
                        "test_methods": len(methods),
                    }
                )

            for ln, snippet, msg in check_trivial_tests(full_path, masked):
                trivial_findings.append(
                    {
                        "file": rel_path,
                        "line_no": ln,
                        "snippet": snippet,
                        "message": msg,
                    }
                )

            for ln, snippet, msg in check_disabled_tests(full_path, raw):
                disabled_findings.append(
                    {
                        "file": rel_path,
                        "line_no": ln,
                        "snippet": snippet,
                        "message": msg,
                    }
                )

    return {
        "total_test_files": total_test_files,
        "trivial_findings": trivial_findings,
        "disabled_findings": disabled_findings,
        "oversized_classes": oversized_classes,
    }

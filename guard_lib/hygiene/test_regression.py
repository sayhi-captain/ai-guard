# -*- coding: utf-8 -*-
"""
Diff-based test regression detector (DIFF-001-TEST-REGRESSION)
--------------------------------------------------------------
Content scanners only see the current file, so they cannot notice an AI "going green" by
deleting a failing test or weakening its assertions. This module compares the Java test
sources against a baseline ref and reports:

- deleted test files (unless the tested class was deleted in the same change)
- removed `@Test` methods
- surviving `@Test` methods whose assertion count dropped
"""

import os
import re
from typing import Any, Dict, List, Optional, Tuple

from guard_lib.core.git_utils import EMPTY_TREE_SHA, run_git
from guard_lib.core.i18n import t
from guard_lib.core.tokenizer import mask_comments
from guard_lib.packs.core.ai_hygiene_rules import (
    _ASSERTION_RE,
    extract_junit_test_methods,
    is_java_test_file,
)

RULE_ID = "DIFF-001-TEST-REGRESSION"
INDEX_REF = "INDEX"
_METHOD_NAME_RE = re.compile(r"(?<![@\w])(\w+)\s*\(")
_MAX_LISTED_NAMES = 5


def summarize_test_methods(file_path: str, content: str) -> Dict[str, int]:
    """Map `@Test` method name (overloads suffixed `#n`) -> assertion count, comments masked."""
    masked = mask_comments(file_path, content)
    summary: Dict[str, int] = {}
    for _line, _anno, header, body in extract_junit_test_methods(masked):
        names = _METHOD_NAME_RE.findall(header)
        base = names[-1] if names else "<anonymous>"
        name, idx = base, 1
        while name in summary:
            idx += 1
            name = f"{base}#{idx}"
        summary[name] = len(_ASSERTION_RE.findall(body))
    return summary


def compare_test_sources(
    file_path: str, old_content: str, new_content: str
) -> List[Dict[str, Any]]:
    """Return regression findings for one test file given its old and new source."""
    old = summarize_test_methods(file_path, old_content)
    new = summarize_test_methods(file_path, new_content)
    findings: List[Dict[str, Any]] = []

    removed = sorted(set(old) - set(new))
    if removed:
        listed = ", ".join(f"`{n}`" for n in removed[:_MAX_LISTED_NAMES])
        extra = (
            t("hygiene.test_regression.extra_total", " ({total} total)", total=len(removed))
            if len(removed) > _MAX_LISTED_NAMES
            else ""
        )
        findings.append(
            _finding(
                file_path,
                "removed_test",
                t(
                    "hygiene.test_regression.removed_tests",
                    "Removed @Test method(s) {listed}{extra} ({old_count} -> {new_count})",
                    listed=listed,
                    extra=extra,
                    old_count=len(old),
                    new_count=len(new),
                ),
            )
        )

    weakened = sorted(n for n in set(old) & set(new) if new[n] < old[n])
    if weakened:
        detail = ", ".join(f"`{n}`({old[n]}->{new[n]})" for n in weakened[:_MAX_LISTED_NAMES])
        findings.append(
            _finding(
                file_path,
                "weakened_assertions",
                t(
                    "hygiene.test_regression.weakened_assertions",
                    "Assertion count decreased: {detail}",
                    detail=detail,
                ),
            )
        )
    return findings


def _finding(file_path: str, kind: str, detail: str) -> Dict[str, Any]:
    return {
        "rule_id": RULE_ID,
        "severity": "WARN",
        "kind": kind,
        "file_path": file_path,
        "line_no": 0,
        "message": t(
            "hygiene.test_regression.message",
            "[Anti-test-deletion] {detail}; if this is an intentional refactor, ask the developer to confirm and pass `agent-verify --allow-test-reduction`",
            detail=detail,
        ),
    }


def _read_old(repo_path: str, old_ref: str, rel_path: str) -> Optional[str]:
    if old_ref == EMPTY_TREE_SHA:
        return None
    res = run_git(repo_path, ["show", f"{old_ref}:{rel_path}"])
    return res.stdout if res.returncode == 0 else None


def _read_new(repo_path: str, new_ref: Optional[str], rel_path: str) -> Optional[str]:
    if new_ref is None:
        full = os.path.join(repo_path, rel_path)
        if not os.path.isfile(full):
            return None
        with open(full, "r", encoding="utf-8", errors="replace") as fp:
            return fp.read()
    spec = f":{rel_path}" if new_ref == INDEX_REF else f"{new_ref}:{rel_path}"
    res = run_git(repo_path, ["show", spec])
    return res.stdout if res.returncode == 0 else None


def _name_status_args(old_ref: str, new_ref: Optional[str]) -> List[str]:
    if new_ref is None:
        return ["diff", "--name-status", "-M", old_ref]
    if new_ref == INDEX_REF:
        return ["diff", "--cached", "--name-status", "-M", old_ref]
    return ["diff", "--name-status", "-M", old_ref, new_ref]


def _parse_changes(stdout: str) -> List[Tuple[str, str, str]]:
    """Return (status_letter, old_path, new_path) triples from `--name-status -M` output."""
    changes: List[Tuple[str, str, str]] = []
    for line in stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        status = parts[0][:1]
        old_p = parts[1].strip()
        new_p = parts[2].strip() if status == "R" and len(parts) >= 3 else old_p
        changes.append((status, old_p, new_p))
    return changes


def detect_test_regressions(
    repo_path: str, old_ref: str = "HEAD", new_ref: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Compare Java tests between `old_ref` and the working tree / index / `new_ref`."""
    changes = _parse_changes(run_git(repo_path, _name_status_args(old_ref, new_ref)).stdout)
    deleted_main_stems = {
        os.path.basename(old_p)[:-5]
        for status, old_p, _new_p in changes
        if status == "D" and old_p.endswith(".java") and not is_java_test_file(old_p)
    }

    findings: List[Dict[str, Any]] = []
    for status, old_p, new_p in changes:
        if status not in ("D", "M", "R") or not is_java_test_file(old_p):
            continue
        old_src = _read_old(repo_path, old_ref, old_p)
        if old_src is None:
            continue
        if status == "D":
            stem = os.path.basename(old_p)[:-5]
            tested = re.sub(r"(?:Tests?|IT)$", "", stem)
            if tested in deleted_main_stems or not summarize_test_methods(old_p, old_src):
                continue
            findings.append(
                _finding(
                    old_p,
                    "deleted_file",
                    t(
                        "hygiene.test_regression.deleted_file",
                        "Deleted entire test file while the tested class was not deleted",
                    ),
                )
            )
            continue
        new_src = _read_new(repo_path, new_ref, new_p)
        if new_src is not None:
            findings.extend(compare_test_sources(new_p, old_src, new_src))
    return findings

# -*- coding: utf-8 -*-
"""Core scanning engine: inline suppression, text/file/staged/commit/dir scanning."""

from collections import defaultdict
import os
import re
import subprocess
import sys
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from guard_lib.core.git_utils import (
    EMPTY_TREE_SHA,
    GLOBAL_TOOL_DIRS,
    ROOT_BUILD_DIRS,
    detect_git_conflict_state,
    detect_repo_java_stack,
    extract_diff_added_lines,
    is_guard_fixture_path,
    is_ignored,
    is_merge_commit,
)
from guard_lib.core.i18n import t
from guard_lib.core.models import COLOR_RED, COLOR_RESET, COLOR_YELLOW, Violation
from guard_lib.core.safe_mode import fail_open
from guard_lib.core.tokenizer import is_logger_or_exception_context, mask_comments

BASE_SUPPORTED_EXTENSIONS: Set[str] = {
    ".java", ".xml", ".json", ".sh", ".bash", ".sql", ".ts", ".tsx", ".js", ".py", ".go", ".rs", ".yml", ".yaml", ".properties", ".toml"
}


def extract_line_suppressions(raw_lines: List[str]) -> Tuple[Dict[int, Dict[str, str]], List[str]]:
    """
    Parse inline line-level suppression markers:
    // guard:ignore RULE_ID reason
    """
    suppressions: Dict[int, Dict[str, str]] = defaultdict(dict)
    suppress_warnings: List[str] = []
    suppress_regex = re.compile(r"guard:ignore\s+([A-Za-z0-9_*\\-]+)(?:\s+(.*))?")

    for idx, line in enumerate(raw_lines):
        line_no = idx + 1
        m = suppress_regex.search(line)
        if m:
            rule_id = m.group(1).strip()
            raw_reason = m.group(2) or ""
            reason = raw_reason.strip().rstrip("-->").strip()

            if rule_id == "*":
                suppress_warnings.append(
                    t(
                        "core.scanner.wildcard_suppress_forbidden",
                        "Line {line_no}: Wildcard '*' suppression is forbidden!",
                        line_no=line_no,
                    )
                )
                continue

            if not reason:
                suppress_warnings.append(
                    t(
                        "core.scanner.suppress_missing_reason",
                        "Line {line_no}: Suppression for [{rule_id}] requires a justification. Format: // guard:ignore {rule_id} <reason>",
                        line_no=line_no,
                        rule_id=rule_id,
                    )
                )
                continue

            suppressions[line_no][rule_id] = reason
            suppressions[line_no + 1][rule_id] = reason

    return suppressions, suppress_warnings


def _matches_file_rule(file_path: str, basename: str, rule: Dict[str, Any]) -> bool:
    """Check whether a rule applies to the given file path."""
    matched = False
    for ft in rule.get("file_types", []):
        if ft.startswith("."):
            if file_path.endswith(ft):
                matched = True
                break
        else:
            if basename == ft or file_path.endswith("/" + ft):
                matched = True
                break
    if not matched:
        return False

    exclude_files = rule.get("exclude_files", [])
    if exclude_files and any(file_path.lower().endswith(ef.lower()) for ef in exclude_files):
        return False

    applies_to_file = rule.get("applies_to_file")
    if callable(applies_to_file) and not applies_to_file(file_path):
        return False

    return True


def _check_suppression(
    violation: Violation,
    violation_lines: Set[int],
    suppressions: Dict[int, Dict[str, str]],
    unsuppressible_rules: Set[str],
    is_commit_mode: bool,
    record_suppression_cb: Optional[Callable[[Violation, str], None]],
) -> bool:
    """Return True if violation is suppressed; print error if unsuppressible in commit mode."""
    rule_id = violation.rule_id
    for line_num in violation_lines:
        if rule_id in suppressions.get(line_num, {}):
            if is_commit_mode and rule_id in unsuppressible_rules:
                tag = t("core.scanner.redline_block_tag", "[ai-guard Redline Block]")
                msg = t(
                    "core.scanner.unsuppressible_redline",
                    "Rule [{rule_id}] is an absolute security redline; adding guard:ignore to bypass it is forbidden!",
                    rule_id=rule_id,
                )
                print(f"{COLOR_RED}{tag}{COLOR_RESET} {msg}", file=sys.stderr)
                return False
            if record_suppression_cb:
                record_suppression_cb(violation, suppressions[line_num].get(rule_id, ""))
            return True
    return False


def scan_text(
    file_path: str,
    content: str,
    target_lines: Optional[Set[int]] = None,
    repo_stack: Optional[Dict[str, Any]] = None,
    record_suppression_cb: Optional[Callable[[Violation, str], None]] = None,
    is_commit_mode: bool = False,
    enabled_packs: Optional[Set[str]] = None,
    repo_path: Optional[str] = None,
) -> List[Violation]:
    """Run all active rules against text content."""
    from guard_lib.packs import get_active_rules, get_unsuppressible_rules

    violations: List[Violation] = []
    lines = content.splitlines()
    basename = os.path.basename(file_path)

    suppressions, suppress_warnings = extract_line_suppressions(lines)
    for warn_msg in suppress_warnings:
        tag = t("core.scanner.suppress_block_tag", "[ai-guard Suppression Blocked]")
        print(f"{COLOR_YELLOW}{tag}{COLOR_RESET} {file_path}: {warn_msg}", file=sys.stderr)

    masked_content = mask_comments(file_path, content)
    masked_lines = masked_content.splitlines()

    stack = repo_stack or {}
    active_rules = get_active_rules(enabled_packs, repo_path=repo_path)
    unsuppressible_rules = get_unsuppressible_rules(enabled_packs)

    for rule in active_rules:
        rule_id = rule["id"]
        pack_name = rule.get("pack", "core")
        strict_upgrade = rule.get("strict_upgrade", True)

        applies_when = rule.get("applies_when")
        if callable(applies_when):
            if stack and not applies_when(stack):
                continue

        if not _matches_file_rule(file_path, basename, rule):
            continue

        fix = rule["fix"]
        severity = rule.get("severity", "ERROR")
        ignore_logger_ctx = bool(rule.get("ignore_logger_context", False))

        # 1. Specialized checker function
        checker = rule.get("checker")
        if callable(checker):
            target_text = content if rule.get("use_raw_content") else masked_content
            for line_no, snippet, msg in checker(file_path, target_text):
                if target_lines is not None and line_no not in target_lines:
                    continue
                v = Violation(
                    rule_id,
                    file_path,
                    line_no,
                    snippet,
                    msg,
                    fix,
                    severity,
                    pack=pack_name,
                    strict_upgrade=strict_upgrade,
                )
                if _check_suppression(
                    v,
                    {line_no},
                    suppressions,
                    unsuppressible_rules,
                    is_commit_mode,
                    record_suppression_cb,
                ):
                    continue
                violations.append(v)
            continue

        # 2. Compiled regex patterns
        for cp in rule.get("compiled_patterns", []):
            if callable(cp.applies_when) and stack and not cp.applies_when(stack):
                continue
            if cp.is_multiline:
                for m in cp.regex.finditer(masked_content):
                    start_pos = m.start()
                    end_pos = m.end()
                    start_line = content[:start_pos].count("\n") + 1
                    end_line = content[:end_pos].count("\n") + 1
                    violation_lines = set(range(start_line, end_line + 1))

                    if target_lines is not None and not (violation_lines & target_lines):
                        continue

                    matched_snippet = content[start_pos:end_pos][:90].replace("\n", " ").strip()

                    if ignore_logger_ctx and file_path.endswith(".java"):
                        cur_line = lines[start_line - 1] if start_line - 1 < len(lines) else matched_snippet
                        if is_logger_or_exception_context(cur_line):
                            continue

                    v = Violation(
                        rule_id,
                        file_path,
                        start_line,
                        matched_snippet,
                        cp.message,
                        fix,
                        severity,
                        pack=pack_name,
                        strict_upgrade=strict_upgrade,
                    )
                    if not _check_suppression(
                        v,
                        violation_lines,
                        suppressions,
                        unsuppressible_rules,
                        is_commit_mode,
                        record_suppression_cb,
                    ):
                        violations.append(v)
            else:
                for idx, line in enumerate(masked_lines):
                    line_no = idx + 1
                    if target_lines is not None and line_no not in target_lines:
                        continue

                    if line.strip() and cp.regex.search(line):
                        raw_line = lines[idx] if idx < len(lines) else line

                        if ignore_logger_ctx and file_path.endswith(".java"):
                            if is_logger_or_exception_context(raw_line):
                                continue

                        v = Violation(
                            rule_id,
                            file_path,
                            line_no,
                            raw_line.strip(),
                            cp.message,
                            fix,
                            severity,
                            pack=pack_name,
                            strict_upgrade=strict_upgrade,
                        )
                        if not _check_suppression(
                            v,
                            {line_no},
                            suppressions,
                            unsuppressible_rules,
                            is_commit_mode,
                            record_suppression_cb,
                        ):
                            violations.append(v)

    return violations


def scan_file(
    file_path: str,
    ignore_patterns: Optional[List[str]] = None,
    repo_path: Optional[str] = None,
    record_suppression_cb: Optional[Callable[[Violation, str], None]] = None,
    enabled_packs: Optional[Set[str]] = None,
    is_commit_mode: bool = False,
) -> List[Violation]:
    """Scan a physical file on disk."""
    if not os.path.isfile(file_path):
        return []
    if ignore_patterns and is_ignored(file_path, ignore_patterns, repo_root=repo_path):
        return []
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fp:
            content = fp.read()
        repo_stack = detect_repo_java_stack(repo_path)
        return scan_text(
            file_path,
            content,
            target_lines=None,
            repo_stack=repo_stack,
            record_suppression_cb=record_suppression_cb,
            is_commit_mode=is_commit_mode,
            enabled_packs=enabled_packs,
            repo_path=repo_path,
        )
    except Exception as e:
        print(f"[ai-guard] Error reading {file_path}: {e}", file=sys.stderr)
        return []


def _parse_diff_added_lines(diff_text: str) -> Set[int]:
    """Parse git diff -U0 output into a set of 1-based line numbers (delegates to shared parser)."""
    return extract_diff_added_lines(diff_text)


def get_staged_changed_lines(
    file_path: str,
    repo_path: Optional[str] = None,
    diff_base: Optional[str] = None,
) -> Tuple[Optional[str], Set[int]]:
    """Read staged file content via git show and extract added/modified line numbers via git diff."""
    cmd_prefix = ["git"]
    if repo_path:
        cmd_prefix.extend(["-C", repo_path])

    show_res = subprocess.run(cmd_prefix + ["show", f":{file_path}"], capture_output=True)
    if show_res.returncode != 0:
        return None, set()
    staged_content = show_res.stdout.decode("utf-8", errors="replace")

    diff_cmd = cmd_prefix + ["diff", "--cached", "-U0"]
    if diff_base:
        diff_cmd.append(diff_base)
    diff_cmd.extend(["--", file_path])

    diff_res = subprocess.run(diff_cmd, capture_output=True)
    if diff_res.returncode != 0:
        return staged_content, set()
    diff_text = diff_res.stdout.decode("utf-8", errors="replace")
    return staged_content, _parse_diff_added_lines(diff_text)


def scan_git_staged(
    ignore_patterns: Optional[List[str]] = None,
    repo_path: Optional[str] = None,
    record_suppression_cb: Optional[Callable[[Violation, str], None]] = None,
    enabled_packs: Optional[Set[str]] = None,
) -> List[Violation]:
    """Scan Git staged changes (fail-closed; skips during merge/rebase/cherry-pick conflict resolution)."""
    violations: List[Violation] = []
    has_scan_error = False
    cmd_prefix = ["git"]
    if repo_path:
        cmd_prefix.extend(["-C", repo_path])

    if detect_git_conflict_state(repo_path):
        return []

    try:
        res = subprocess.run(
            cmd_prefix + ["diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"],
            capture_output=True,
            check=True,
        )
    except subprocess.CalledProcessError as e:
        print(
            f"[ai-guard] Error executing git diff: {e.stderr.decode('utf-8', errors='replace')}",
            file=sys.stderr,
        )
        sys.exit(1)
    except Exception as e:
        print(f"[ai-guard] Git staged scan fatal error: {e}", file=sys.stderr)
        sys.exit(1)

    raw_files = res.stdout.split(b"\0")
    staged_files = [f.decode("utf-8", errors="replace").strip() for f in raw_files if f.strip()]
    if not staged_files:
        return []

    repo_stack = detect_repo_java_stack(repo_path)

    abs_repo = os.path.abspath(repo_path) if repo_path else os.getcwd()
    for f in staged_files:
        try:
            if ignore_patterns and is_ignored(f, ignore_patterns, repo_root=repo_path):
                continue
            if is_guard_fixture_path(os.path.join(abs_repo, f)):
                continue

            content, changed_lines = get_staged_changed_lines(
                f,
                repo_path=repo_path,
            )
            if content is None or not changed_lines:
                continue

            v_list = scan_text(
                f,
                content,
                target_lines=changed_lines,
                repo_stack=repo_stack,
                record_suppression_cb=record_suppression_cb,
                is_commit_mode=True,
                enabled_packs=enabled_packs,
                repo_path=abs_repo,
            )
            violations.extend(v_list)
        except Exception as e:
            print(f"[ai-guard] Error scanning staged file '{f}': {e}", file=sys.stderr)
            has_scan_error = True

    if has_scan_error:
        print(
            t(
                "core.scanner.staged_fail_closed",
                "[ai-guard] 🚫 Staged scan encountered an internal error on one or more files; commit blocked (Fail-Closed) to prevent security bypass!",
            ),
            file=sys.stderr,
        )
        sys.exit(1)

    return violations


def scan_git_commit(
    commit_ref: str = "HEAD",
    ignore_patterns: Optional[List[str]] = None,
    repo_path: Optional[str] = None,
    record_suppression_cb: Optional[Callable[[Violation, str], None]] = None,
    enabled_packs: Optional[Set[str]] = None,
) -> List[Violation]:
    """Run compensating security scan on a specific Git commit (guards against --no-verify; skips merge commits)."""
    violations: List[Violation] = []
    cmd_prefix = ["git"]
    if repo_path:
        cmd_prefix.extend(["-C", repo_path])

    if is_merge_commit(commit_ref, repo_path=repo_path):
        return []

    try:
        parent_check = subprocess.run(
            cmd_prefix + ["rev-parse", "--verify", f"{commit_ref}^"],
            capture_output=True,
        )
        if parent_check.returncode == 0:
            diff_range = [f"{commit_ref}^", commit_ref]
        else:
            diff_range = [EMPTY_TREE_SHA, commit_ref]

        res = subprocess.run(
            cmd_prefix + ["diff", "--name-only", "--diff-filter=ACMR", "-z"] + diff_range,
            capture_output=True,
            check=True,
        )
        raw_files = res.stdout.split(b"\0")
        changed_files = [f.decode("utf-8", errors="replace").strip() for f in raw_files if f.strip()]
        if not changed_files:
            return []

        repo_stack = detect_repo_java_stack(repo_path)
        abs_repo = os.path.abspath(repo_path) if repo_path else os.getcwd()

        for f in changed_files:
            try:
                if ignore_patterns and is_ignored(f, ignore_patterns, repo_root=repo_path):
                    continue
                if is_guard_fixture_path(os.path.join(abs_repo, f)):
                    continue
                show_res = subprocess.run(
                    cmd_prefix + ["show", f"{commit_ref}:{f}"],
                    capture_output=True,
                )
                if show_res.returncode != 0:
                    continue
                content = show_res.stdout.decode("utf-8", errors="replace")

                diff_res = subprocess.run(
                    cmd_prefix + ["diff", "-U0"] + diff_range + ["--", f],
                    capture_output=True,
                )
                diff_text = diff_res.stdout.decode("utf-8", errors="replace")
                changed_lines = _parse_diff_added_lines(diff_text)

                v_list = scan_text(
                    f,
                    content,
                    target_lines=changed_lines,
                    repo_stack=repo_stack,
                    record_suppression_cb=record_suppression_cb,
                    is_commit_mode=True,
                    enabled_packs=enabled_packs,
                    repo_path=abs_repo,
                )
                violations.extend(v_list)
            except Exception as e:
                fail_open(f"scanner.scan_git_commit:{f}", e)
                print(f"[ai-guard] Error scanning committed file '{f}': {e}", file=sys.stderr)
    except Exception as e:
        fail_open(f"scanner.scan_git_commit:{commit_ref}", e)
        print(f"[ai-guard] Error scanning commit {commit_ref}: {e}", file=sys.stderr)

    return violations


def scan_git_diff_range(
    base_ref: str,
    head_ref: str = "HEAD",
    ignore_patterns: Optional[List[str]] = None,
    repo_path: Optional[str] = None,
    record_suppression_cb: Optional[Callable[[Violation, str], None]] = None,
    enabled_packs: Optional[Set[str]] = None,
) -> Tuple[List[Violation], List[str]]:
    """
    Scan added/modified lines between `base_ref...head_ref` (for CI MR/PR gate).
    Returns (violations, changed_files).
    """
    violations: List[Violation] = []
    cmd_prefix = ["git"]
    abs_repo = os.path.abspath(repo_path) if repo_path else os.getcwd()
    if repo_path:
        cmd_prefix.extend(["-C", abs_repo])

    range_spec = f"{base_ref}...{head_ref}"
    res = subprocess.run(
        cmd_prefix + ["diff", "--name-only", "--diff-filter=ACMR", "-z", range_spec],
        capture_output=True,
    )
    if res.returncode != 0:
        # Fallback to two-dot diff when merge-base is unavailable (e.g. shallow clone)
        range_spec = f"{base_ref}..{head_ref}"
        res = subprocess.run(
            cmd_prefix + ["diff", "--name-only", "--diff-filter=ACMR", "-z", range_spec],
            capture_output=True,
        )
        if res.returncode != 0:
            err = res.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"git diff failed for '{base_ref}..{head_ref}': {err}")

    raw_files = res.stdout.split(b"\0")
    changed_files = [f.decode("utf-8", errors="replace").strip() for f in raw_files if f.strip()]
    if not changed_files:
        return [], []

    repo_stack = detect_repo_java_stack(abs_repo)
    for f in changed_files:
        if ignore_patterns and is_ignored(f, ignore_patterns, repo_root=abs_repo):
            continue
        if is_guard_fixture_path(os.path.join(abs_repo, f)):
            continue
        try:
            show_res = subprocess.run(
                cmd_prefix + ["show", f"{head_ref}:{f}"],
                capture_output=True,
            )
            if show_res.returncode != 0:
                continue
            content = show_res.stdout.decode("utf-8", errors="replace")
            diff_res = subprocess.run(
                cmd_prefix + ["diff", "-U0", range_spec, "--", f],
                capture_output=True,
            )
            diff_text = diff_res.stdout.decode("utf-8", errors="replace")
            changed_lines = _parse_diff_added_lines(diff_text)
            if not changed_lines:
                continue
            violations.extend(
                scan_text(
                    f,
                    content,
                    target_lines=changed_lines,
                    repo_stack=repo_stack,
                    record_suppression_cb=record_suppression_cb,
                    is_commit_mode=True,
                    enabled_packs=enabled_packs,
                    repo_path=abs_repo,
                )
            )
        except Exception as exc:
            fail_open(f"scanner.scan_git_diff_range:{f}", exc)
            print(f"[ai-guard] Error scanning CI diff file '{f}': {exc}", file=sys.stderr)

    return violations, changed_files


def get_supported_targets(
    enabled_packs: Optional[Set[str]] = None,
    repo_path: Optional[str] = None,
) -> Tuple[Set[str], Set[str]]:
    """Collect supported extensions and exact filenames from active rules."""
    from guard_lib.packs import get_active_rules

    exts = set(BASE_SUPPORTED_EXTENSIONS)
    names: Set[str] = set()
    for rule in get_active_rules(enabled_packs, repo_path=repo_path):
        for ft in rule.get("file_types", []):
            if ft.startswith("."):
                exts.add(ft)
            else:
                names.add(ft)
    return exts, names


def scan_directory(
    dir_path: str,
    ignore_patterns: Optional[List[str]] = None,
    record_suppression_cb: Optional[Callable[[Violation, str], None]] = None,
    enabled_packs: Optional[Set[str]] = None,
) -> List[Violation]:
    """Recursively scan all supported files under a directory."""
    all_violations: List[Violation] = []
    abs_start = os.path.abspath(dir_path)
    skip_fixtures = not is_guard_fixture_path(abs_start)
    repo_stack = detect_repo_java_stack(abs_start)
    supported_exts, supported_names = get_supported_targets(enabled_packs, repo_path=abs_start)

    for root, dirs, files in os.walk(dir_path):
        rel_to_start = os.path.relpath(root, abs_start).replace("\\", "/")
        is_root_level = rel_to_start == "."

        dirs[:] = [
            d
            for d in dirs
            if d not in GLOBAL_TOOL_DIRS
            and not (is_root_level and d in ROOT_BUILD_DIRS)
            and not (skip_fixtures and is_guard_fixture_path(os.path.join(root, d)))
            and not (ignore_patterns and is_ignored(os.path.join(root, d), ignore_patterns, repo_root=abs_start))
        ]

        for f in files:
            full_path = os.path.join(root, f)
            if skip_fixtures and is_guard_fixture_path(full_path):
                continue
            if ignore_patterns and is_ignored(full_path, ignore_patterns, repo_root=abs_start):
                continue
            ext = os.path.splitext(f)[1]
            if ext in supported_exts or f in supported_names:
                try:
                    with open(full_path, "r", encoding="utf-8", errors="replace") as fp:
                        content = fp.read()
                    all_violations.extend(
                        scan_text(
                            full_path,
                            content,
                            target_lines=None,
                            repo_stack=repo_stack,
                            record_suppression_cb=record_suppression_cb,
                            enabled_packs=enabled_packs,
                            repo_path=abs_start,
                        )
                    )
                except Exception as e:
                    fail_open(f"scanner.scan_directory:{full_path}", e)
                    print(f"[ai-guard] Error reading {full_path}: {e}", file=sys.stderr)
    return all_violations

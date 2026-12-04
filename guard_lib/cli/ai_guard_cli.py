# -*- coding: utf-8 -*-
"""
AI Local Guard CLI implementation (v3.1)
---------------------------------------------
Separated from `bin/ai-guard` so CLI flows, CI diff mode, and SARIF/JSON
formatting are directly unit-testable.
"""

import argparse
import json
import os
import sys
from typing import Dict, List, Optional, Set, Tuple

from guard_lib import VERSION
from guard_lib.core.audit import log_audit_events
from guard_lib.core.doctor import collect_doctor_status, format_doctor_text
from guard_lib.core.git_utils import (
    detect_git_conflict_state,
    get_git_context,
    is_merge_commit,
    load_guardignore,
)
from guard_lib.core.i18n import detect_lang, is_zh, t
from guard_lib.core.models import (
    COLOR_BOLD,
    COLOR_CYAN,
    COLOR_GREEN,
    COLOR_RED,
    COLOR_RESET,
    COLOR_YELLOW,
    Violation,
)
from guard_lib.core.safe_mode import fail_open
from guard_lib.core.sarif import build_sarif_report
from guard_lib.core.scanner import (
    scan_directory,
    scan_file,
    scan_git_commit,
    scan_git_diff_range,
    scan_git_staged,
)
from guard_lib.hygiene.design_signals import collect_staged_design_signals
from guard_lib.packs import (
    get_active_branch_checkers,
    list_packs,
    parse_pack_selection,
)

JSON_SCHEMA_VERSION = "1.0"


def _run_branch_checkers(
    git_ctx: Dict[str, str], enabled_packs: Optional[Set[str]]
) -> List[Violation]:
    results: List[Violation] = []
    for checker in get_active_branch_checkers(enabled_packs):
        results.extend(checker(git_ctx))
    return results


def _print_packs(fmt: str = "text", repo_path: Optional[str] = None) -> int:
    packs = list_packs(repo_path=repo_path, localize=(fmt == "text" and is_zh()))
    if fmt == "json":
        print(
            json.dumps(
                {"schema_version": JSON_SCHEMA_VERSION, "version": VERSION, "packs": packs},
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    print("======================================================================")
    print(
        f"  📦 {t('cli.packs_header', 'AI Local Guard v{version} Rule Packs (core / language / team)', version=VERSION)}"
    )
    print("======================================================================")
    scope_map = {
        "core": t("cli.scope_core", "All-language core [core]"),
        "language": t("cli.scope_language", "Language pack [language]"),
        "public": t("cli.scope_public", "Public [public]"),
        "team": t("cli.scope_team", "Team-specific [team]"),
        "local": t("cli.scope_local", "Repo-local [local]"),
    }
    for p in packs:
        scope_label = scope_map.get(p["scope"], p["scope"])
        print(
            f"\n• {COLOR_BOLD}{p['name']}{COLOR_RESET} ({scope_label}) — "
            f"{t('cli.rule_count', '{count} rules', count=p['rule_count'])}"
        )
        print(f"  {t('cli.description_label', 'Description')}: {p['description']}")
        for rid in p["rule_ids"] + p["branch_rules"]:
            print(f"    - {rid}")
    print(
        f"\n{t('cli.packs_usage', 'Example: ai-guard --packs core --dir .  or  AI_GUARD_PACKS=core,java,team')}"
    )
    return 0


def run_doctor(fmt: str = "text") -> int:
    """Check ai-guard runtime environment, pack loading, and overall health."""
    report = collect_doctor_status()
    if fmt == "json":
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_doctor_text(report))
    return 0 if report["all_ok"] else 1


def _emit_json_output(
    violations: List[Violation],
    error_violations: List[Violation],
    warn_violations: List[Violation],
    enabled_packs: Set[str],
    extra: Optional[Dict[str, object]] = None,
) -> None:
    payload: Dict[str, object] = {
        "schema_version": JSON_SCHEMA_VERSION,
        "version": VERSION,
        "packs": sorted(enabled_packs),
        "summary": {
            "total": len(violations),
            "errors": len(error_violations),
            "warnings": len(warn_violations),
        },
        "violations": [v.to_dict() for v in violations],
    }
    if extra:
        payload.update(extra)
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def _emit_sarif_output(
    violations: List[Violation],
    enabled_packs: Set[str],
    repo_path: Optional[str] = None,
) -> None:
    sarif = build_sarif_report(violations, enabled_packs=enabled_packs, repo_path=repo_path)
    print(json.dumps(sarif, indent=2, ensure_ascii=False))


def _emit_structured_output(
    fmt: str,
    violations: List[Violation],
    error_violations: List[Violation],
    warn_violations: List[Violation],
    enabled_packs: Set[str],
    repo_path: Optional[str] = None,
    extra: Optional[Dict[str, object]] = None,
) -> None:
    if fmt == "sarif":
        _emit_sarif_output(violations, enabled_packs, repo_path=repo_path)
    else:
        _emit_json_output(violations, error_violations, warn_violations, enabled_packs, extra=extra)


def _split_blocking(
    violations: List[Violation], strict: bool
) -> Tuple[List[Violation], List[Violation]]:
    if strict:
        blocking = [v for v in violations if v.severity == "ERROR" or v.strict_upgrade]
        warns = [v for v in violations if v not in blocking]
    else:
        blocking = [v for v in violations if v.severity == "ERROR"]
        warns = [v for v in violations if v.severity != "ERROR"]
    return blocking, warns


def run_ci_subcommand(argv: List[str]) -> int:
    """CI/MR diff gate: `ai-guard ci --base <ref> [--head HEAD] [--format text|json|sarif]`."""
    ci_parser = argparse.ArgumentParser(
        prog="ai-guard ci",
        description=f"AI Local Guard v{VERSION} CI / MR fallback scan gate",
    )
    ci_parser.add_argument("--base", type=str, required=True, help="Base branch or commit ref (e.g. origin/main, HEAD~1)")
    ci_parser.add_argument("--head", type=str, default="HEAD", help="Target head ref (default: HEAD)")
    ci_parser.add_argument("--dir", type=str, default=".", help="Target Git repository directory (default: .)")
    ci_parser.add_argument("--packs", type=str, default=None, help="Enabled rule packs (core,java,team; alias: common)")
    ci_parser.add_argument(
        "--format",
        choices=["text", "json", "sarif"],
        default="text",
        help="Output format (text | json | sarif, default: text)",
    )
    ci_parser.add_argument("--strict", action="store_true", help="Strict mode: also block strict_upgrade WARN rules")
    ci_parser.add_argument("--no-ignore", action="store_true", help="Ignore .guardignore rules")
    args = ci_parser.parse_args(argv)

    target_repo = os.path.abspath(args.dir)
    if not os.path.isdir(target_repo):
        print(
            f"{COLOR_RED}[ai-guard ci]{COLOR_RESET} "
            f"{t('cli.dir_not_found', 'Directory does not exist: {path}', path=target_repo)}",
            file=sys.stderr,
        )
        return 2

    git_ctx = get_git_context(target_repo)
    try:
        enabled_packs = parse_pack_selection(args.packs, repo_path=git_ctx["repo_path"])
    except ValueError as exc:
        print(f"{COLOR_RED}[ai-guard ci]{COLOR_RESET} {exc}", file=sys.stderr)
        return 2
    ignore_patterns = [] if args.no_ignore else load_guardignore(git_ctx["repo_path"])

    try:
        violations, changed_files = scan_git_diff_range(
            base_ref=args.base,
            head_ref=args.head,
            ignore_patterns=ignore_patterns,
            repo_path=git_ctx["repo_path"],
            enabled_packs=enabled_packs,
        )
    except RuntimeError as exc:
        print(f"{COLOR_RED}[ai-guard ci]{COLOR_RESET} {exc}", file=sys.stderr)
        return 2

    blocking, warns = _split_blocking(violations, strict=args.strict)

    if args.format in ("json", "sarif"):
        _emit_structured_output(
            args.format,
            violations,
            blocking,
            warns,
            enabled_packs,
            repo_path=git_ctx["repo_path"],
            extra={
                "ci": {
                    "base": args.base,
                    "head": args.head,
                    "changed_files_count": len(changed_files),
                    "passed": len(blocking) == 0,
                }
            },
        )
        return 1 if blocking else 0

    if blocking:
        warn_suffix = (
            t("cli.and_warns", " and {warns} warning(s)", warns=len(warns))
            if warns
            else ""
        )
        print(
            f"\n{COLOR_RED}{COLOR_BOLD}======================================================================{COLOR_RESET}"
        )
        print(
            f"{COLOR_RED}{COLOR_BOLD}  🚫 "
            f"{t('cli.ci_blocked', '[ai-guard ci] MR/PR gate blocked ({base}..{head}): {blocking} blocking issue(s){warn_suffix}', base=args.base, head=args.head, blocking=len(blocking), warn_suffix=warn_suffix)}"
            f"{COLOR_RESET}"
        )
        print(
            f"{COLOR_RED}{COLOR_BOLD}======================================================================{COLOR_RESET}\n"
        )
        for v in violations:
            print(v)
        return 1

    if warns:
        print(
            f"\n{COLOR_YELLOW}{COLOR_BOLD}⚠️  "
            f"{t('cli.ci_warns', '[ai-guard ci] ({base}..{head}) detected {warns} non-blocking WARN(s):', base=args.base, head=args.head, warns=len(warns))}"
            f"{COLOR_RESET}\n"
        )
        for v in warns:
            print(v)
        return 0

    print(
        f"{COLOR_GREEN}✅ "
        f"{t('cli.ci_passed', '[ai-guard ci] MR/PR gate passed ({base}..{head}, {count} changed file(s) scanned).', base=args.base, head=args.head, count=len(changed_files))}"
        f"{COLOR_RESET}"
    )
    return 0


def _handle_commit_mode(
    args: argparse.Namespace,
    git_ctx: Dict[str, str],
    ignore_patterns: List[str],
    enabled_packs: Set[str],
    should_audit: bool,
) -> int:
    suppressed_violations: List[Tuple[Violation, str]] = []

    def record_suppression(v: Violation, reason: str) -> None:
        suppressed_violations.append((v, reason))

    if is_merge_commit(args.commit, repo_path=git_ctx["repo_path"]):
        if args.format in ("json", "sarif"):
            _emit_structured_output(args.format, [], [], [], enabled_packs, repo_path=git_ctx["repo_path"])
        else:
            print(
                f"{COLOR_CYAN}ℹ️  "
                f"{t('cli.merge_commit_skip', '[ai-guard] Merge commit detected ({commit}); skipping non-branch merge scan.', commit=args.commit)}"
                f"{COLOR_RESET}",
                file=sys.stderr,
            )
        return 0

    commit_violations = scan_git_commit(
        args.commit,
        ignore_patterns=ignore_patterns,
        repo_path=git_ctx["repo_path"],
        record_suppression_cb=record_suppression if should_audit else None,
        enabled_packs=enabled_packs,
    )
    commit_violations.extend(_run_branch_checkers(git_ctx, enabled_packs))

    if should_audit and suppressed_violations:
        for sv, reason in suppressed_violations:
            log_audit_events(
                "BYPASS",
                [sv],
                bypass_reason=f"INLINE_SUPPRESSION: {reason}",
                repo_path=git_ctx["repo_path"],
            )

    raw_errors = [v for v in commit_violations if v.severity == "ERROR"]
    upgraded_warns = [v for v in commit_violations if v.severity != "ERROR" and v.strict_upgrade]
    confirm_warn = os.environ.get("AI_GUARD_CONFIRM_WARN") == "1"

    if args.strict and confirm_warn and not raw_errors and upgraded_warns:
        if should_audit:
            log_audit_events(
                "BYPASS",
                upgraded_warns,
                bypass_reason="HUMAN_CONFIRMED_WARN",
                repo_path=git_ctx["repo_path"],
            )
        if args.format in ("json", "sarif"):
            _emit_structured_output(
                args.format, commit_violations, [], commit_violations, enabled_packs, repo_path=git_ctx["repo_path"]
            )
        else:
            print(
                f"{COLOR_YELLOW}"
                f"{t('cli.confirm_warn_commit_ok', '[ai-guard] ✅ Human confirmation (AI_GUARD_CONFIRM_WARN=1) detected: allowed {count} WARN(s) and logged to audit/bypasses.jsonl.', count=len(upgraded_warns))}"
                f"{COLOR_RESET}"
            )
        return 0

    blocking, warns = _split_blocking(commit_violations, strict=args.strict)

    if args.fail_on_error and not args.strict:
        if blocking:
            if should_audit:
                log_audit_events(
                    "BYPASS",
                    commit_violations,
                    bypass_reason="GIT_NO_VERIFY",
                    repo_path=git_ctx["repo_path"],
                )
            if args.format in ("json", "sarif"):
                _emit_structured_output(
                    args.format, commit_violations, blocking, warns, enabled_packs, repo_path=git_ctx["repo_path"]
                )
            else:
                warn_suffix = (
                    t("cli.and_warns", " and {warns} warning(s)", warns=len(warns))
                    if warns
                    else ""
                )
                print(
                    f"\n{COLOR_RED}{COLOR_BOLD}======================================================================{COLOR_RESET}"
                )
                print(
                    f"{COLOR_RED}{COLOR_BOLD}  🚫 "
                    f"{t('cli.commit_blocked', '[ai-guard] Redline blocked! Commit ({commit}) has {blocking} redline violation(s){warn_suffix}', commit=args.commit, blocking=len(blocking), warn_suffix=warn_suffix)}"
                    f"{COLOR_RESET}"
                )
                print(
                    f"{COLOR_RED}{COLOR_BOLD}======================================================================{COLOR_RESET}\n"
                )
                for v in commit_violations:
                    print(v)
            return 1
        elif warns:
            if args.format in ("json", "sarif"):
                _emit_structured_output(
                    args.format, commit_violations, [], warns, enabled_packs, repo_path=git_ctx["repo_path"]
                )
            else:
                print(
                    f"\n{COLOR_YELLOW}{COLOR_BOLD}======================================================================{COLOR_RESET}"
                )
                print(
                    f"{COLOR_YELLOW}{COLOR_BOLD}  ⚠️  "
                    f"{t('cli.commit_warn_only', '[ai-guard advisory] Commit ({commit}) has {warns} warning(s) (allowed)', commit=args.commit, warns=len(warns))}"
                    f"{COLOR_RESET}"
                )
                print(
                    f"{COLOR_YELLOW}{COLOR_BOLD}======================================================================{COLOR_RESET}\n"
                )
                for v in warns:
                    print(v)
            return 0
        elif args.format in ("json", "sarif"):
            _emit_structured_output(args.format, [], [], [], enabled_packs, repo_path=git_ctx["repo_path"])
        return 0

    if commit_violations:
        if should_audit:
            log_audit_events(
                "BYPASS",
                commit_violations,
                bypass_reason="GIT_NO_VERIFY",
                repo_path=git_ctx["repo_path"],
            )
        if args.format in ("json", "sarif"):
            _emit_structured_output(
                args.format, commit_violations, blocking, warns, enabled_packs, repo_path=git_ctx["repo_path"]
            )
        else:
            print(
                f"\n{COLOR_YELLOW}{COLOR_BOLD}======================================================================{COLOR_RESET}"
            )
            print(
                f"{COLOR_YELLOW}{COLOR_BOLD}  ⚠️  "
                f"{t('cli.post_commit_audit_title', '[ai-guard audit alert] Commit ({commit}) contains redline or warning code!', commit=args.commit)}"
                f"{COLOR_RESET}"
            )
            print(
                f"{COLOR_YELLOW}{COLOR_BOLD}======================================================================{COLOR_RESET}"
            )
            print(
                f"{COLOR_YELLOW}  {t('cli.post_commit_audit_bypass', 'This commit bypassed pre-commit checks (via git commit --no-verify).')}{COLOR_RESET}"
            )
            print(
                f"{COLOR_YELLOW}  {t('cli.post_commit_audit_logged', 'Logged {count} violation(s) to audit/bypasses.jsonl for compliance audit.', count=len(commit_violations))}{COLOR_RESET}\n"
            )
            for v in commit_violations:
                print(v)
        if args.strict and blocking:
            return 1
    elif args.format in ("json", "sarif"):
        _emit_structured_output(args.format, [], [], [], enabled_packs, repo_path=git_ctx["repo_path"])
    return 0


def _check_critical_staged_advisories(repo_path: str) -> List[Violation]:
    """Emit non-blocking WARN violations for staged critical-path guardrail thresholds (B2)."""
    try:
        from guard_lib.hygiene.critical_paths import check_staged_critical_paths

        return check_staged_critical_paths(repo_path)
    except Exception as exc:
        return fail_open("cli.critical_staged_advisories", exc, default=[])


def main(argv: Optional[List[str]] = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)

    if raw_argv and raw_argv[0] == "doctor":
        doc_parser = argparse.ArgumentParser(description=f"AI Local Guard v{VERSION} doctor")
        doc_parser.add_argument("--json", action="store_true", help="Output diagnostics as JSON")
        doc_parser.add_argument("--format", choices=["text", "json"], default="text", help="Output format (default: text)")
        doc_args = doc_parser.parse_args(raw_argv[1:])
        fmt = "json" if doc_args.json or doc_args.format == "json" else "text"
        return run_doctor(fmt)

    if raw_argv and raw_argv[0] == "ci":
        return run_ci_subcommand(raw_argv[1:])

    parser = argparse.ArgumentParser(
        description=f"AI Local Guard v{VERSION} - All-language AI coding governance and quality defense scanner"
    )
    parser.add_argument("--staged", action="store_true", help="Scan Git staged changes (pre-commit mode)")
    parser.add_argument("--commit", type=str, help="Scan a specific commit (post-commit audit against --no-verify)")
    parser.add_argument("--file", type=str, help="Scan a single file")
    parser.add_argument("--dir", type=str, help="Scan an entire directory")
    parser.add_argument("--branch", type=str, help="Specify current Git branch name (for testing/override)")
    parser.add_argument("--packs", type=str, help="Enabled rule packs (comma-separated: core,java,team or alias common; default: auto/all)")
    parser.add_argument("--list-packs", action="store_true", help="List all core/language/team rule packs and rule IDs")
    parser.add_argument(
        "--format",
        choices=["text", "json", "sarif"],
        default="text",
        help="Output format (text | json | sarif, default: text)",
    )
    parser.add_argument("--skip-env-check", action="store_true", help="Ignore SKIP_GUARD environment variable")
    parser.add_argument("--no-audit", action="store_true", help="Skip writing audit logs (for tests/self-checks)")
    parser.add_argument("--no-ignore", action="store_true", help="Ignore .guardignore rules")
    parser.add_argument("--strict", action="store_true", help="Strict mode: treat strict_upgrade WARN rules as blocking ERRORs")
    parser.add_argument("--fail-on-error", action="store_true", help="In commit mode, fail only on ERROR redlines and allow WARN")
    parser.add_argument("--doctor", action="store_true", help="Diagnose ai-guard runtime environment and configuration health")
    parser.add_argument("--print-lang", action="store_true", help="Print detected local machine output language (zh or en)")
    args = parser.parse_args(raw_argv)

    if args.print_lang:
        print(detect_lang())
        return 0

    if args.doctor:
        return run_doctor("json" if args.format == "json" else "text")

    if args.list_packs:
        return _print_packs("json" if args.format == "json" else "text", repo_path=args.dir or os.getcwd())

    target_repo = os.getcwd()
    if args.dir:
        target_repo = os.path.abspath(args.dir)
    elif args.file:
        target_repo = os.path.abspath(os.path.dirname(args.file))

    git_ctx = get_git_context(target_repo)
    if args.branch:
        git_ctx = dict(git_ctx)
        git_ctx["branch"] = args.branch

    try:
        enabled_packs = parse_pack_selection(args.packs, repo_path=git_ctx["repo_path"])
    except ValueError as e:
        print(f"{COLOR_RED}[ai-guard]{COLOR_RESET} {e}", file=sys.stderr)
        return 2

    ignore_patterns = [] if args.no_ignore else load_guardignore(git_ctx["repo_path"])
    is_hook_mode = args.staged or bool(args.commit)
    should_audit = is_hook_mode and not args.no_audit

    # 1. post-commit / pre-push commit scan mode
    if args.commit:
        return _handle_commit_mode(args, git_ctx, ignore_patterns, enabled_packs, should_audit)

    # 2. Check SKIP_GUARD env var (anti-bypass protection for non-TTY AI sessions)
    is_bypass_mode = not args.skip_env_check and os.environ.get("SKIP_GUARD") == "1"
    if is_bypass_mode:
        try:
            is_tty = sys.stdout.isatty() or sys.stderr.isatty() or sys.stdin.isatty()
        except Exception as exc:
            is_tty = bool(fail_open("cli.isatty", exc, default=False))

        if not is_tty and os.environ.get("SKIP_GUARD_FORCE") != "1":
            print(
                f"\n{COLOR_RED}{COLOR_BOLD}🚫 "
                f"{t('cli.bypass_non_tty_title', '[ai-guard security block] Bypass rejected: non-interactive terminal detected. AI agents must not disable guardrails!')}"
                f"{COLOR_RESET}",
                file=sys.stderr,
            )
            print(
                f"{COLOR_RED}{t('cli.bypass_non_tty_hint', 'Read the reported violations and fix the code directly. Redlines must be fixed properly.')}{COLOR_RESET}\n",
                file=sys.stderr,
            )
            return 1

    suppressed_violations: List[Tuple[Violation, str]] = []

    def record_suppression(v: Violation, reason: str) -> None:
        suppressed_violations.append((v, reason))

    violations: List[Violation] = []
    if args.staged:
        conflict_state = detect_git_conflict_state(git_ctx["repo_path"])
        if conflict_state:
            if args.format in ("json", "sarif"):
                _emit_structured_output(args.format, [], [], [], enabled_packs, repo_path=git_ctx["repo_path"])
            else:
                print(
                    f"{COLOR_CYAN}ℹ️  "
                    f"{t('cli.conflict_skip', '[ai-guard] Conflict resolution / branch integration in progress ({state}); skipping scan.', state=conflict_state)}"
                    f"{COLOR_RESET}",
                    file=sys.stderr,
                )
            return 0
        violations = scan_git_staged(
            ignore_patterns=ignore_patterns,
            repo_path=git_ctx["repo_path"],
            record_suppression_cb=record_suppression if should_audit else None,
            enabled_packs=enabled_packs,
        )
        violations.extend(
            collect_staged_design_signals(
                git_ctx["repo_path"],
                ignore_patterns=ignore_patterns,
                existing_violations=violations,
            )
        )
        violations.extend(_check_critical_staged_advisories(git_ctx["repo_path"]))
        violations.extend(_run_branch_checkers(git_ctx, enabled_packs))
    elif args.file:
        violations = scan_file(
            args.file,
            ignore_patterns=ignore_patterns,
            repo_path=git_ctx["repo_path"],
            record_suppression_cb=record_suppression if should_audit else None,
            enabled_packs=enabled_packs,
        )
        if args.branch:
            violations.extend(_run_branch_checkers(git_ctx, enabled_packs))
    elif args.dir:
        violations = scan_directory(
            args.dir,
            ignore_patterns=ignore_patterns,
            record_suppression_cb=record_suppression if should_audit else None,
            enabled_packs=enabled_packs,
        )
        if args.branch:
            violations.extend(_run_branch_checkers(git_ctx, enabled_packs))
    else:
        if os.path.exists(".git"):
            conflict_state = detect_git_conflict_state(git_ctx["repo_path"])
            if conflict_state:
                if args.format in ("json", "sarif"):
                    _emit_structured_output(args.format, [], [], [], enabled_packs, repo_path=git_ctx["repo_path"])
                else:
                    print(
                        f"{COLOR_CYAN}ℹ️  "
                        f"{t('cli.conflict_skip', '[ai-guard] Conflict resolution / branch integration in progress ({state}); skipping scan.', state=conflict_state)}"
                        f"{COLOR_RESET}",
                        file=sys.stderr,
                    )
                return 0
            violations = scan_git_staged(
                ignore_patterns=ignore_patterns,
                repo_path=git_ctx["repo_path"],
                record_suppression_cb=record_suppression if should_audit else None,
                enabled_packs=enabled_packs,
            )
            violations.extend(
                collect_staged_design_signals(
                    git_ctx["repo_path"],
                    ignore_patterns=ignore_patterns,
                    existing_violations=violations,
                )
            )
            violations.extend(_check_critical_staged_advisories(git_ctx["repo_path"]))
            violations.extend(_run_branch_checkers(git_ctx, enabled_packs))
        else:
            violations = scan_directory(
                ".",
                ignore_patterns=ignore_patterns,
                record_suppression_cb=record_suppression if should_audit else None,
                enabled_packs=enabled_packs,
            )
            if args.branch:
                violations.extend(_run_branch_checkers(git_ctx, enabled_packs))

    if should_audit and suppressed_violations:
        for sv, reason in suppressed_violations:
            log_audit_events(
                "BYPASS",
                [sv],
                bypass_reason=f"INLINE_SUPPRESSION: {reason}",
                repo_path=git_ctx["repo_path"],
            )

    if is_bypass_mode:
        if violations:
            if should_audit:
                log_audit_events(
                    "BYPASS",
                    violations,
                    bypass_reason="SKIP_GUARD=1",
                    repo_path=git_ctx["repo_path"],
                )
            print(
                f"{COLOR_YELLOW}"
                f"{t('cli.skip_guard_logged', '[ai-guard] SKIP_GUARD=1 detected: commit allowed and {count} violation(s) logged to audit/bypasses.jsonl.', count=len(violations))}"
                f"{COLOR_RESET}"
            )
        else:
            print(
                f"{COLOR_YELLOW}"
                f"{t('cli.skip_guard_clean', '[ai-guard] SKIP_GUARD=1 detected: no violations found, commit allowed.')}"
                f"{COLOR_RESET}"
            )
        return 0

    raw_errors = [v for v in violations if v.severity == "ERROR"]
    upgraded_warns = [v for v in violations if v.severity != "ERROR" and v.strict_upgrade]
    confirm_warn = os.environ.get("AI_GUARD_CONFIRM_WARN") == "1"

    if args.strict and confirm_warn and not raw_errors and upgraded_warns:
        if should_audit:
            log_audit_events(
                "BYPASS",
                upgraded_warns,
                bypass_reason="HUMAN_CONFIRMED_WARN",
                repo_path=git_ctx["repo_path"],
            )
        if args.format in ("json", "sarif"):
            _emit_structured_output(
                args.format, violations, [], violations, enabled_packs, repo_path=git_ctx["repo_path"]
            )
        else:
            print(
                f"{COLOR_YELLOW}"
                f"{t('cli.confirm_warn_staged_ok', '[ai-guard] ✅ Human confirmation (AI_GUARD_CONFIRM_WARN=1) detected: allowed {count} WARN(s) and logged to audit/bypasses.jsonl (ERROR redlines cannot be bypassed).', count=len(upgraded_warns))}"
                f"{COLOR_RESET}"
            )
        return 0

    error_violations, warn_violations = _split_blocking(violations, strict=args.strict)

    if args.format in ("json", "sarif"):
        _emit_structured_output(
            args.format, violations, error_violations, warn_violations, enabled_packs, repo_path=git_ctx["repo_path"]
        )
        return 1 if error_violations else 0

    if error_violations:
        if should_audit:
            log_audit_events("INTERCEPT", violations, repo_path=git_ctx["repo_path"])
        if not raw_errors:
            print(
                f"\n{COLOR_YELLOW}{COLOR_BOLD}======================================================================{COLOR_RESET}"
            )
            print(
                f"{COLOR_YELLOW}{COLOR_BOLD}  🚫 "
                f"{t('cli.warn_strict_blocked', '[ai-guard] WARN hard-blocked (fix or confirm before committing): {count} warning(s) detected', count=len(error_violations))}"
                f"{COLOR_RESET}"
            )
            print(
                f"{COLOR_YELLOW}{COLOR_BOLD}======================================================================{COLOR_RESET}\n"
            )
            for v in violations:
                print(v)
            print(f"{COLOR_YELLOW}💡 {t('cli.dev_guidance', 'Developer guidance')}:{COLOR_RESET}")
            print(f"  1. {t('cli.warn_guide_1', 'Prefer fixing the warnings in place (trim trivial tests, add rollbackFor, reuse EnvUtil);')}")
            print(f"  2. {t('cli.warn_guide_2', 'If intentionally retained, show all warnings to the developer for explicit confirmation, then run:')}")
            print(f"     {t('cli.warn_guide_3', 'AI_GUARD_CONFIRM_WARN=1 git commit ...  (or inline // guard:ignore <RULE>: <reason>)')}\n")
            return 1

        warn_suffix = (
            t("cli.and_warns", " and {warns} warning(s)", warns=len(warn_violations))
            if warn_violations
            else ""
        )
        print(
            f"\n{COLOR_RED}{COLOR_BOLD}======================================================================{COLOR_RESET}"
        )
        print(
            f"{COLOR_RED}{COLOR_BOLD}  🚫 "
            f"{t('cli.error_blocked', '[ai-guard] Security redline blocked! Detected {errors} violation(s){warn_suffix}', errors=len(error_violations), warn_suffix=warn_suffix)}"
            f"{COLOR_RESET}"
        )
        print(
            f"{COLOR_RED}{COLOR_BOLD}======================================================================{COLOR_RESET}\n"
        )
        for v in violations:
            print(v)
        print(f"{COLOR_YELLOW}💡 {t('cli.dev_guidance', 'Developer guidance')}:{COLOR_RESET}")
        print(f"  1. {t('cli.err_guide_1', 'Read the violation details above and fix the code directly (remove FOR UPDATE, use javax.*, fix timestamps, etc.);')}")
        print(f"  2. {t('cli.err_guide_2', 'Critical redlines (explicit DB locks, tx isolation, etc.) have no exceptions and must never be bypassed;')}")
        print(f"  3. {t('cli.err_guide_3', 'Fix all violations thoroughly instead of forcing unauthorized commits.')}\n")
        return 1

    if warn_violations:
        if should_audit:
            log_audit_events("INTERCEPT", warn_violations, repo_path=git_ctx["repo_path"])
        print(
            f"\n{COLOR_YELLOW}{COLOR_BOLD}======================================================================{COLOR_RESET}"
        )
        print(
            f"{COLOR_YELLOW}{COLOR_BOLD}  ⚠️  "
            f"{t('cli.warn_allowed', '[ai-guard advisory] Detected {count} advisory warning(s) (commit allowed)', count=len(warn_violations))}"
            f"{COLOR_RESET}"
        )
        print(
            f"{COLOR_YELLOW}{COLOR_BOLD}======================================================================{COLOR_RESET}\n"
        )
        for v in warn_violations:
            print(v)
        return 0

    if not args.staged:
        print(
            f"{COLOR_GREEN}✅ {t('cli.scan_clean', '[ai-guard] Scan complete: no violations or incident risks detected.')}{COLOR_RESET}"
        )
    return 0

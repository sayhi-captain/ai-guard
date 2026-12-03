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
    packs = list_packs(repo_path=repo_path)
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
    print(f"  📦 AI Local Guard v{VERSION} 规则包清单 (全语言核心 / 语言专项 / 团队独有)")
    print("======================================================================")
    for p in packs:
        scope_map = {
            "core": "全语言核心 [core]",
            "language": "语言专项 [language]",
            "public": "公共通用 [public]",
            "team": "团队独有 [team]",
            "local": "仓库本地 [local]",
        }
        scope_label = scope_map.get(p["scope"], p["scope"])
        print(f"\n• {COLOR_BOLD}{p['name']}{COLOR_RESET} ({scope_label}) — {p['rule_count']} 条规则")
        print(f"  说明: {p['description']}")
        for rid in p["rule_ids"] + p["branch_rules"]:
            print(f"    - {rid}")
    print("\n用法示例: ai-guard --packs core --dir .  或  AI_GUARD_PACKS=core,java,team")
    return 0


def run_doctor(fmt: str = "text") -> int:
    """检查 ai-guard 运行环境、分包加载与健康度"""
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
        description=f"AI Local Guard v{VERSION} CI / MR 兜底扫描门禁",
    )
    ci_parser.add_argument("--base", type=str, required=True, help="对比基准分支或提交 (如 origin/main, HEAD~1)")
    ci_parser.add_argument("--head", type=str, default="HEAD", help="目标提交 (默认 HEAD)")
    ci_parser.add_argument("--dir", type=str, default=".", help="目标 Git 仓库路径 (默认当前目录)")
    ci_parser.add_argument("--packs", type=str, default=None, help="启用规则包 (core,java,team；支持别名 common)")
    ci_parser.add_argument(
        "--format",
        choices=["text", "json", "sarif"],
        default="text",
        help="输出格式 (text | json | sarif，默认 text)",
    )
    ci_parser.add_argument("--strict", action="store_true", help="严格模式: strict_upgrade WARN 也阻断")
    ci_parser.add_argument("--no-ignore", action="store_true", help="忽略 .guardignore 规则")
    args = ci_parser.parse_args(argv)

    target_repo = os.path.abspath(args.dir)
    if not os.path.isdir(target_repo):
        print(f"{COLOR_RED}[ai-guard ci 错误]{COLOR_RESET} 目录不存在: {target_repo}", file=sys.stderr)
        return 2

    git_ctx = get_git_context(target_repo)
    try:
        enabled_packs = parse_pack_selection(args.packs, repo_path=git_ctx["repo_path"])
    except ValueError as exc:
        print(f"{COLOR_RED}[ai-guard ci 参数错误]{COLOR_RESET} {exc}", file=sys.stderr)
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
        print(f"{COLOR_RED}[ai-guard ci 错误]{COLOR_RESET} {exc}", file=sys.stderr)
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
        print(
            f"\n{COLOR_RED}{COLOR_BOLD}======================================================================{COLOR_RESET}"
        )
        print(
            f"{COLOR_RED}{COLOR_BOLD}  🚫 [ai-guard ci] MR/PR 门禁阻断 ({args.base}..{args.head})！"
            f"检测到 {len(blocking)} 处阻断项"
            + (f"及 {len(warns)} 处告警" if warns else "")
            + f"{COLOR_RESET}"
        )
        print(
            f"{COLOR_RED}{COLOR_BOLD}======================================================================{COLOR_RESET}\n"
        )
        for v in violations:
            print(v)
        return 1

    if warns:
        print(
            f"\n{COLOR_YELLOW}{COLOR_BOLD}⚠️  [ai-guard ci] ({args.base}..{args.head}) 检测到 {len(warns)} 处 WARN 告警 (非阻断):{COLOR_RESET}\n"
        )
        for v in warns:
            print(v)
        return 0

    print(
        f"{COLOR_GREEN}✅ [ai-guard ci] MR/PR 门禁通过 ({args.base}..{args.head}，共检查 {len(changed_files)} 个变更文件)。{COLOR_RESET}"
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
                f"{COLOR_CYAN}ℹ️  [ai-guard] 检测到合并提交 ({args.commit})，跳过非本分支合并代码的拦截检查。{COLOR_RESET}",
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
                f"{COLOR_YELLOW}[ai-guard] ✅ 检测到人工确认 (AI_GUARD_CONFIRM_WARN=1): 已放行 {len(upgraded_warns)} 处 WARN 告警并记录至 audit/bypasses.jsonl。{COLOR_RESET}"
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
                print(
                    f"\n{COLOR_RED}{COLOR_BOLD}======================================================================{COLOR_RESET}"
                )
                print(
                    f"{COLOR_RED}{COLOR_BOLD}  🚫 [ai-guard] 安全红线拦截！提交 ({args.commit}) 检测到 {len(blocking)} 处红线违规"
                    + (f"及 {len(warns)} 处规范告警" if warns else "")
                    + f"{COLOR_RESET}"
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
                    f"{COLOR_YELLOW}{COLOR_BOLD}  ⚠️  [ai-guard 规范告警] 提交 ({args.commit}) 检测到 {len(warns)} 处代码规范建议告警 (已放行){COLOR_RESET}"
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
                f"{COLOR_YELLOW}{COLOR_BOLD}  ⚠️  [ai-guard 补偿审计告警] 检测到当前提交 ({args.commit}) 含有红线或告警代码！{COLOR_RESET}"
            )
            print(
                f"{COLOR_YELLOW}{COLOR_BOLD}======================================================================{COLOR_RESET}"
            )
            print(f"{COLOR_YELLOW}  本次提交绕过了 pre-commit 检查 (使用了 git commit --no-verify)。{COLOR_RESET}")
            print(
                f"{COLOR_YELLOW}  已记录 {len(commit_violations)} 处违规数据到 audit/bypasses.jsonl 供合规审计。{COLOR_RESET}\n"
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
        doc_parser.add_argument("--json", action="store_true", help="输出 JSON 格式诊断结果")
        doc_parser.add_argument("--format", choices=["text", "json"], default="text", help="输出格式 (默认 text)")
        doc_args = doc_parser.parse_args(raw_argv[1:])
        fmt = "json" if doc_args.json or doc_args.format == "json" else "text"
        return run_doctor(fmt)

    if raw_argv and raw_argv[0] == "ci":
        return run_ci_subcommand(raw_argv[1:])

    parser = argparse.ArgumentParser(
        description=f"AI Local Guard v{VERSION} - 全语言 AI 编程治理与质量防御拦截器"
    )
    parser.add_argument("--staged", action="store_true", help="扫描 Git 暂存区 (pre-commit 模式)")
    parser.add_argument("--commit", type=str, help="扫描指定 commit (用于 post-commit 补偿审计防范 --no-verify)")
    parser.add_argument("--file", type=str, help="扫描单个文件")
    parser.add_argument("--dir", type=str, help="扫描整个项目目录")
    parser.add_argument("--branch", type=str, help="指定当前 Git 分支名 (用于测试与覆盖检测)")
    parser.add_argument("--packs", type=str, help="启用指定规则包 (逗号分隔: core,java,team 或别名 common；默认全部启用)")
    parser.add_argument("--list-packs", action="store_true", help="列出所有核心/语言/团队规则包及规则详情")
    parser.add_argument(
        "--format",
        choices=["text", "json", "sarif"],
        default="text",
        help="输出格式 (text | json | sarif，默认 text)",
    )
    parser.add_argument("--skip-env-check", action="store_true", help="忽略 SKIP_GUARD 环境变量")
    parser.add_argument("--no-audit", action="store_true", help="不写入审计日志 (测试/自检使用)")
    parser.add_argument("--no-ignore", action="store_true", help="忽略 .guardignore 配置文件")
    parser.add_argument("--strict", action="store_true", help="严格模式: 将 WARN 级别告警同样视为 ERROR 进行阻断")
    parser.add_argument("--fail-on-error", action="store_true", help="commit 模式仅在存在 ERROR 红线时返回非 0 阻断，WARN 仅告警放行")
    parser.add_argument("--doctor", action="store_true", help="诊断 ai-guard 运行环境与配置健康度")
    args = parser.parse_args(raw_argv)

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
        print(f"{COLOR_RED}[ai-guard 参数错误]{COLOR_RESET} {e}", file=sys.stderr)
        return 2

    ignore_patterns = [] if args.no_ignore else load_guardignore(git_ctx["repo_path"])
    is_hook_mode = args.staged or bool(args.commit)
    should_audit = is_hook_mode and not args.no_audit

    # 1. post-commit / pre-push commit 扫描模式
    if args.commit:
        return _handle_commit_mode(args, git_ctx, ignore_patterns, enabled_packs, should_audit)

    # 2. 检查 SKIP_GUARD 环境变量 (AI 防逃逸保护)
    is_bypass_mode = not args.skip_env_check and os.environ.get("SKIP_GUARD") == "1"
    if is_bypass_mode:
        try:
            is_tty = sys.stdout.isatty() or sys.stderr.isatty() or sys.stdin.isatty()
        except Exception as exc:
            is_tty = bool(fail_open("cli.isatty", exc, default=False))

        if not is_tty and os.environ.get("SKIP_GUARD_FORCE") != "1":
            print(
                f"\n{COLOR_RED}{COLOR_BOLD}🚫 [ai-guard 安全阻断] 拒绝绕过: 检测到非交互终端环境。AI Agent 严禁自行关闭防护！{COLOR_RESET}",
                file=sys.stderr,
            )
            print(
                f"{COLOR_RED}请就地阅读错误信息并修正违规代码。红线规则必须彻底修正。{COLOR_RESET}\n",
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
                    f"{COLOR_CYAN}ℹ️  [ai-guard] 检测到正在解决冲突/分支集成 ({conflict_state})，跳过代码拦截检查。{COLOR_RESET}",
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
                        f"{COLOR_CYAN}ℹ️  [ai-guard] 检测到正在解决冲突/分支集成 ({conflict_state})，跳过代码拦截检查。{COLOR_RESET}",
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
                f"{COLOR_YELLOW}[ai-guard] 检测到 SKIP_GUARD=1: 已放行提交，并记录了 {len(violations)} 处违规数据到 audit/bypasses.jsonl 供后续巡检。{COLOR_RESET}"
            )
        else:
            print(f"{COLOR_YELLOW}[ai-guard] 检测到 SKIP_GUARD=1: 当前代码无违规，正常放行。{COLOR_RESET}")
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
                f"{COLOR_YELLOW}[ai-guard] ✅ 检测到人工确认 (AI_GUARD_CONFIRM_WARN=1): 已放行 {len(upgraded_warns)} 处 WARN 告警并记录至 audit/bypasses.jsonl（ERROR 红线不可通过此方式放行）。{COLOR_RESET}"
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
                f"{COLOR_YELLOW}{COLOR_BOLD}  🚫 [ai-guard] WARN 告警硬阻断（需修复或经人为确认后提交）！检测到 {len(error_violations)} 处规范/质量告警{COLOR_RESET}"
            )
            print(
                f"{COLOR_YELLOW}{COLOR_BOLD}======================================================================{COLOR_RESET}\n"
            )
            for v in violations:
                print(v)
            print(f"{COLOR_YELLOW}💡 开发者处置指引:{COLOR_RESET}")
            print("  1. 优先就地修复上述告警（如精简无意义单测、补充 rollbackFor、复用 EnvUtil）；")
            print("  2. 若确需保留，必须先向开发者完整展示上述告警明细并获人工明确确认，随后执行:")
            print("     AI_GUARD_CONFIRM_WARN=1 git commit ...  （或使用行级 // guard:ignore <RULE>: <原因>）\n")
            return 1

        print(
            f"\n{COLOR_RED}{COLOR_BOLD}======================================================================{COLOR_RESET}"
        )
        print(
            f"{COLOR_RED}{COLOR_BOLD}  🚫 [ai-guard] 安全红线已拦截！检测到 {len(error_violations)} 处红线违规"
            + (f"及 {len(warn_violations)} 处规范告警" if warn_violations else "")
            + f"{COLOR_RESET}"
        )
        print(
            f"{COLOR_RED}{COLOR_BOLD}======================================================================{COLOR_RESET}\n"
        )
        for v in violations:
            print(v)
        print(f"{COLOR_YELLOW}💡 开发者处置指引:{COLOR_RESET}")
        print("  1. 必须就地阅读上述报错信息并纠正违规代码（如移除 FOR UPDATE、使用 javax、修正时间戳等）；")
        print("  2. 关键红线（如全场景禁止显式数据库锁、事务隔离级别等）绝无例外，严禁使用任何绕过手段；")
        print("  3. 所有违规代码必须彻底修复，严禁在未授权情况下强行提交。\n")
        return 1

    if warn_violations:
        if should_audit:
            log_audit_events("INTERCEPT", warn_violations, repo_path=git_ctx["repo_path"])
        print(
            f"\n{COLOR_YELLOW}{COLOR_BOLD}======================================================================{COLOR_RESET}"
        )
        print(
            f"{COLOR_YELLOW}{COLOR_BOLD}  ⚠️  [ai-guard 规范告警] 检测到 {len(warn_violations)} 处代码规范建议告警 (已放行提交){COLOR_RESET}"
        )
        print(
            f"{COLOR_YELLOW}{COLOR_BOLD}======================================================================{COLOR_RESET}\n"
        )
        for v in warn_violations:
            print(v)
        return 0

    if not args.staged:
        print(f"{COLOR_GREEN}✅ [ai-guard] 检查完毕，未发现违规或历史故障隐患代码。{COLOR_RESET}")
    return 0

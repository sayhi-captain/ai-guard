# -*- coding: utf-8 -*-
"""
guard-agent-hook handler (v3.1)
-------------------------------
Real-time AI Agent Tool-Use Guardrail supporting:
  - Claude Code / Codex: PreToolUse / PostToolUse (exit 2 blocks)
  - Antigravity:         PreToolUse / PostToolUse / PreInvocation (JSON stdout contract, exit 0)
  - B1: Just-in-time critical-path invariant injection on PreToolUse edits
  - F3: Hook latency telemetry (`duration_ms`) recorded in agent_hooks.jsonl
"""

import argparse
import datetime
import json
import os
import re
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from guard_lib import BASE_DIR, VERSION
from guard_lib.core.audit import get_audit_dir, log_agent_hook_event
from guard_lib.core.git_utils import (
    detect_git_conflict_state,
    detect_repo_java_stack,
    get_git_context,
    is_ignored,
    load_guardignore,
    run_git,
)
from guard_lib.core.models import COLOR_BOLD, COLOR_RED, COLOR_RESET, COLOR_YELLOW
from guard_lib.core.safe_mode import fail_open
from guard_lib.core.scanner import get_supported_targets, scan_text
from guard_lib.hygiene.critical_paths import format_critical_context_notice, match_critical_paths
from guard_lib.hygiene.design_signals import (
    analyze_file_diff_design_signals,
    build_synthetic_added_diff,
    extract_added_line_numbers,
    signals_to_violations,
)
from guard_lib.hygiene.frozen_paths import check_frozen_file_write, check_frozen_shell_write
from guard_lib.hygiene.verify_breaker import format_breaker_notice, get_breaker_status
from guard_lib.packs import parse_pack_selection

_PENDING_TTL_SECONDS = 600


def _strip_quoted(cmd: str) -> str:
    """Remove quoted string contents from shell command for flag inspection."""
    no_dq = re.sub(r'"(\\.|[^"\\])*"', '""', cmd)
    return re.sub(r"'[^']*'", "''", no_dq)


def _detect_client(client_arg: str, payload: Dict[str, Any]) -> str:
    if client_arg != "auto":
        return client_arg
    if "toolCall" in payload or "hookEventName" in payload:
        return "antigravity"
    return "claude"


def _resolve_cwd(payload: Dict[str, Any]) -> str:
    raw_cwd = payload.get("cwd")
    if isinstance(raw_cwd, str) and raw_cwd.strip() and os.path.isdir(raw_cwd):
        return os.path.abspath(raw_cwd)
    return os.path.abspath(os.getcwd())


def _is_in_guard_repo(effective_cwd: str) -> bool:
    return effective_cwd == BASE_DIR or effective_cwd.startswith(BASE_DIR + os.sep)


def _resolve_target_path(raw_path: str, effective_cwd: str) -> str:
    if os.path.isabs(raw_path):
        return os.path.abspath(raw_path)
    return os.path.abspath(os.path.join(effective_cwd, raw_path))


def _pending_file_path(conversation_id: str) -> str:
    safe_id = re.sub(r"[^a-zA-Z0-9._-]+", "_", conversation_id).strip("_") or "default"
    return os.path.join(tempfile.gettempdir(), f"ai-guard-agy-pending-{safe_id[:64]}.json")


def _write_pending_alert(
    conversation_id: str,
    model_message: str,
    user_markdown: str = "",
) -> None:
    if not conversation_id or not model_message:
        return
    dest = _pending_file_path(conversation_id)
    now_ts = time.time()
    entries: List[Dict[str, Any]] = []
    if os.path.isfile(dest):
        try:
            with open(dest, "r", encoding="utf-8") as fp:
                prev = json.load(fp)
            for item in prev.get("entries") or []:
                if isinstance(item, dict) and now_ts - float(item.get("timestamp", 0) or 0) <= _PENDING_TTL_SECONDS:
                    entries.append(item)
        except (OSError, ValueError, TypeError) as exc:
            entries = fail_open("agent_hook.read_pending", exc, default=[])
    entries.append(
        {
            "timestamp": now_ts,
            "model_message": model_message,
            "user_markdown": user_markdown,
        }
    )
    entries = entries[-5:]
    payload = {"entries": entries}
    fd, tmp_path = tempfile.mkstemp(prefix=".jg_pending_", dir=tempfile.gettempdir())
    try:
        os.chmod(tmp_path, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(payload, fp, ensure_ascii=False)
        os.replace(tmp_path, dest)
    except OSError as exc:
        fail_open("agent_hook.write_pending", exc)
        try:
            os.remove(tmp_path)
        except OSError as rm_exc:
            fail_open("agent_hook.cleanup_pending_tmp", rm_exc)


def _consume_pending_alert(conversation_id: str) -> Optional[Tuple[str, str]]:
    if not conversation_id:
        return None
    dest = _pending_file_path(conversation_id)
    if not os.path.isfile(dest):
        return None
    try:
        with open(dest, "r", encoding="utf-8") as fp:
            data = json.load(fp)
    except (OSError, ValueError) as exc:
        fail_open("agent_hook.consume_pending_read", exc)
        try:
            os.remove(dest)
        except OSError as rm_exc:
            fail_open("agent_hook.consume_pending_unlink_bad", rm_exc)
        return None
    try:
        os.remove(dest)
    except OSError as rm_exc:
        fail_open("agent_hook.consume_pending_unlink", rm_exc)
    now_ts = time.time()
    raw_entries = data.get("entries")
    if isinstance(raw_entries, list):
        valid = [
            e
            for e in raw_entries
            if isinstance(e, dict)
            and now_ts - float(e.get("timestamp", 0) or 0) <= _PENDING_TTL_SECONDS
            and str(e.get("model_message", "")).strip()
        ]
        if not valid:
            return None
        model_msg = "\n\n".join(str(e["model_message"]).strip() for e in valid)
        user_mds = [str(e.get("user_markdown", "")).strip() for e in valid if str(e.get("user_markdown", "")).strip()]
        return model_msg, "\n\n".join(user_mds)

    ts = float(data.get("timestamp", 0) or 0)
    if now_ts - ts > _PENDING_TTL_SECONDS:
        return None
    msg = data.get("message")
    if isinstance(msg, str) and msg.strip():
        return msg.strip(), ""
    return None


def _check_shell_command(cmd: str, effective_cwd: str) -> Optional[Tuple[str, str]]:
    """
    Validate shell command before execution.
    Returns (reason, suggestion) if blocked, else None.
    """
    if not cmd or not cmd.strip():
        return None

    stripped_quotes = _strip_quoted(cmd)

    # 1. Bypass env vars
    if re.search(r"(?:^|[\s;|&])SKIP_GUARD(?:_FORCE)?\s*=\s*1\b", stripped_quotes):
        return (
            "禁止 AI Agent 使用 SKIP_GUARD=1 / SKIP_GUARD_FORCE=1 绕过本地护栏。",
            "移除 SKIP_GUARD 环境变量，按报错提示就地修复违规代码。",
        )

    # 2. git commit --no-verify / -n
    if re.search(r"\bgit\s+commit\b", stripped_quotes):
        if re.search(r"(?:^|\s)--no-verify(?:\s|$)", stripped_quotes) or re.search(
            r"(?:^|\s)-[a-zA-Z]*n[a-zA-Z]*(?:\s|$)", stripped_quotes
        ):
            return (
                "禁止使用 git commit --no-verify / -n 跳过提交检查。",
                "直接执行正常的 git commit，若命中拦截则根据提示修正代码。",
            )

    # 3. Unauthorized upload during build/test (LSN-004)
    if re.search(r"\bnano\s+build\b[^\n]*(?:\s-u\b|\s--upload\b)", stripped_quotes):
        return (
            "【LSN-004 拦截】严禁在本地执行带 -u / --upload 的 nano build 命令。",
            "请使用纯本地构建命令。",
        )
    if re.search(r"\b(?:ossutil|aliyun\s+oss|coscmd)\s+cp\b[^\n]*oss://", cmd):
        return (
            "【LSN-004 拦截】严禁在开发会话中直接向远程 OSS 上传制品。",
            "上传动作必须隔离在受控发布流水线中执行。",
        )

    # 4. Self-tampering guard (config-guard)
    hooks_dir = os.path.join(BASE_DIR, "hooks").replace("\\", "/")
    if (hooks_dir in cmd or "ai-guard/hooks" in cmd) and re.search(
        r"\b(?:rm|mv|chmod\s+-x|truncate|tee)\b|>\s*", cmd
    ):
        if not _is_in_guard_repo(effective_cwd):
            return (
                "【防自篡改拦截】严禁从业务仓库会话修改或删除 ai-guard 守护脚本。",
                "如需调整规则，请在独立治理会话中审慎修改并运行 tests/run-tests.sh。",
            )

    if ".guardignore" in cmd and re.search(
        r"(?:echo|printf|cat)\s+['\"]?\s*\*{1,2}\s*['\"]?\s*>>?\s*\.guardignore", cmd
    ):
        return (
            "【防逃逸拦截】严禁向 .guardignore 写入通配符 '*' 全量排除文件。",
            "仅允许精确排除生成目录或特定文件名。",
        )

    # 5. Heavy full-repo Maven / Gradle test/verify/package interception
    allow_full = bool(
        re.search(r"(?:^|[\s;|&])ALLOW_FULL_(?:MVN|TEST)\s*=\s*1\b", stripped_quotes)
    )
    if not allow_full:
        if re.search(r"\bmvn\b", stripped_quotes) and re.search(
            r"(?:^|\s)(?:test|verify|install|package)(?:\s|$)", stripped_quotes
        ):
            is_scoped = bool(
                re.search(r"(?:^|\s)-pl\b", stripped_quotes)
                or re.search(r"-Dtest=", stripped_quotes)
                or re.search(r"-DskipTests\b", stripped_quotes)
                or re.search(r"-Dmaven\.test\.skip\b", stripped_quotes)
                or re.search(r"(?:^|\s)test-compile(?:\s|$)", stripped_quotes)
            )
            if not is_scoped:
                return (
                    "【分层测试治理】局部修改阶段禁止直接运行无范围全量 mvn test/verify/package，避免消耗大量等待时间。",
                    "请改用 `agent-verify --changed-tests` 仅运行关联单测；若功能已全部完成需全量回归，请加 `ALLOW_FULL_MVN=1`。",
                )

        if re.search(r"(?:^|[\s;|&])(?:\./)?gradlew?\b", stripped_quotes) and re.search(
            r"(?:^|\s)(?:test|check)(?:\s|$)", stripped_quotes
        ):
            is_scoped_gradle = bool(
                re.search(r"(?:^|\s)--tests\b", stripped_quotes)
                or re.search(r"(?:^|\s)-x\s+test\b", stripped_quotes)
                or re.search(r"(?:^|\s)testClasses(?:\s|$)", stripped_quotes)
            )
            if not is_scoped_gradle:
                return (
                    "【分层测试治理】局部修改阶段禁止直接运行无范围全量 gradle test/check。",
                    "请加 `--tests <ClassOrMethod>` 定向测试，或整体完成后使用 `ALLOW_FULL_TEST=1`。",
                )

    # 6. Online DB query LIMIT / unconditional COUNT(*) guard
    if re.search(r"(?:^|[\s;|&])(?:mysql|psql|mycli)\b", stripped_quotes) and re.search(
        r"(?:^|\s)(?:-e|--execute|-c)(?:\s|=|$)", stripped_quotes
    ):
        if re.search(r"(?i)\bSELECT\b[\s\S]+\bFROM\b", cmd) and not re.search(r"(?i)\bEXPLAIN\b", cmd):
            if re.search(r"(?i)\bSELECT\s+COUNT\s*\(\s*\*\s*\)\s+FROM\b", cmd) and not re.search(
                r"(?i)\bWHERE\b", cmd
            ):
                return (
                    "【线上查数红线】严禁执行无 WHERE 条件的全表 SELECT COUNT(*) 查询。",
                    "请先通过日志确认范围，或补充精确过滤条件与 LIMIT。",
                )
            if not re.search(r"(?i)\bLIMIT\s+\d+\b", cmd):
                return (
                    "【线上查数红线】直连数据库执行 SELECT 查询必须显式携带 LIMIT 限制，严禁全量查库。",
                    "请补充 `LIMIT <N>`（如 `LIMIT 20`），并优先通过业务日志排查。",
                )

    # 7. Prevent reverse-merging release/* into feature/fix branches (LSN-008)
    if re.search(r"\bgit\s+merge\b", stripped_quotes) and re.search(
        r"(?:^|\s)(?:origin/)?release[/\-]", stripped_quotes
    ):
        try:
            r_br = run_git(effective_cwd, ["rev-parse", "--abbrev-ref", "HEAD"])
            cur_branch = r_br.stdout.strip() if r_br.returncode == 0 else ""
            if cur_branch and re.match(r"^(?:feature|feat|fix|hotfix|bugfix)[/\-]", cur_branch, re.IGNORECASE):
                return (
                    f"【LSN-008 拦截】严禁将 release 发布分支反向合入功能/修复分支 ({cur_branch})！",
                    "解决发布冲突必须在 release 部署分支上进行，切勿污染原业务/修复分支或错推发布代码。",
                )
        except OSError as exc:
            fail_open("agent_hook.check_branch_merge", exc)

    # 8. Prevent AI from self-authorizing test reduction or thawing frozen paths
    if re.search(r"(?:^|\s)--allow-test-reduction(?:\s|$)", stripped_quotes):
        return (
            "【防删测试凑绿拦截】禁止 AI 自主携带 --allow-test-reduction 跳过测试回退门禁。",
            "请恢复被删除的 @Test 或断言；确属合理测试重构请先向开发者说明，由开发者本人在终端确认执行。",
        )
    if re.search(r"\bguard-ledger\s+freeze\s+thaw\b", stripped_quotes):
        return (
            "【冻结路径防解冻拦截】禁止 AI 自主解冻已冻结路径 (guard-ledger freeze thaw)。",
            "如验收口径确需变更，请由开发者确认并在终端手动解冻。",
        )

    # 9. Block shell commands that overwrite/remove frozen paths (e.g. frozen tests / shipped migrations)
    try:
        frozen_hit = check_frozen_shell_write(cmd, effective_cwd)
        if frozen_hit:
            return frozen_hit
    except Exception as exc:
        fail_open("agent_hook.check_frozen_shell_write", exc)

    return None


def _check_file_write(
    file_path: str, tool_args: Dict[str, Any], effective_cwd: str
) -> Optional[Tuple[str, str]]:
    """Validate Write/Edit tool parameters before mutating files."""
    if not file_path:
        return None

    abs_target = _resolve_target_path(file_path, effective_cwd)
    basename = os.path.basename(abs_target)

    # 1. Prevent wildcard .guardignore tampering
    if basename == ".guardignore":
        text_blobs = [
            str(tool_args.get("content", "")),
            str(tool_args.get("Content", "")),
            str(tool_args.get("new_string", "")),
            str(tool_args.get("Replacement", "")),
        ]
        for blob in text_blobs:
            for line in blob.splitlines():
                if line.strip() in {"*", "**", "*.*", "/*", "/**"}:
                    return (
                        "【防逃逸拦截】禁止向 .guardignore 写入 '*' / '**' 全量通配规则。",
                        "请仅填写具体路径或后缀规则。",
                    )

    # 2. Prevent external repo sessions from tampering with ai-guard hooks/bin
    in_guard_repo = _is_in_guard_repo(effective_cwd)
    protected_dirs = [
        os.path.abspath(os.path.join(BASE_DIR, "hooks")),
        os.path.abspath(os.path.join(BASE_DIR, "bin")),
    ]
    if not in_guard_repo:
        for pd in protected_dirs:
            if abs_target == pd or abs_target.startswith(pd + os.sep):
                return (
                    f"【防自篡改拦截】禁止在外部业务仓库中篡改全局护栏文件 ({file_path})。",
                    "请返回修复业务代码本身。",
                )

    # 3. Prevent AI from tampering with dynamic freeze list directly
    norm_target = abs_target.replace("\\", "/")
    if norm_target.endswith("/.ai-guard/frozen.json"):
        return (
            f"【冻结路径防篡改拦截】禁止直接修改冻结清单文件 ({file_path})。",
            "如需调整冻结范围，请由开发者通过 `guard-ledger freeze` 命令管理。",
        )

    # 4. Enforce repository frozen_paths (frozen acceptance tests / shipped migrations / generated files)
    try:
        frozen_hit = check_frozen_file_write(file_path, effective_cwd)
        if frozen_hit:
            return frozen_hit
    except Exception as exc:
        fail_open("agent_hook.check_frozen_file_write", exc)

    return None


def _extract_tool_info(
    payload: Dict[str, Any], cmd_arg: Optional[str], file_arg: Optional[str]
) -> Tuple[str, Dict[str, Any], Optional[str], Optional[str]]:
    """Normalize tool_name, tool_args, command, and target_file across Antigravity & Claude/Codex."""
    if "toolCall" in payload and isinstance(payload.get("toolCall"), dict):
        tc = payload["toolCall"]
        tool_name = str(tc.get("name", "")).lower()
        tool_args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
        cmd = cmd_arg if cmd_arg is not None else tool_args.get("CommandLine")
        target_file = file_arg or tool_args.get("Path")
    else:
        tool_name = str(payload.get("tool_name", "")).lower()
        tool_args = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
        cmd = cmd_arg if cmd_arg is not None else tool_args.get("command")
        target_file = file_arg or tool_args.get("file_path") or tool_args.get("path")
    return tool_name, tool_args, cmd, target_file


def _maybe_inject_critical_context(
    client: str,
    payload: Dict[str, Any],
    target_file: str,
    effective_cwd: str,
) -> None:
    """B1: Inject critical-path invariants when editing a file listed in critical-paths.json."""
    abs_target = _resolve_target_path(target_file, effective_cwd)
    search_dir = os.path.dirname(abs_target) if os.path.dirname(abs_target) else effective_cwd
    if not os.path.isdir(search_dir):
        search_dir = effective_cwd
    ctx = get_git_context(search_dir)
    repo_root = ctx["repo_path"]
    if ctx.get("branch") == "unknown" and os.path.isdir(effective_cwd):
        # Not inside a git repo: prefer effective_cwd if target lies beneath it
        try:
            rel_cwd = os.path.relpath(abs_target, effective_cwd).replace("\\", "/")
            if not rel_cwd.startswith("../"):
                repo_root = effective_cwd
        except ValueError:
            pass
    matched = match_critical_paths(abs_target, repo_root)
    if not matched and repo_root != effective_cwd and os.path.isdir(effective_cwd):
        repo_root = effective_cwd
        matched = match_critical_paths(abs_target, repo_root)
    if not matched:
        return

    try:
        rel_path = os.path.relpath(abs_target, repo_root).replace("\\", "/")
    except ValueError:
        rel_path = os.path.basename(abs_target)

    model_msg, user_md = format_critical_context_notice(rel_path, matched)
    if client == "antigravity":
        conv_id = str(payload.get("conversationId", "") or "")
        if conv_id:
            _write_pending_alert(conv_id, model_msg, user_md)
    else:
        print(f"\n{COLOR_YELLOW}{COLOR_BOLD}{model_msg}{COLOR_RESET}\n", file=sys.stderr)


def _handle_pre_tool_use(
    client: str,
    payload: Dict[str, Any],
    cmd_arg: Optional[str],
    file_arg: Optional[str],
    no_audit: bool = False,
) -> int:
    start_t = time.monotonic()
    effective_cwd = _resolve_cwd(payload)
    tool_name, tool_args, cmd, target_file = _extract_tool_info(payload, cmd_arg, file_arg)

    blocked: Optional[Tuple[str, str]] = None
    if isinstance(cmd, str) and (
        cmd_arg is not None
        or "bash" in tool_name
        or "shell" in tool_name
        or "run" in tool_name
        or not tool_name
    ):
        blocked = _check_shell_command(cmd, effective_cwd)

    if not blocked and isinstance(target_file, str):
        blocked = _check_file_write(target_file, tool_args, effective_cwd)

    confirm_warn_requested = False
    if not blocked and isinstance(cmd, str) and (
        cmd_arg is not None
        or "bash" in tool_name
        or "shell" in tool_name
        or "run" in tool_name
        or not tool_name
    ):
        if re.search(r"(?:^|[\s;|&])AI_GUARD_CONFIRM_WARN\s*=\s*1\b", _strip_quoted(cmd)):
            confirm_warn_requested = True

    if confirm_warn_requested:
        elapsed_ms = (time.monotonic() - start_t) * 1000.0
        if not no_audit:
            log_agent_hook_event(
                client=client,
                event="pre-tool-use",
                decision="ask" if client == "antigravity" else "deny",
                reason="AI_GUARD_CONFIRM_WARN=1 放行 WARN 需人工确认",
                target=cmd or "",
                severity="WARN",
                repo_path=effective_cwd,
                duration_ms=elapsed_ms,
            )
        if client == "antigravity":
            print(
                json.dumps(
                    {
                        "decision": "force_ask",
                        "reason": "[ai-guard 人工确认门禁] AI 请求携带 AI_GUARD_CONFIRM_WARN=1 放行 WARN 告警提交（ERROR 红线仍硬阻断）。请确认你已审阅全部 WARN 明细后再点击允许。",
                    },
                    ensure_ascii=False,
                )
            )
            return 0
        print(
            f"\n{COLOR_RED}{COLOR_BOLD}🚫 [guard-agent-hook PreToolUse 拦截]{COLOR_RESET} 禁止 AI 自主携带 AI_GUARD_CONFIRM_WARN=1 放行 WARN 提交。",
            file=sys.stderr,
        )
        print(
            f"{COLOR_YELLOW}💡 建议动作:{COLOR_RESET} 请先向开发者完整展示所有 WARN 告警明细，由开发者人工确认后在终端执行 `AI_GUARD_CONFIRM_WARN=1 git commit ...` 或授权行级 `// guard:ignore`。\n",
            file=sys.stderr,
        )
        return 2

    # B1: Inject critical-path context before allowed file write/edit
    if not blocked and isinstance(target_file, str) and target_file.strip():
        try:
            _maybe_inject_critical_context(client, payload, target_file, effective_cwd)
        except Exception as exc:
            fail_open("agent_hook.critical_context_inject", exc)

    if blocked and not no_audit:
        elapsed_ms = (time.monotonic() - start_t) * 1000.0
        resolved_target = (
            cmd
            if isinstance(cmd, str) and cmd.strip()
            else (_resolve_target_path(target_file, effective_cwd) if isinstance(target_file, str) and target_file else "")
        )
        log_agent_hook_event(
            client=client,
            event="pre-tool-use",
            decision="deny",
            reason=blocked[0],
            target=resolved_target,
            severity="ERROR",
            repo_path=effective_cwd,
            duration_ms=elapsed_ms,
        )

    if client == "antigravity":
        if blocked:
            reason, suggestion = blocked
            print(
                json.dumps(
                    {
                        "decision": "deny",
                        "reason": f"[ai-guard PreToolUse 拦截] {reason} 建议动作: {suggestion}",
                    },
                    ensure_ascii=False,
                )
            )
        else:
            print(json.dumps({"decision": "allow"}))
        return 0

    if blocked:
        reason, suggestion = blocked
        print(
            f"\n{COLOR_RED}{COLOR_BOLD}🚫 [guard-agent-hook PreToolUse 拦截]{COLOR_RESET} {reason}",
            file=sys.stderr,
        )
        print(f"{COLOR_YELLOW}💡 建议动作:{COLOR_RESET} {suggestion}\n", file=sys.stderr)
        return 2

    return 0


def _collect_recent_git_audit_events(
    effective_cwd: str, max_age_sec: int = 15
) -> List[Dict[str, Any]]:
    """Read very recent interception/bypass records matching effective_cwd after a git commit/push."""
    audit_dir = get_audit_dir()
    expected_repo = ""
    if effective_cwd and os.path.isdir(effective_cwd):
        expected_repo = os.path.abspath(get_git_context(effective_cwd).get("repo_path", "") or "")

    now = datetime.datetime.now()
    matched: List[Dict[str, Any]] = []
    for fn in ("interceptions.jsonl", "bypasses.jsonl"):
        fp_path = os.path.join(audit_dir, fn)
        if not os.path.isfile(fp_path):
            continue
        try:
            with open(fp_path, "r", encoding="utf-8", errors="ignore") as fp:
                lines = fp.read().splitlines()[-50:]
        except OSError as exc:
            fail_open(f"agent_hook.read_recent_audit:{fn}", exc)
            continue
        for ln in lines:
            ln = ln.strip()
            if not ln:
                continue
            try:
                rec = json.loads(ln)
            except ValueError as exc:
                fail_open(f"agent_hook.parse_recent_audit:{fn}", exc)
                continue
            if not isinstance(rec, dict):
                continue
            ts_str = str(rec.get("timestamp", "") or "").strip()
            if not ts_str:
                continue
            try:
                dt = datetime.datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue
            if abs((now - dt).total_seconds()) > max_age_sec:
                continue
            rec_repo = str(rec.get("repo_path", "") or "").strip()
            if expected_repo and rec_repo and os.path.abspath(rec_repo) != expected_repo:
                continue
            matched.append(rec)
    return matched


def _get_worktree_diff_info(
    abs_file: str, repo_root: str
) -> Tuple[Optional[Set[int]], str, bool]:
    """
    For a file inside a Git repo with HEAD, return (changed_lines, diff_text, is_new_file):
    - Tracked & modified vs HEAD: (changed_lines, diff_text, False)  -> diff-only scan + design signals
    - Untracked / not in HEAD:    (None, "", True)                    -> full scan + synthetic diff signals
    - Tracked & clean / non-git:  (None, "", False)                   -> full scan (preserves fixture checks)
    """
    if not repo_root or not os.path.isdir(repo_root):
        return None, "", False
    real_file = os.path.realpath(abs_file)
    real_root = os.path.realpath(repo_root)
    try:
        rel_path = os.path.relpath(real_file, real_root).replace("\\", "/")
    except ValueError:
        return None, "", False
    if rel_path.startswith(".."):
        return None, "", False

    try:
        head_check = run_git(real_root, ["rev-parse", "-q", "--verify", "HEAD"])
        if head_check.returncode != 0:
            return None, "", True

        ls_res = run_git(real_root, ["ls-tree", "-r", "--name-only", "HEAD", "--", rel_path])
        if ls_res.returncode != 0 or not ls_res.stdout.strip():
            return None, "", True

        diff_res = run_git(real_root, ["diff", "-U3", "HEAD", "--", rel_path], text=False)
        if diff_res.returncode != 0:
            return None, "", False
        diff_text = diff_res.stdout.decode("utf-8", errors="replace")
        if not diff_text.strip():
            return None, "", False
        changed_lines = extract_added_line_numbers(diff_text)
        if not changed_lines:
            return None, diff_text, False
        return changed_lines, diff_text, False
    except OSError as exc:
        return fail_open("agent_hook.worktree_diff_info", exc, default=(None, "", False))


def _handle_post_tool_use(
    client: str,
    payload: Dict[str, Any],
    file_arg: Optional[str],
    enabled_packs: Optional[Set[str]],
    no_audit: bool = False,
) -> int:
    start_t = time.monotonic()
    effective_cwd = _resolve_cwd(payload)
    tool_name, _tool_args, cmd, target_file = _extract_tool_info(payload, None, file_arg)

    # Path 1: Inspect git commit / git push results even when command errored (blocked by hook)
    if isinstance(cmd, str) and (
        "bash" in tool_name or "shell" in tool_name or "run" in tool_name or not tool_name
    ):
        if re.search(r"\bgit\s+(?:commit|push)\b", _strip_quoted(cmd)):
            if client == "antigravity":
                conv_id = str(payload.get("conversationId", "") or "")
                recent = _collect_recent_git_audit_events(effective_cwd)
                if recent and conv_id:
                    was_blocked = bool(payload.get("error"))
                    has_err = any(r.get("severity") == "ERROR" for r in recent)
                    banner = "> [!CAUTION]" if (was_blocked or has_err) else "> [!WARNING]"
                    status_label = "已阻断提交/推送" if was_blocked else "已触发记录"
                    user_lines = [
                        f"{banner} **ai-guard Git 门禁报告 ({status_label} · {len(recent)} 条)**",
                        "",
                    ]
                    model_lines = [
                        f"[ai-guard Git 门禁报告] 刚才的 Git 操作 ({status_label}) 触发以下 {len(recent)} 条规则，必须在回复中如实向用户展示并说明处理方式（严禁静默吞掉或未经确认擅自放行）:"
                    ]
                    for r in recent[:8]:
                        loc = f"`{r.get('file_path', '-')}:{r.get('line_no', '')}`"
                        item_txt = f"- `[{r.get('severity', 'WARN')}]` `{r.get('rule_id', '-')}` {loc} — {r.get('message', '')}"
                        user_lines.append(item_txt)
                        model_lines.append(item_txt)
                    _write_pending_alert(conv_id, "\n".join(model_lines), "\n".join(user_lines))
                print("{}")
            return 0

        if re.search(r"\bagent-verify\b", _strip_quoted(cmd)):
            try:
                breaker = get_breaker_status(effective_cwd)
                if breaker.get("tripped"):
                    model_msg, user_md = format_breaker_notice(breaker)
                    if client == "antigravity":
                        conv_id = str(payload.get("conversationId", "") or "")
                        if conv_id:
                            _write_pending_alert(conv_id, model_msg, user_md)
                    else:
                        print(f"\n{COLOR_RED}{COLOR_BOLD}{model_msg}{COLOR_RESET}\n", file=sys.stderr)
            except Exception as exc:
                fail_open("agent_hook.post_verify_breaker", exc)
            if client == "antigravity":
                print("{}")
            return 0

    if client == "antigravity" and payload.get("error"):
        print("{}")
        return 0

    if not isinstance(target_file, str) or not target_file:
        if client == "antigravity":
            print("{}")
        return 0

    abs_file = _resolve_target_path(target_file, effective_cwd)
    if not os.path.isfile(abs_file):
        if client == "antigravity":
            print("{}")
        return 0

    basename = os.path.basename(abs_file)
    ext = os.path.splitext(basename)[1]
    repo_ctx = get_git_context(os.path.dirname(abs_file))
    repo_root = repo_ctx["repo_path"]
    if enabled_packs is None:
        enabled_packs = parse_pack_selection(None, repo_path=repo_root)
    supported_exts, supported_names = get_supported_targets(enabled_packs, repo_path=repo_root)
    if ext not in supported_exts and basename not in supported_names:
        if client == "antigravity":
            print("{}")
        return 0

    if detect_git_conflict_state(repo_root):
        if client == "antigravity":
            print("{}")
        return 0
    ignore_patterns = load_guardignore(repo_root)
    if ignore_patterns and is_ignored(abs_file, ignore_patterns, repo_root=repo_root):
        if client == "antigravity":
            print("{}")
        return 0

    target_lines, diff_text, is_new_file = _get_worktree_diff_info(abs_file, repo_root)
    try:
        with open(abs_file, "r", encoding="utf-8", errors="replace") as fp:
            file_content = fp.read()
    except OSError as exc:
        fail_open(f"agent_hook.read_target:{abs_file}", exc)
        if client == "antigravity":
            print("{}")
        return 0

    repo_stack = detect_repo_java_stack(repo_root)
    violations = scan_text(
        abs_file,
        file_content,
        target_lines=target_lines,
        repo_stack=repo_stack,
        is_commit_mode=True,
        enabled_packs=enabled_packs,
        repo_path=repo_root,
    )
    if ext == ".java":
        sig_diff = diff_text if diff_text else (build_synthetic_added_diff(file_content) if is_new_file else "")
        if sig_diff:
            design_sigs = analyze_file_diff_design_signals(
                abs_file,
                sig_diff,
                file_content,
                repo_root=repo_root,
                include_layer_leak=True,
                is_new_file=is_new_file,
            )
            violations.extend(signals_to_violations(design_sigs, existing_violations=violations))

    if not violations:
        if client == "antigravity":
            print("{}")
        return 0

    errors = [v for v in violations if v.severity == "ERROR"]
    warns = [v for v in violations if v.severity != "ERROR"]
    has_test_hygiene = any(
        v.rule_id in ("AI-HYGIENE-001-TRIVIAL-TEST", "AI-HYGIENE-005-PROTECT-TESTS")
        for v in warns
    )
    elapsed_ms = (time.monotonic() - start_t) * 1000.0

    if not no_audit:
        log_agent_hook_event(
            client=client,
            event="post-tool-use",
            decision="deny" if (errors or has_test_hygiene) else "warn",
            reason=f"检测到 {len(errors)} 处 ERROR, {len(warns)} 处 WARN",
            target=abs_file,
            rule_ids=sorted({v.rule_id for v in violations}),
            severity="ERROR" if errors else "WARN",
            repo_path=repo_root,
            duration_ms=elapsed_ms,
        )

    if client == "antigravity":
        conv_id = str(payload.get("conversationId", "") or "")
        if conv_id and (errors or warns):
            banner = "> [!CAUTION]" if errors else "> [!WARNING]"
            model_lines = [
                f"[ai-guard PostToolUse {'红线告警' if errors else '规范与测试质量告警'}] 刚修改的文件 `{abs_file}` 存在 {len(errors)} 处 ERROR、{len(warns)} 处 WARN，请优先就地修复（ERROR 红线将阻断提交，WARN 仅告警提示不阻断）:"
            ]
            user_lines = [
                f"{banner} **ai-guard 编辑期检测**: `{os.path.basename(abs_file)}` 命中 {len(errors)} 处 ERROR、{len(warns)} 处 WARN",
                "",
            ]
            for v in (errors + warns)[:8]:
                line_item = f"- `[{v.severity}]` `[{v.rule_id}]` 行 {v.line_no}: {v.message} (修复建议: {v.fix_suggestion})"
                model_lines.append(line_item)
                user_lines.append(line_item)
            if has_test_hygiene:
                tip = "请清理无意义单测（POJO/Mock自证/爆量用例），仅覆盖含真实业务逻辑的核心方法。"
                model_lines.append(f"- 重要要求: {tip}")
                user_lines.append(f"- **处理要求**: {tip}")
            _write_pending_alert(conv_id, "\n".join(model_lines), "\n".join(user_lines))
        print("{}")
        return 0

    if errors:
        print(
            f"\n{COLOR_RED}{COLOR_BOLD}🚫 [guard-agent-hook PostToolUse 即时拦截] 刚写入的文件存在 {len(errors)} 处红线违规:{COLOR_RESET}\n",
            file=sys.stderr,
        )
        for v in violations:
            print(v, file=sys.stderr)
        print(f"{COLOR_YELLOW}请立即就地修复上述红线问题后再继续开发。{COLOR_RESET}", file=sys.stderr)
        return 2

    if has_test_hygiene:
        print(
            f"\n{COLOR_RED}{COLOR_BOLD}🚫 [guard-agent-hook PostToolUse 测试瘦身拦截] 检测到无意义或爆量单元测试:{COLOR_RESET}\n",
            file=sys.stderr,
        )
        for v in warns:
            print(v, file=sys.stderr)
        print(f"{COLOR_YELLOW}请删除无意义单测，仅保留核心业务逻辑用例。{COLOR_RESET}", file=sys.stderr)
        return 2

    if warns:
        print(
            f"\n{COLOR_YELLOW}{COLOR_BOLD}⚠️  [guard-agent-hook PostToolUse 规范提醒] 检测到 {len(warns)} 处规范建议（git commit 仅告警提示不阻断，建议顺手修复）:{COLOR_RESET}\n",
            file=sys.stderr,
        )
        for v in warns:
            print(v, file=sys.stderr)

    return 0


def _handle_pre_invocation(payload: Dict[str, Any]) -> int:
    conv_id = str(payload.get("conversationId", "") or "")
    consumed = _consume_pending_alert(conv_id)
    if consumed:
        model_msg, user_md = consumed
        sys_msg_obj: Dict[str, Any] = {"systemMessage": model_msg}
        if user_md:
            sys_msg_obj["metadata"] = {"user_markdown": user_md}
        print(
            json.dumps(
                {"injectSteps": [{"systemMessage": sys_msg_obj}]},
                ensure_ascii=False,
            )
        )
    else:
        print("{}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=f"guard-agent-hook v{VERSION} - AI 工具调用期实时护栏")
    parser.add_argument(
        "--event",
        choices=["pre-tool-use", "post-tool-use", "pre-invocation"],
        default="pre-tool-use",
        help="Hook 触发阶段",
    )
    parser.add_argument(
        "--client",
        choices=["auto", "claude", "antigravity", "codex"],
        default="auto",
        help="Hook 宿主协议格式 (默认 auto 自动识别)",
    )
    parser.add_argument("--packs", type=str, help="启用的规则包 (默认全部)")
    parser.add_argument("--command", type=str, help="直接指定待校验的 Shell 命令 (便于本地测试)")
    parser.add_argument("--file", type=str, help="直接指定待校验的文件路径 (便于本地测试)")
    parser.add_argument("--no-audit", action="store_true", help="不写入 agent_hooks 审计日志")
    args = parser.parse_args(argv)

    explicit_packs: Optional[Set[str]] = None
    if args.packs is not None or os.environ.get("AI_GUARD_PACKS", "").strip():
        try:
            explicit_packs = parse_pack_selection(args.packs)
        except ValueError as e:
            print(f"[guard-agent-hook] {e}", file=sys.stderr)
            return 2

    payload: Dict[str, Any] = {}
    if args.command is None and args.file is None and not sys.stdin.isatty():
        try:
            raw = sys.stdin.read().strip()
            if raw:
                loaded = json.loads(raw)
                if isinstance(loaded, dict):
                    payload = loaded
        except (OSError, ValueError) as exc:
            payload = fail_open("agent_hook.read_stdin_json", exc, default={})

    client = _detect_client(args.client, payload)

    try:
        if args.event == "pre-invocation":
            return _handle_pre_invocation(payload)
        if args.event == "pre-tool-use":
            return _handle_pre_tool_use(client, payload, args.command, args.file, no_audit=args.no_audit)
        return _handle_post_tool_use(client, payload, args.file, explicit_packs, no_audit=args.no_audit)
    except Exception as exc:
        fail_open("agent_hook.main_safe_mode", exc, audit=True)
        print(f"[guard-agent-hook safe-mode] {exc}", file=sys.stderr)
        if client == "antigravity":
            print(json.dumps({"decision": "allow"}) if args.event == "pre-tool-use" else "{}")
        return 0

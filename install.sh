#!/usr/bin/env bash
# ==============================================================================
# ai-guard Global Installer and Configuration Script (macOS / Linux) v3.1
# Options:
#   --setup-agents           Non-destructively wire Antigravity / Claude Code / Codex hooks and global rules
#   --verify-gate <mode>     Configure global git ai-guard.verifyGate (warn | error | off)
#   --no-test                Skip self-check regression test suite
# ==============================================================================

_AI_GUARD_IS_ZH_CACHE=""
_ai_guard_is_zh() {
    if [ -n "$_AI_GUARD_IS_ZH_CACHE" ]; then
        [ "$_AI_GUARD_IS_ZH_CACHE" = "1" ]
        return
    fi
    local lang="" v=""
    if [ -n "${AI_GUARD_LANG:-}" ]; then
        case "$AI_GUARD_LANG" in
            [zZ][hH]*) _AI_GUARD_IS_ZH_CACHE="1"; return 0 ;;
            [eE][nN]*) _AI_GUARD_IS_ZH_CACHE="0"; return 1 ;;
        esac
    fi
    for v in "${LC_ALL:-}" "${LC_MESSAGES:-}" "${LANG:-}"; do
        case "$v" in
            ""|C|POSIX|C.UTF-8|C.utf8|C.utf-8|POSIX.UTF-8|POSIX.utf8|POSIX.utf-8) continue ;;
            [zZ][hH]*) _AI_GUARD_IS_ZH_CACHE="1"; return 0 ;;
            *) _AI_GUARD_IS_ZH_CACHE="0"; return 1 ;;
        esac
    done
    if [ "$(uname -s 2>/dev/null)" = "Darwin" ]; then
        lang="$(defaults read -g AppleLanguages 2>/dev/null | head -n 3)"
        case "$lang" in
            *\"[zZ][hH]*) _AI_GUARD_IS_ZH_CACHE="1"; return 0 ;;
        esac
    fi
    _AI_GUARD_IS_ZH_CACHE="0"
    return 1
}

_ai_guard_msg() {
    if _ai_guard_is_zh; then
        printf '%s\n' "$2"
    else
        printf '%s\n' "$1"
    fi
}

GUARD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOOK_DIR="$GUARD_DIR/hooks"
BIN_DIR="$GUARD_DIR/bin"
BACKUP_FILE="$GUARD_DIR/.git_hooks_path_backup"

SETUP_AGENTS=0
VERIFY_GATE=""
RUN_TESTS=1

while [ $# -gt 0 ]; do
    case "$1" in
        --setup-agents)
            SETUP_AGENTS=1
            shift
            ;;
        --verify-gate)
            if [ $# -lt 2 ]; then
                _ai_guard_msg \
                    "❌ Error: --verify-gate requires an argument (warn | error | off)" \
                    "❌ 错误: --verify-gate 需要参数 (warn | error | off)" >&2
                exit 2
            fi
            case "$2" in
                warn|error|off)
                    VERIFY_GATE="$2"
                    ;;
                *)
                    _ai_guard_msg \
                        "❌ Error: --verify-gate only supports warn | error | off (got: $2)" \
                        "❌ 错误: --verify-gate 仅支持 warn | error | off (收到: $2)" >&2
                    exit 2
                    ;;
            esac
            shift 2
            ;;
        --no-test)
            RUN_TESTS=0
            shift
            ;;
        --help|-h)
            _ai_guard_msg \
                "Usage: ./install.sh [--setup-agents] [--verify-gate warn|error|off] [--no-test]" \
                "用法: ./install.sh [--setup-agents] [--verify-gate warn|error|off] [--no-test]"
            exit 0
            ;;
        *)
            _ai_guard_msg \
                "⚠️  Ignoring unknown option: $1" \
                "⚠️  忽略未知参数: $1" >&2
            shift
            ;;
    esac
done

echo "======================================================================"
_ai_guard_msg \
    "  🚀 Configuring AI Local Guard v3.1 on this machine (all-language, zero repo intrusion)..." \
    "  🚀 正在为当前机器配置 AI Local Guard v3.1 (全语言全局生效，零仓库侵入)..."
echo "======================================================================"

# 0. Verify Python 3.7+ runtime
if ! command -v python3 >/dev/null 2>&1; then
    _ai_guard_msg \
        "❌ Error: python3 not found. ai-guard requires Python 3.7+; please install Python 3 first." \
        "❌ 错误: 未检测到 python3，ai-guard 需要 Python 3.7+ 运行环境，请先安装 Python 3。"
    exit 1
fi

if ! python3 -c 'import sys; exit(0 if sys.version_info >= (3, 7) else 1)' >/dev/null 2>&1; then
    PY_VER=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
    _ai_guard_msg \
        "❌ Error: detected Python $PY_VER, but ai-guard requires Python 3.7+; please upgrade Python." \
        "❌ 错误: 当前 Python 版本为 $PY_VER，ai-guard 需要 Python 3.7+，请升级 Python。"
    exit 1
fi

# 1. Ensure executable permissions on all CLI binaries and hook shims
chmod +x "$BIN_DIR"/* "$HOOK_DIR"/* 2>/dev/null || true

# 2. Configure global Git hooksPath (safely back up any existing path and migrate legacy java-guard keys)
_ai_guard_msg \
    "==> [1/5] Configuring global Git hook shims..." \
    "==> [1/5] 设置 Git 全局 Git Hooks 垫片..."
PREV_HOOKS="$(git config --global core.hooksPath 2>/dev/null)"
if [ -n "$PREV_HOOKS" ] && [ "$PREV_HOOKS" != "$HOOK_DIR" ] && [[ "$PREV_HOOKS" != *"java-ai-guard/hooks" ]]; then
    echo "$PREV_HOOKS" > "$BACKUP_FILE"
    _ai_guard_msg \
        "    📦 Backed up previous global core.hooksPath ($PREV_HOOKS) to $BACKUP_FILE" \
        "    📦 原有全局 core.hooksPath ($PREV_HOOKS) 已安全备份至 $BACKUP_FILE"
fi

git config --global core.hooksPath "$HOOK_DIR"
CURRENT_HOOK=$(git config --global core.hooksPath)
_ai_guard_msg \
    "    Global Git hooks path locked to: $CURRENT_HOOK" \
    "    Git 全局钩子路径已锁定为: $CURRENT_HOOK"

# Migrate legacy java-guard.* global git config keys
OLD_VG="$(git config --global --get java-guard.verifyGate 2>/dev/null)"
if [ -n "$OLD_VG" ]; then
    [ -z "$VERIFY_GATE" ] && VERIFY_GATE="$OLD_VG"
    git config --global --unset java-guard.verifyGate 2>/dev/null || true
fi
OLD_PCWG="$(git config --global --get java-guard.preCommitWarnGate 2>/dev/null)"
if [ -n "$OLD_PCWG" ]; then
    git config --global ai-guard.preCommitWarnGate "$OLD_PCWG"
    git config --global --unset java-guard.preCommitWarnGate 2>/dev/null || true
fi

if [ -n "$VERIFY_GATE" ]; then
    git config --global ai-guard.verifyGate "$VERIFY_GATE"
    _ai_guard_msg \
        "    Global pre-push verify gate mode set to: $VERIFY_GATE" \
        "    Git 全局 pre-push 验证门禁策略已设为: $VERIFY_GATE"
fi

# 3. Sync PATH into shell rc files (and clean up legacy java-ai-guard PATH entries)
_ai_guard_msg \
    "==> [2/5] Checking shell PATH configuration..." \
    "==> [2/5] 检查环境变量 PATH 配置..."
START_MARK="# >>> ai-guard PATH begin >>>"
END_MARK="# <<< ai-guard PATH end <<<"
PATH_EXPORT="export PATH=\"$BIN_DIR:\$PATH\""

TARGET_RCS=()
[ -f "$HOME/.zshrc" ] && TARGET_RCS+=("$HOME/.zshrc")
[ -f "$HOME/.bashrc" ] && TARGET_RCS+=("$HOME/.bashrc")
[ -f "$HOME/.bash_profile" ] && TARGET_RCS+=("$HOME/.bash_profile")

if [ ${#TARGET_RCS[@]} -eq 0 ]; then
    DEFAULT_RC="$HOME/.bashrc"
    if [[ "$SHELL" == *"zsh"* ]]; then
        DEFAULT_RC="$HOME/.zshrc"
    fi
    touch "$DEFAULT_RC"
    TARGET_RCS+=("$DEFAULT_RC")
    _ai_guard_msg \
        "    Created new shell config file: $DEFAULT_RC" \
        "    创建了新的配置文件: $DEFAULT_RC"
fi

for rc in "${TARGET_RCS[@]}"; do
    if [ -f "$rc" ] && [ -w "$rc" ]; then
        python3 - "$rc" "$START_MARK" "$END_MARK" "$PATH_EXPORT" <<'PYRC'
import re, sys
rc_path, start_mark, end_mark, path_export = sys.argv[1:5]
with open(rc_path, "r", encoding="utf-8", errors="ignore") as fp:
    raw = fp.read()

# Strip old java-ai-guard or ai-guard managed blocks and bare java-ai-guard/bin PATH lines
cleaned = re.sub(r"\n?# >>> (?:java-)?ai-guard PATH begin >>>[\s\S]*?# <<< (?:java-)?ai-guard PATH end <<<\n?", "\n", raw)
lines = [
    ln for ln in cleaned.splitlines()
    if not re.search(r"export PATH=.*java-ai-guard/bin", ln)
]
body = "\n".join(lines).rstrip()
new_content = f"{body}\n\n{start_mark}\n{path_export}\n{end_mark}\n"
with open(rc_path, "w", encoding="utf-8") as fp:
    fp.write(new_content)
PYRC
        _ai_guard_msg \
            "    Synced ai-guard PATH into $rc" \
            "    已将 ai-guard PATH 同步写入 $rc"
    fi
done

# 4. Check for repository-local core.hooksPath override risk
_ai_guard_msg \
    "==> [3/5] Checking repository-local core.hooksPath override risk..." \
    "==> [3/5] 检查仓库级 core.hooksPath 覆盖风险..."
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    LOCAL_HOOK=$(git config --local core.hooksPath 2>/dev/null)
    if [ -n "$LOCAL_HOOK" ] && [ "$LOCAL_HOOK" != "$HOOK_DIR" ]; then
        _ai_guard_msg \
            "    ⚠️  [Notice] This repository defines a local core.hooksPath ($LOCAL_HOOK) that shadows global ai-guard hooks!" \
            "    ⚠️  [注意] 当前仓库存在独立的 core.hooksPath 配置 ($LOCAL_HOOK)，会覆盖全局 ai-guard 钩子！"
        _ai_guard_msg \
            "        To enable global protection here, run: git config --local --unset core.hooksPath" \
            "        若需在该仓库使用全局防护，请执行: git config --local --unset core.hooksPath"
    else
        _ai_guard_msg \
            "    No local hooksPath override detected; global hooks are active." \
            "    当前仓库未设置局部 hooksPath 覆盖，全局钩子生效正常。"
    fi
else
    _ai_guard_msg \
        "    Not inside a Git repository; global hooks are active." \
        "    当前不在 Git 仓库内，全局钩子生效正常。"
fi

# 5. Optional: wire real-time guardrails for Antigravity / Claude Code / Codex
_ai_guard_msg \
    "==> [4/5] Checking AI Agent real-time guardrail integration..." \
    "==> [4/5] 检查 AI Agent 实时护栏接入..."
if [ $SETUP_AGENTS -eq 1 ]; then
    BACKUP_DIR="$GUARD_DIR/.env_backups/$(date +%Y%m%d_%H%M%S)"
    IS_ZH="0"
    if _ai_guard_is_zh; then
        IS_ZH="1"
    fi
    python3 - "$GUARD_DIR" "$BACKUP_DIR" "$IS_ZH" <<'PYEOF'
import json
import os
import shutil
import sys

guard_dir = os.path.abspath(sys.argv[1])
backup_dir = os.path.abspath(sys.argv[2])
is_zh = sys.argv[3] == "1"
hook_bin = os.path.join(guard_dir, "bin", "guard-agent-hook")
prompt_file = os.path.join(guard_dir, "rules", "AGENTS-SYSTEM-PROMPT.md")
home = os.path.expanduser("~")


def msg(en_text, zh_text):
    print(zh_text if is_zh else en_text)


def backup_file(src_path, rel_name):
    if os.path.isfile(src_path):
        dst = os.path.join(backup_dir, rel_name)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src_path, dst)


def load_json(path):
    if not os.path.isfile(path):
        return {}
    with open(path, "r", encoding="utf-8") as fp:
        raw = fp.read().strip()
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError(f"{path} root must be a JSON object")
    return data


def atomic_write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fp:
        json.dump(data, fp, indent=2, ensure_ascii=False)
        fp.write("\n")
    os.replace(tmp, path)


LEGACY_HEADERS = (
    "Java 遗留技术栈与线上事故防御规范",
    "AI Local Guard 全局研发治理与事故防御规范",
    "AI Local Guard — Global Engineering Governance & Incident Defense",
)


def replace_prompt_ref(md_path, ref_line, header=None):
    os.makedirs(os.path.dirname(md_path), exist_ok=True)
    if os.path.isfile(md_path):
        with open(md_path, "r", encoding="utf-8") as fp:
            lines = fp.read().splitlines()
        new_lines = []
        replaced = False
        header_written = False
        for ln in lines:
            if "AGENTS-SYSTEM-PROMPT.md" in ln:
                if not replaced:
                    new_lines.append(ref_line)
                    replaced = True
                continue
            if header and any(marker in ln for marker in LEGACY_HEADERS):
                if not header_written:
                    new_lines.append(header)
                    header_written = True
                continue
            new_lines.append(ln)
        if not replaced:
            if new_lines and new_lines[-1].strip():
                new_lines.append("")
            new_lines.append(ref_line)
        with open(md_path, "w", encoding="utf-8") as fp:
            fp.write("\n".join(new_lines).rstrip() + "\n")
    else:
        with open(md_path, "w", encoding="utf-8") as fp:
            if header:
                fp.write(f"{header}\n\n{ref_line}\n")
            else:
                fp.write(f"{ref_line}\n")


def merge_claude_style_hooks(hooks_obj, client_name):
    if not isinstance(hooks_obj, dict):
        hooks_obj = {}

    desired = {
        "PreToolUse": {
            "matcher": "Bash|Write|Edit|MultiEdit",
            "hooks": [
                {
                    "type": "command",
                    "command": f"{hook_bin} --client {client_name} --event pre-tool-use",
                }
            ],
        },
        "PostToolUse": {
            "matcher": "Write|Edit|MultiEdit",
            "hooks": [
                {
                    "type": "command",
                    "command": f"{hook_bin} --client {client_name} --event post-tool-use",
                }
            ],
        },
    }

    for event_name, new_group in desired.items():
        groups = hooks_obj.get(event_name)
        if not isinstance(groups, list):
            groups = []
        cleaned = []
        for g in groups:
            if not isinstance(g, dict):
                cleaned.append(g)
                continue
            sub_hooks = g.get("hooks")
            if isinstance(sub_hooks, list):
                filtered = [
                    h
                    for h in sub_hooks
                    if not (
                        isinstance(h, dict)
                        and "guard-agent-hook" in str(h.get("command", ""))
                    )
                ]
                if filtered:
                    g_copy = dict(g)
                    g_copy["hooks"] = filtered
                    cleaned.append(g_copy)
            else:
                cleaned.append(g)
        cleaned.append(new_group)
        hooks_obj[event_name] = cleaned
    return hooks_obj


# 1. Antigravity (~/.gemini/config/)
gemini_cfg = os.path.join(home, ".gemini", "config")
if os.path.isdir(os.path.join(home, ".gemini")) or os.path.isdir(gemini_cfg):
    agy_hooks_path = os.path.join(gemini_cfg, "hooks.json")
    backup_file(agy_hooks_path, "gemini/hooks.json")
    agy_hooks = load_json(agy_hooks_path)
    agy_hooks.pop("java-ai-guard", None)
    agy_hooks["ai-guard"] = {
        "enabled": True,
        "PreToolUse": [
            {
                "matcher": "run_command|write_file|edit_file",
                "hooks": [
                    {
                        "type": "command",
                        "command": f"{hook_bin} --client antigravity --event pre-tool-use",
                        "timeout": 10,
                    }
                ],
            }
        ],
        "PostToolUse": [
            {
                "matcher": "run_command|write_file|edit_file",
                "hooks": [
                    {
                        "type": "command",
                        "command": f"{hook_bin} --client antigravity --event post-tool-use",
                        "timeout": 10,
                    }
                ],
            }
        ],
        "PreInvocation": [
            {
                "type": "command",
                "command": f"{hook_bin} --client antigravity --event pre-invocation",
                "timeout": 5,
            }
        ],
    }
    atomic_write_json(agy_hooks_path, agy_hooks)

    agy_agents = os.path.join(gemini_cfg, "AGENTS.md")
    agy_gemini = os.path.join(gemini_cfg, "GEMINI.md")
    backup_file(agy_agents, "gemini/AGENTS.md")
    backup_file(agy_gemini, "gemini/GEMINI.md")
    include_line = f"@[AI Guard]({prompt_file})"
    replace_prompt_ref(
        agy_agents,
        include_line,
        header="# AI Local Guard — Global Engineering Governance & Incident Defense (Antigravity Global System Instructions)",
    )

    if os.path.isfile(agy_gemini):
        with open(agy_gemini, "r", encoding="utf-8") as fp:
            gem_lines = fp.read().splitlines()
        new_gem_lines = [
            ln
            for ln in gem_lines
            if "AGENTS-SYSTEM-PROMPT.md" not in ln
            and not any(marker in ln for marker in LEGACY_HEADERS)
        ]
        if len(new_gem_lines) != len(gem_lines):
            cleaned_gem = "\n".join(new_gem_lines).strip()
            with open(agy_gemini, "w", encoding="utf-8") as fp:
                fp.write((cleaned_gem + "\n") if cleaned_gem else "")

    rules_dir = os.path.join(gemini_cfg, "rules")
    if os.path.isdir(rules_dir) and os.path.isfile(prompt_file):
        old_rule_copy = os.path.join(rules_dir, "java-ai-guard.md")
        new_rule_copy = os.path.join(rules_dir, "ai-guard.md")
        if os.path.isfile(old_rule_copy):
            backup_file(old_rule_copy, "gemini/rules/java-ai-guard.md")
            os.remove(old_rule_copy)
        if os.path.isfile(new_rule_copy):
            backup_file(new_rule_copy, "gemini/rules/ai-guard.md")
        shutil.copy2(prompt_file, new_rule_copy)

    msg(
        "    ✅ Antigravity (~/.gemini/config/hooks.json and global rules) activated",
        "    ✅ Antigravity (~/.gemini/config/hooks.json 与全局规则同步) 已激活",
    )

# 2. Claude Code (~/.claude/)
claude_dir = os.path.join(home, ".claude")
if os.path.isdir(claude_dir):
    claude_settings_path = os.path.join(claude_dir, "settings.json")
    backup_file(claude_settings_path, "claude/settings.json")
    c_settings = load_json(claude_settings_path)
    c_settings["hooks"] = merge_claude_style_hooks(c_settings.get("hooks"), "claude")
    atomic_write_json(claude_settings_path, c_settings)

    claude_md = os.path.join(claude_dir, "CLAUDE.md")
    backup_file(claude_md, "claude/CLAUDE.md")
    replace_prompt_ref(claude_md, f"@{prompt_file}")
    msg(
        "    ✅ Claude Code (~/.claude/settings.json hooks and CLAUDE.md) activated",
        "    ✅ Claude Code (~/.claude/settings.json Hooks 与 CLAUDE.md) 已激活",
    )

# 3. Codex (~/.codex/)
codex_dir = os.path.join(home, ".codex")
if os.path.isdir(codex_dir):
    codex_hooks_path = os.path.join(codex_dir, "hooks.json")
    backup_file(codex_hooks_path, "codex/hooks.json")
    cx_hooks = load_json(codex_hooks_path)
    cx_hooks["hooks"] = merge_claude_style_hooks(cx_hooks.get("hooks"), "codex")
    atomic_write_json(codex_hooks_path, cx_hooks)

    codex_agents = os.path.join(codex_dir, "AGENTS.md")
    backup_file(codex_agents, "codex/AGENTS.md")
    replace_prompt_ref(codex_agents, f"@{prompt_file}")
    msg(
        "    ✅ Codex (~/.codex/hooks.json and AGENTS.md; existing hooks such as rtk preserved) activated",
        "    ✅ Codex (~/.codex/hooks.json 与 AGENTS.md，已完整保留 rtk 等既有 Hook) 已激活",
    )
PYEOF
    if [ $? -ne 0 ]; then
        _ai_guard_msg \
            "    ❌ Error: failed to merge AI Agent guardrail config; original backups are at $BACKUP_DIR" \
            "    ❌ 错误: AI Agent 实时护栏配置合并失败，原配置备份位于 $BACKUP_DIR" >&2
        exit 1
    fi
    _ai_guard_msg \
        "    📦 Original Agent configs safely backed up to: $BACKUP_DIR" \
        "    📦 原始 Agent 配置已安全备份至: $BACKUP_DIR"
else
    _ai_guard_msg \
        "    Skipped AI Agent hooks auto-setup (pass --setup-agents to wire Antigravity/Claude/Codex)." \
        "    跳过 AI Agent Hooks 自动配置 (如需一键接入 Antigravity/Claude/Codex，请加 --setup-agents)。"
fi

# 6. Run self-check regression tests
_ai_guard_msg \
    "==> [5/5] Running rule suite self-check..." \
    "==> [5/5] 运行规则套件自检..."
if [ $RUN_TESTS -eq 1 ]; then
    "$GUARD_DIR/tests/run-tests.sh" >/dev/null 2>&1
    if [ $? -eq 0 ]; then
        _ai_guard_msg \
            "    Self-check tests passed!" \
            "    自检测试通过！"
    else
        _ai_guard_msg \
            "    ⚠️ Warning: self-check tests reported issues; inspect tests/run-tests.sh output." \
            "    ⚠️ 警告：自检测试出现异常，请检查 tests/run-tests.sh 输出。"
    fi
else
    _ai_guard_msg \
        "    Skipped regression tests (--no-test specified)." \
        "    已携带 --no-test，跳过回归测试执行。"
fi

echo ""
echo "======================================================================"
_ai_guard_msg \
    "  🎉 Installation complete! AI Local Guard is active across this machine." \
    "  🎉 安装完成！当前开发机已全面开启 AI Local Guard 故障防御与质量治理网！"
echo "======================================================================"
_ai_guard_msg \
    "💡 Daily usage:" \
    "💡 日常使用方式:"
_ai_guard_msg \
    "  1. Automatic Git guardrails:  git commit / git push runs rule scans and verification receipt checks" \
    "  1. 零感知自动拦截:   git commit / git push 自动执行扫描与验证凭证校验"
_ai_guard_msg \
    "  2. Live edit-time hooks:      ./install.sh --setup-agents for Antigravity / Claude / Codex" \
    "  2. 编辑期实时护栏:   ./install.sh --setup-agents 一键接入 Antigravity / Claude / Codex"
_ai_guard_msg \
    "  3. Diff & cross-review:       guard-review diff | guard-review packet --mode plan|bug-triage" \
    "  3. Diff 审查与交叉评审: guard-review diff | guard-review packet --mode plan|bug-triage"
_ai_guard_msg \
    "  4. Tiered verification:       agent-verify --changed-tests (use --full-verify for full suite)" \
    "  4. 多语言分层验证:   agent-verify --changed-tests (整体回归用 --full-verify)"
_ai_guard_msg \
    "  5. Repo & UI hygiene:         guard-hygiene all --dir . | guard-hygiene init-repo" \
    "  5. 仓库与样式体检:   guard-hygiene all --dir . | guard-hygiene init-repo"
_ai_guard_msg \
    "  6. Release gate & snapshot:   guard-release check | snapshot | rollback-plan" \
    "  6. 发版门禁与快照:   guard-release check | snapshot | rollback-plan"
_ai_guard_msg \
    "  7. Lessons & diagnostics:     guard-audit --record-lesson TAG SUMMARY | ai-guard doctor" \
    "  7. 踩坑沉淀与健康诊断: guard-audit --record-lesson TAG SUMMARY | ai-guard doctor"
_ai_guard_msg \
    "  8. Prompt habit mining:       guard-prompts sync | stats | packet (offline user prompts, 90-day retention)" \
    "  8. 提问习惯归集挖掘: guard-prompts sync | stats | packet (仅离线采集用户提问，保留 90 天)"
echo "======================================================================"

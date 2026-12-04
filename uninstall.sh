#!/usr/bin/env bash
# ==============================================================================
# ai-guard Global Uninstaller and State Restoration Script v3.1
# Options:
#   --restore-agents    Non-destructively remove ai-guard hooks and rule refs from Antigravity / Claude Code / Codex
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
BACKUP_FILE="$GUARD_DIR/.git_hooks_path_backup"
RESTORE_AGENTS=0

for arg in "$@"; do
    case "$arg" in
        --restore-agents)
            RESTORE_AGENTS=1
            ;;
        --help|-h)
            _ai_guard_msg \
                "Usage: ./uninstall.sh [--restore-agents]" \
                "用法: ./uninstall.sh [--restore-agents]"
            exit 0
            ;;
    esac
done

echo "======================================================================"
_ai_guard_msg \
    "  🧹 Uninstalling AI Local Guard global configuration..." \
    "  🧹 正在卸载 AI Local Guard 全局配置..."
echo "======================================================================"

# 1. Restore global Git hooksPath (prefer backed-up value from install time)
_ai_guard_msg \
    "==> [1/3] Restoring global Git hooksPath..." \
    "==> [1/3] 还原 Git 全局 hooksPath..."
if [ -f "$BACKUP_FILE" ]; then
    RESTORE_PATH="$(cat "$BACKUP_FILE" 2>/dev/null | tr -d '[:space:]')"
    if [ -n "$RESTORE_PATH" ]; then
        git config --global core.hooksPath "$RESTORE_PATH"
        _ai_guard_msg \
            "    Restored global core.hooksPath to pre-install backup: $RESTORE_PATH" \
            "    已将全局 core.hooksPath 还原为安装前的备份值: $RESTORE_PATH"
        rm -f "$BACKUP_FILE"
    else
        git config --global --unset core.hooksPath
        _ai_guard_msg \
            "    Global Git hooks restored to default." \
            "    Git 全局钩子已恢复默认。"
        rm -f "$BACKUP_FILE"
    fi
else
    git config --global --unset core.hooksPath 2>/dev/null || true
    _ai_guard_msg \
        "    Global Git hooks restored to default (unset core.hooksPath)." \
        "    Git 全局钩子已恢复默认 (unset core.hooksPath)。"
fi

# 2. Clean ai-guard PATH entries from shell rc files (exact managed blocks only)
_ai_guard_msg \
    "==> [2/3] Cleaning shell PATH configuration..." \
    "==> [2/3] 自动清理 Shell 环境变量配置 (PATH)..."
CLEANED=0
for rc in "$HOME/.zshrc" "$HOME/.bashrc" "$HOME/.bash_profile"; do
    if [ -f "$rc" ]; then
        if grep -Eq "# >>> (java-)?ai-guard PATH begin >>>|export PATH=.*(java-)?ai-guard/bin" "$rc" 2>/dev/null; then
            python3 - "$rc" <<'PYCLEAN'
import re, sys
p = sys.argv[1]
raw = open(p, encoding="utf-8", errors="ignore").read()
cleaned = re.sub(r"\n?# >>> (?:java-)?ai-guard PATH begin >>>[\s\S]*?# <<< (?:java-)?ai-guard PATH end <<<\n?", "\n", raw)
lines = [ln for ln in cleaned.splitlines() if not re.search(r"export PATH=.*(?:java-)?ai-guard/bin", ln)]
open(p, "w", encoding="utf-8").write("\n".join(lines).rstrip() + "\n")
PYCLEAN
            _ai_guard_msg \
                "    Removed ai-guard PATH config from $rc" \
                "    已从 $rc 中移除 ai-guard 环境变量配置"
            CLEANED=$((CLEANED + 1))
        fi
    fi
done

if [ $CLEANED -eq 0 ]; then
    _ai_guard_msg \
        "    No ai-guard PATH entries found in shell rc files; nothing to clean." \
        "    各 Shell rc 文件中未发现相关配置，无需清理。"
fi

# 3. Optional: non-destructively clean AI Agent hooks and rule references
_ai_guard_msg \
    "==> [3/3] Checking AI Agent hooks cleanup..." \
    "==> [3/3] 检查 AI Agent Hooks 清理..."
if [ $RESTORE_AGENTS -eq 1 ]; then
    git config --global --unset ai-guard.verifyGate 2>/dev/null || true
    git config --global --unset java-guard.verifyGate 2>/dev/null || true
    IS_ZH="0"
    if _ai_guard_is_zh; then
        IS_ZH="1"
    fi
    python3 - "$IS_ZH" <<'PYEOF'
import json
import os
import sys

is_zh = sys.argv[1] == "1"


def msg(en_text, zh_text):
    print(zh_text if is_zh else en_text)


def strip_guard_hooks(hooks_obj):
    if not isinstance(hooks_obj, dict):
        return hooks_obj
    for ev in list(hooks_obj.keys()):
        groups = hooks_obj[ev]
        if not isinstance(groups, list):
            continue
        new_groups = []
        for g in groups:
            if not isinstance(g, dict):
                new_groups.append(g)
                continue
            sub = g.get("hooks")
            if isinstance(sub, list):
                kept = [
                    h
                    for h in sub
                    if not (
                        isinstance(h, dict)
                        and "guard-agent-hook" in str(h.get("command", ""))
                    )
                ]
                if kept:
                    gc = dict(g)
                    gc["hooks"] = kept
                    new_groups.append(gc)
            else:
                new_groups.append(g)
        if new_groups:
            hooks_obj[ev] = new_groups
        else:
            del hooks_obj[ev]
    return hooks_obj


home = os.path.expanduser("~")

# Antigravity hooks.json
agy_hooks = os.path.join(home, ".gemini", "config", "hooks.json")
if os.path.isfile(agy_hooks):
    try:
        with open(agy_hooks, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        changed = False
        for k in ("ai-guard", "java-ai-guard"):
            if isinstance(data, dict) and k in data:
                del data[k]
                changed = True
        if changed:
            with open(agy_hooks, "w", encoding="utf-8") as fp:
                json.dump(data, fp, indent=2, ensure_ascii=False)
                fp.write("\n")
            msg(
                "    ✅ Removed ai-guard from ~/.gemini/config/hooks.json",
                "    ✅ 已从 ~/.gemini/config/hooks.json 移除 ai-guard",
            )
    except Exception as e:
        msg(
            f"    ⚠️ Failed to clean {agy_hooks}: {e}",
            f"    ⚠️ 清理 {agy_hooks} 失败: {e}",
        )

# Claude settings.json & CLAUDE.md
claude_settings = os.path.join(home, ".claude", "settings.json")
if os.path.isfile(claude_settings):
    try:
        with open(claude_settings, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        if isinstance(data, dict) and isinstance(data.get("hooks"), dict):
            data["hooks"] = strip_guard_hooks(data["hooks"])
            if not data["hooks"]:
                del data["hooks"]
            with open(claude_settings, "w", encoding="utf-8") as fp:
                json.dump(data, fp, indent=2, ensure_ascii=False)
                fp.write("\n")
            msg(
                "    ✅ Removed guard-agent-hook from ~/.claude/settings.json",
                "    ✅ 已从 ~/.claude/settings.json 移除 guard-agent-hook",
            )
    except Exception as e:
        msg(
            f"    ⚠️ Failed to clean {claude_settings}: {e}",
            f"    ⚠️ 清理 {claude_settings} 失败: {e}",
        )

claude_md = os.path.join(home, ".claude", "CLAUDE.md")
if os.path.isfile(claude_md):
    try:
        with open(claude_md, "r", encoding="utf-8") as fp:
            lines = [ln for ln in fp.read().splitlines() if "rules/AGENTS-SYSTEM-PROMPT.md" not in ln]
        with open(claude_md, "w", encoding="utf-8") as fp:
            txt = "\n".join(lines).strip()
            fp.write((txt + "\n") if txt else "")
    except Exception:
        pass

# Codex hooks.json
codex_hooks = os.path.join(home, ".codex", "hooks.json")
if os.path.isfile(codex_hooks):
    try:
        with open(codex_hooks, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        if isinstance(data, dict) and isinstance(data.get("hooks"), dict):
            data["hooks"] = strip_guard_hooks(data["hooks"])
            with open(codex_hooks, "w", encoding="utf-8") as fp:
                json.dump(data, fp, indent=2, ensure_ascii=False)
                fp.write("\n")
            msg(
                "    ✅ Removed guard-agent-hook from ~/.codex/hooks.json (existing hooks such as rtk preserved)",
                "    ✅ 已从 ~/.codex/hooks.json 移除 guard-agent-hook (保留 rtk 等既有 Hook)",
            )
    except Exception as e:
        msg(
            f"    ⚠️ Failed to clean {codex_hooks}: {e}",
            f"    ⚠️ 清理 {codex_hooks} 失败: {e}",
        )
PYEOF
else
    _ai_guard_msg \
        "    Skipped AI Agent hooks cleanup (pass --restore-agents to also remove Antigravity/Claude/Codex hooks)." \
        "    跳过 AI Agent Hooks 清理 (如需一并移除 Antigravity/Claude/Codex Hook 配置，请加 --restore-agents)。"
fi

echo ""
_ai_guard_msg \
    "✅ Uninstall complete; local development environment restored." \
    "✅ 卸载完成，本地开发环境已恢复。"

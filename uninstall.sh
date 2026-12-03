#!/usr/bin/env bash
# ==============================================================================
# ai-guard 一键卸载与状态还原脚本 v3.1
# 支持:
#   --restore-agents    无损清理 Antigravity / Claude Code / Codex 中的 ai-guard Hooks 与规则引用
# ==============================================================================

GUARD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKUP_FILE="$GUARD_DIR/.git_hooks_path_backup"
RESTORE_AGENTS=0

for arg in "$@"; do
    case "$arg" in
        --restore-agents)
            RESTORE_AGENTS=1
            ;;
        --help|-h)
            echo "用法: ./uninstall.sh [--restore-agents]"
            exit 0
            ;;
    esac
done

echo "======================================================================"
echo "  🧹 正在卸载 AI Local Guard 全局配置..."
echo "======================================================================"

# 1. 恢复 Git 全局 Hooks 状态 (优先还原安装时的备份)
echo "==> [1/3] 还原 Git 全局 hooksPath..."
if [ -f "$BACKUP_FILE" ]; then
    RESTORE_PATH="$(cat "$BACKUP_FILE" 2>/dev/null | tr -d '[:space:]')"
    if [ -n "$RESTORE_PATH" ]; then
        git config --global core.hooksPath "$RESTORE_PATH"
        echo "    已将全局 core.hooksPath 还原为安装前的备份值: $RESTORE_PATH"
        rm -f "$BACKUP_FILE"
    else
        git config --global --unset core.hooksPath
        echo "    Git 全局钩子已恢复默认。"
        rm -f "$BACKUP_FILE"
    fi
else
    git config --global --unset core.hooksPath 2>/dev/null || true
    echo "    Git 全局钩子已恢复默认 (unset core.hooksPath)。"
fi

# 2. 自动清理 Shell rc 配置文件中的 PATH (仅清理精确标记块，绝不误删无关内容)
echo "==> [2/3] 自动清理 Shell 环境变量配置 (PATH)..."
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
            echo "    已从 $rc 中移除 ai-guard 环境变量配置"
            CLEANED=$((CLEANED + 1))
        fi
    fi
done

if [ $CLEANED -eq 0 ]; then
    echo "    各 Shell rc 文件中未发现相关配置，无需清理。"
fi

# 3. 可选: 无损清理 AI Agent Hooks 与规则引用
echo "==> [3/3] 检查 AI Agent Hooks 清理..."
if [ $RESTORE_AGENTS -eq 1 ]; then
    git config --global --unset ai-guard.verifyGate 2>/dev/null || true
    git config --global --unset java-guard.verifyGate 2>/dev/null || true
    python3 - <<'PYEOF'
import json
import os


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
            print("    ✅ 已从 ~/.gemini/config/hooks.json 移除 ai-guard")
    except Exception as e:
        print(f"    ⚠️ 清理 {agy_hooks} 失败: {e}")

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
            print("    ✅ 已从 ~/.claude/settings.json 移除 guard-agent-hook")
    except Exception as e:
        print(f"    ⚠️ 清理 {claude_settings} 失败: {e}")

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
            print("    ✅ 已从 ~/.codex/hooks.json 移除 guard-agent-hook (保留 rtk 等既有 Hook)")
    except Exception as e:
        print(f"    ⚠️ 清理 {codex_hooks} 失败: {e}")
PYEOF
else
    echo "    跳过 AI Agent Hooks 清理 (如需一并移除 Antigravity/Claude/Codex Hook 配置，请加 --restore-agents)。"
fi

echo ""
echo "✅ 卸载完成，本地开发环境已恢复。"

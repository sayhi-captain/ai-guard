# -*- coding: utf-8 -*-
"""
Diff Review Gate & Cross-Review / Bug-Triage Packet Generator (v3.1)
--------------------------------------------------------------------
Implements Notebook practices:
- Independent Code Review against changed lines (duplication, fallback, trivial tests, redlines)
- Diff-aware duplicate helper check against existing repository *Util/*Helper modules
- Stale documentation drift check when files are deleted/renamed
- Multi-model Cross-Review & Confidence-Based Bug Stop-Loss prompt packets
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from guard_lib.core.git_utils import (
    EMPTY_TREE_SHA,
    GLOBAL_TOOL_DIRS,
    ROOT_BUILD_DIRS,
    detect_repo_java_stack,
    is_git_repo,
    is_ignored,
    load_guardignore,
    run_git,
)
from guard_lib.core.safe_mode import fail_open
from guard_lib.core.scanner import (
    _parse_diff_added_lines,
    scan_git_commit,
    scan_git_staged,
    scan_text,
)
from guard_lib.hygiene.critical_paths import evaluate_diff_critical_paths
from guard_lib.hygiene.design_signals import analyze_file_diff_design_signals
from guard_lib.hygiene.doc_gardener import find_doc_impacts_for_files
from guard_lib.hygiene.infra_indexer import scan_dup_utils

_IGNORED_HELPERS: Set[str] = {
    "of", "valueOf", "getInstance", "main", "builder", "toString",
    "from", "get", "set", "init", "create", "run", "test", "apply",
}
_JAVA_ADDED_STATIC_RE = re.compile(
    r"\bpublic\s+static\s+(?:<[^>]+>\s+)?[a-zA-Z0-9_<>\[\],\s]+\s+([a-zA-Z0-9_]+)\s*\("
)
_JAVA_PUBLIC_METHOD_RE = re.compile(
    r"\bpublic\s+(?:static\s+)?(?:final\s+)?(?:synchronized\s+)?(?:<[^>]+>\s+)?"
    r"[A-Za-z_][\w<>\[\].,\s?]*\s+([a-z_][A-Za-z0-9_]{2,})\s*\("
)
_TS_ADDED_EXPORT_RE = re.compile(
    r"^\s*export\s+(?:async\s+)?(?:function|const)\s+([a-zA-Z_][a-zA-Z0-9_]*)\b"
)
_PY_PUBLIC_DEF_RE = re.compile(r"^\s*(?:async\s+)?def\s+([a-zA-Z][a-zA-Z0-9_]{2,})\s*\(")


def _get_diff_range_for_commit(repo_path: str, commit_ref: str) -> List[str]:
    parent = run_git(repo_path, ["rev-parse", "--verify", f"{commit_ref}^"])
    if parent.returncode == 0:
        return [f"{commit_ref}^", commit_ref]
    return [EMPTY_TREE_SHA, commit_ref]


def _extract_added_lines_text(diff_text: str) -> List[str]:
    added: List[str] = []
    for line in diff_text.splitlines():
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            added.append(line[1:])
    return added


def _read_verify_receipt(repo_path: str) -> Dict[str, Any]:
    r = run_git(repo_path, ["rev-parse", "--git-dir"])
    if r.returncode != 0 or not r.stdout.strip():
        return {"present": False, "matches_head": False}
    git_dir = r.stdout.strip()
    if not os.path.isabs(git_dir):
        git_dir = os.path.join(repo_path, git_dir)
    receipt_path = os.path.join(git_dir, ".java_guard_verified")
    if not os.path.isfile(receipt_path):
        return {"present": False, "matches_head": False}

    try:
        with open(receipt_path, "r", encoding="utf-8") as fp:
            data = json.load(fp)
    except (OSError, ValueError) as exc:
        fail_open("review_helper.read_verify_receipt", exc)
        return {"present": True, "matches_head": False, "error": "invalid_json"}

    head_sha = run_git(repo_path, ["rev-parse", "-q", "--verify", "HEAD"]).stdout.strip()
    head_tree = run_git(repo_path, ["rev-parse", "-q", "--verify", "HEAD^{tree}"]).stdout.strip()
    matches = bool(
        (head_tree and data.get("tree") == head_tree)
        or (head_tree and data.get("worktree_tree") == head_tree)
        or (head_sha and data.get("head") == head_sha)
    )
    return {
        "present": True,
        "matches_head": matches,
        "mode": data.get("mode", ""),
        "timestamp": data.get("timestamp", ""),
        "test_classes": data.get("test_classes", []),
        "executed_test_files": data.get("executed_test_files", []),
    }


def _find_public_method_callers(
    repo_path: str,
    modified_symbols: List[Tuple[str, str]],
    ignore_patterns: List[str],
    max_symbols: int = 10,
    max_callers_per_symbol: int = 8,
) -> List[Dict[str, Any]]:
    """
    B4: Grep-level impact report listing callers of modified public methods/functions
    across the repository.
    """
    if not modified_symbols:
        return []
    unique_syms: List[Tuple[str, str]] = []
    seen_sym: Set[str] = set()
    for rel_p, sym in modified_symbols:
        if sym in seen_sym or sym in _IGNORED_HELPERS:
            continue
        seen_sym.add(sym)
        unique_syms.append((rel_p, sym))
        if len(unique_syms) >= max_symbols:
            break

    if not unique_syms:
        return []

    patterns = {sym: re.compile(rf"\b{re.escape(sym)}\s*\(") for _p, sym in unique_syms}
    callers_by_sym: Dict[str, List[str]] = {sym: [] for _p, sym in unique_syms}
    origin_by_sym: Dict[str, str] = {sym: rel_p for rel_p, sym in unique_syms}

    for root, dirs, files in os.walk(repo_path):
        rel_root = os.path.relpath(root, repo_path).replace("\\", "/")
        is_root = rel_root == "."
        dirs[:] = [
            d
            for d in dirs
            if d not in GLOBAL_TOOL_DIRS
            and not (is_root and d in ROOT_BUILD_DIRS)
            and not (ignore_patterns and is_ignored(os.path.join(root, d), ignore_patterns, repo_root=repo_path))
        ]
        for fn in sorted(files):
            if not fn.endswith((".java", ".py", ".ts", ".tsx", ".js")):
                continue
            full = os.path.join(root, fn)
            if ignore_patterns and is_ignored(full, ignore_patterns, repo_root=repo_path):
                continue
            rel = os.path.relpath(full, repo_path).replace("\\", "/")
            try:
                with open(full, "r", encoding="utf-8", errors="replace") as fp:
                    text = fp.read()
            except OSError as exc:
                fail_open(f"review_helper.impact_read:{rel}", exc)
                continue
            for sym, pat in patterns.items():
                if rel == origin_by_sym[sym]:
                    continue
                if len(callers_by_sym[sym]) >= max_callers_per_symbol:
                    continue
                if pat.search(text):
                    callers_by_sym[sym].append(rel)

    report: List[Dict[str, Any]] = []
    for rel_p, sym in unique_syms:
        callers = callers_by_sym.get(sym, [])
        if callers:
            report.append(
                {
                    "symbol": sym,
                    "defined_in": rel_p,
                    "callers": callers,
                }
            )
    return report


def _find_stale_doc_refs(repo_path: str, removed_paths: List[str]) -> List[Dict[str, str]]:
    if not removed_paths:
        return []
    targets: List[Tuple[str, str]] = []
    for p in removed_paths:
        norm = p.replace("\\", "/").lstrip("./")
        base = os.path.basename(norm)
        targets.append((norm, base))

    ignore_patterns = load_guardignore(repo_path)
    findings: List[Dict[str, str]] = []
    for root, dirs, files in os.walk(repo_path):
        rel_root = os.path.relpath(root, repo_path).replace("\\", "/")
        is_root = rel_root == "."
        dirs[:] = [
            d
            for d in dirs
            if d not in GLOBAL_TOOL_DIRS
            and not (is_root and d in ROOT_BUILD_DIRS)
            and not (ignore_patterns and is_ignored(os.path.join(root, d), ignore_patterns, repo_root=repo_path))
        ]
        for fn in sorted(files):
            if not fn.lower().endswith(".md"):
                continue
            full = os.path.join(root, fn)
            rel_doc = os.path.relpath(full, repo_path).replace("\\", "/")
            try:
                with open(full, "r", encoding="utf-8", errors="replace") as fp:
                    lines = fp.read().splitlines()
            except OSError as exc:
                fail_open(f"review_helper.stale_doc_read:{rel_doc}", exc)
                continue
            for idx, line in enumerate(lines, 1):
                for orig_path, base in targets:
                    if orig_path in line or (len(base) >= 6 and base in line):
                        findings.append(
                            {
                                "doc": rel_doc,
                                "line_no": str(idx),
                                "stale_ref": orig_path,
                            }
                        )
                        break
    return findings


def analyze_diff(
    repo_path: str,
    staged: bool = False,
    base_ref: Optional[str] = None,
    commit_ref: Optional[str] = None,
    enabled_packs: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """Analyze git diff for static violations, duplicate utils, stale doc refs, and verify receipt."""
    abs_repo = os.path.abspath(repo_path)
    if not is_git_repo(abs_repo):
        return {
            "is_git_repo": False,
            "repo_path": abs_repo,
            "error": "Target directory is not a Git repository.",
            "changed_files": [],
            "violations": [],
            "design_signals": [],
            "duplicate_infra_candidates": [],
            "stale_doc_refs": [],
            "doc_impacts": [],
            "critical_path_findings": [],
            "impact_callers": [],
            "verify_receipt": {"present": False, "matches_head": False},
        }

    ignore_patterns = load_guardignore(abs_repo)
    repo_stack = detect_repo_java_stack(abs_repo)

    # 1. Collect changed files (--name-status) and line stats (--numstat)
    if commit_ref:
        diff_range = _get_diff_range_for_commit(abs_repo, commit_ref)
        ns_res = run_git(abs_repo, ["diff", "--name-status"] + diff_range)
        num_res = run_git(abs_repo, ["diff", "--numstat"] + diff_range)
        mode_label = f"commit:{commit_ref}"
    elif base_ref:
        ns_res = run_git(abs_repo, ["diff", "--name-status", base_ref])
        num_res = run_git(abs_repo, ["diff", "--numstat", base_ref])
        mode_label = f"base:{base_ref}"
    elif staged:
        ns_res = run_git(abs_repo, ["diff", "--cached", "--name-status"])
        num_res = run_git(abs_repo, ["diff", "--cached", "--numstat"])
        mode_label = "staged"
    else:
        has_head = run_git(abs_repo, ["rev-parse", "-q", "--verify", "HEAD"]).returncode == 0
        if has_head:
            ns_res = run_git(abs_repo, ["diff", "--name-status", "HEAD"])
            num_res = run_git(abs_repo, ["diff", "--numstat", "HEAD"])
            mode_label = "worktree"
        else:
            ns_res = run_git(abs_repo, ["diff", "--cached", "--name-status"])
            num_res = run_git(abs_repo, ["diff", "--cached", "--numstat"])
            mode_label = "staged"

    changed_files: List[Dict[str, str]] = []
    removed_paths: List[str] = []
    active_rel_paths: List[str] = []

    for line in ns_res.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        status = parts[0].strip()
        if status.startswith("R") and len(parts) >= 3:
            old_p, new_p = parts[1].strip(), parts[2].strip()
            changed_files.append({"status": status, "path": new_p, "old_path": old_p})
            removed_paths.append(old_p)
            active_rel_paths.append(new_p)
        else:
            p = parts[1].strip()
            changed_files.append({"status": status, "path": p})
            if status.startswith("D"):
                removed_paths.append(p)
            else:
                active_rel_paths.append(p)

    # 2. Static scan on changed lines
    violations = []
    if commit_ref:
        violations = scan_git_commit(
            commit_ref,
            ignore_patterns=ignore_patterns,
            repo_path=abs_repo,
            enabled_packs=enabled_packs,
        )
    elif staged:
        violations = scan_git_staged(
            ignore_patterns=ignore_patterns,
            repo_path=abs_repo,
            enabled_packs=enabled_packs,
        )
    else:
        for rel_p in active_rel_paths:
            if ignore_patterns and is_ignored(rel_p, ignore_patterns, repo_root=abs_repo):
                continue
            full_p = os.path.join(abs_repo, rel_p)
            if not os.path.isfile(full_p):
                continue
            if base_ref:
                d_res = run_git(abs_repo, ["diff", "-U0", base_ref, "--", rel_p])
            else:
                d_res = run_git(abs_repo, ["diff", "-U0", "HEAD", "--", rel_p])
            changed_lines = _parse_diff_added_lines(d_res.stdout)
            if not changed_lines:
                continue
            try:
                with open(full_p, "r", encoding="utf-8", errors="replace") as fp:
                    content = fp.read()
                violations.extend(
                    scan_text(
                        rel_p,
                        content,
                        target_lines=changed_lines,
                        repo_stack=repo_stack,
                        is_commit_mode=True,
                        enabled_packs=enabled_packs,
                        repo_path=abs_repo,
                    )
                )
            except OSError as exc:
                fail_open(f"review_helper.scan_worktree:{rel_p}", exc)

    # 3. Diff-aware duplicate utility check against existing repo *Util/*Helper
    dup_scan = scan_dup_utils(abs_repo)
    existing_method_map: Dict[str, List[str]] = {}
    for u in dup_scan.get("util_classes", []):
        for m in u.get("methods", []):
            if m not in _IGNORED_HELPERS:
                existing_method_map.setdefault(m, []).append(u["file"])

    status_by_path: Dict[str, str] = {
        item["path"]: item.get("status", "") for item in changed_files if item.get("path")
    }
    duplicate_infra_candidates: List[Dict[str, Any]] = []
    design_signals: List[Dict[str, Any]] = []
    modified_public_symbols: List[Tuple[str, str]] = []
    seen_dup: Set[Tuple[str, str]] = set()
    for rel_p in active_rel_paths:
        if commit_ref:
            diff_range = _get_diff_range_for_commit(abs_repo, commit_ref)
            d_res = run_git(abs_repo, ["diff", "-U3"] + diff_range + ["--", rel_p])
        elif base_ref:
            d_res = run_git(abs_repo, ["diff", "-U3", base_ref, "--", rel_p])
        elif staged:
            d_res = run_git(abs_repo, ["diff", "--cached", "-U3", "--", rel_p])
        else:
            d_res = run_git(abs_repo, ["diff", "-U3", "HEAD", "--", rel_p])

        diff_text = d_res.stdout
        added_lines = _extract_added_lines_text(diff_text)
        for line in added_lines:
            candidates = []
            if rel_p.endswith(".java"):
                candidates.extend(m.group(1) for m in _JAVA_ADDED_STATIC_RE.finditer(line))
                for pm in _JAVA_PUBLIC_METHOD_RE.finditer(line):
                    modified_public_symbols.append((rel_p, pm.group(1)))
            elif rel_p.endswith((".ts", ".tsx", ".js")):
                for tm in _TS_ADDED_EXPORT_RE.finditer(line):
                    candidates.append(tm.group(1))
                    modified_public_symbols.append((rel_p, tm.group(1)))
            elif rel_p.endswith(".py"):
                for pym in _PY_PUBLIC_DEF_RE.finditer(line):
                    modified_public_symbols.append((rel_p, pym.group(1)))

            for sym in candidates:
                if sym in _IGNORED_HELPERS:
                    continue
                other_files = [f for f in existing_method_map.get(sym, []) if f != rel_p]
                if other_files and (rel_p, sym) not in seen_dup:
                    seen_dup.add((rel_p, sym))
                    duplicate_infra_candidates.append(
                        {
                            "file": rel_p,
                            "method": sym,
                            "existing_files": sorted(set(other_files)),
                        }
                    )

        # 3b. Architecture & hotpath design signals on Java diff
        if rel_p.endswith(".java") and diff_text and not (
            ignore_patterns and is_ignored(rel_p, ignore_patterns, repo_root=abs_repo)
        ):
            file_content = ""
            if commit_ref:
                show_res = run_git(abs_repo, ["show", f"{commit_ref}:{rel_p}"])
                if show_res.returncode == 0:
                    file_content = show_res.stdout
            elif staged:
                show_res = run_git(abs_repo, ["show", f":{rel_p}"])
                if show_res.returncode == 0:
                    file_content = show_res.stdout
            else:
                full_p = os.path.join(abs_repo, rel_p)
                if os.path.isfile(full_p):
                    try:
                        with open(full_p, "r", encoding="utf-8", errors="replace") as fp:
                            file_content = fp.read()
                    except OSError as exc:
                        file_content = fail_open(f"review_helper.read_java:{rel_p}", exc, default="")
            if file_content:
                design_signals.extend(
                    analyze_file_diff_design_signals(
                        rel_p,
                        diff_text,
                        file_content,
                        repo_root=abs_repo,
                        include_layer_leak=True,
                        is_new_file=status_by_path.get(rel_p, "").startswith("A"),
                    )
                )

    stale_doc_refs = _find_stale_doc_refs(abs_repo, removed_paths)
    doc_impacts = find_doc_impacts_for_files(abs_repo, active_rel_paths)

    # B2: Evaluate critical-path thresholds on changed files
    numstat_by_path: Dict[str, Tuple[int, int]] = {}
    for line in num_res.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        a = int(parts[0]) if parts[0].isdigit() else 0
        d = int(parts[1]) if parts[1].isdigit() else 0
        numstat_by_path[parts[-1].strip()] = (a, d)

    changed_stats = [
        {
            "path": item["path"],
            "status": item.get("status", "M"),
            "added": numstat_by_path.get(item["path"], (0, 0))[0],
            "deleted": numstat_by_path.get(item["path"], (0, 0))[1],
        }
        for item in changed_files
        if item.get("path")
    ]
    critical_path_findings = evaluate_diff_critical_paths(abs_repo, changed_stats)
    impact_callers = _find_public_method_callers(abs_repo, modified_public_symbols, ignore_patterns)
    verify_receipt = _read_verify_receipt(abs_repo)

    return {
        "is_git_repo": True,
        "repo_path": abs_repo,
        "mode": mode_label,
        "changed_files": changed_files,
        "violations": [v.to_dict() for v in violations],
        "design_signals": design_signals,
        "duplicate_infra_candidates": duplicate_infra_candidates,
        "stale_doc_refs": stale_doc_refs,
        "doc_impacts": doc_impacts,
        "critical_path_findings": critical_path_findings,
        "impact_callers": impact_callers,
        "verify_receipt": verify_receipt,
        "existing_utils_count": dup_scan.get("total_utils", 0),
        "existing_utils_sample": [
            {"file": u["file"], "methods": u["methods"][:6]}
            for u in dup_scan.get("util_classes", [])[:12]
        ],
    }


def render_review_packet(
    mode: str,
    repo_path: str,
    diff_analysis: Optional[Dict[str, Any]] = None,
    issue: str = "",
) -> str:
    """Render an independent Cross-Review, Code-Review, or Bug-Triage prompt packet."""
    abs_repo = os.path.abspath(repo_path)
    if mode == "plan":
        lines = [
            "# 🔍 多模型交叉评审请求包 (Cross-Review Plan Packet)",
            "",
            f"- **目标仓库**: `{abs_repo}`",
            f"- **待评审目标 / 方案摘要**: {issue or '(请贴入设计方案或 PLAN.md 内容)'}",
            "",
            "## 评审角色要求（过度防御 / 边界挑刺视角）",
            "请以独立资深架构师身份对该方案做对抗式评审，仅在所有高风险边界达成共识后才允许动手编码：",
            "1. **可读性与范围边界**: 方案是否用人话讲清 UI/API 改动、关键数据流、预计改动文件与 Non-Goals（非机械复述需求）？",
            "2. **既有基建与协议合规**: 是否先检索并复用了既有 `*Util`/`*Helper`/组件？若引入新开源项目或依赖，是否核查过 License（MIT/Apache vs GPL/AGPL）与技术栈兼容性？",
            "3. **极端边界与并发安全**: 重点挑刺并发竞态、空值/异常分支、历史存量数据兼容、长链路超时与环境隔离。",
            "4. **需人工拍板点与验收方式**: 是否明确列出需人工决策的口径，以及分层验收路径（局部单测 → 端到端/人工体验 → 全量回归）与回滚/Safe Mode？",
            "",
            "## 输出格式",
            "- `共识结论`: `[通过 / 需修订后再动手]`",
            "- `阻塞风险清单` (含具体触发条件与修改建议)",
            "- `需人工确认问题`",
        ]
        return "\n".join(lines)

    if mode == "bug-triage":
        lines = [
            "# 🩺 复杂 Bug 独立定位与止损评估包 (Bug Triage & Stop-Loss)",
            "",
            f"- **目标仓库**: `{abs_repo}`",
            f"- **故障/问题现象**: {issue or '(请描述复现步骤、报错日志与已失败的修复轮次)'}",
            "",
            "## 独立分析约束（严禁盲目直接改代码）",
            "当同一个 Bug 连续修复 2~3 轮仍未收敛时，请切换为独立根因定位与置信度评估：",
            "1. **核心根因假设**: 用 2~3 句话直指最可能的一手根因。",
            "2. **直接代码/日志证据**: 仅引用已实际读取的文件路径、行号与日志片段，禁止猜测未核实细节。",
            "3. **置信度评分 (0~100%)**: 明确给出当前根因判断置信度及扣分不确定项。",
            "4. **止损决策门槛**:",
            "   - **≥ 90%**: 给出最小范围精准修复方案与定向验证命令。",
            "   - **70% ~ 89%**: 仅补充最小可复现实验或诊断日志，不扩大代码改动。",
            "   - **< 70%（硬止损触发）**: 停止继续硬改！明确建议砍掉/降级该特性，或提出替代绕行方案（避免把稳定代码改烂）。",
        ]
        return "\n".join(lines)

    if mode == "characterize":
        lines = [
            "# 🧪 遗留核心链路特征测试包 (Characterization / Golden Master Packet - B5)",
            "",
            f"- **目标仓库**: `{abs_repo}`",
            f"- **目标方法/链路**: {issue or '(请指定即将修改的核心类与方法签名)'}",
            "",
            "## 执行纪律（先锁定现有行为，再改动业务逻辑）",
            "在修改任何核心链路或缺乏测试的遗留 Java 8 方法前，必须先通过特征测试将**当前真实输出**固化下来：",
            "1. **零业务改动前置 Commit**: 先只新增特征测试（不改业务代码），跑通并确认它真实捕获了现有行为（含边界/空值/时区/异常分支）。",
            "2. **纯 JUnit 4 + Mockito 2 (可选 ApprovalTests.Java Java 8 兼容版)**:",
            "   - 严禁引入 JUnit 5 (`org.junit.jupiter.*`) 或 PowerMock；",
            "   - 若使用 `ApprovalTests.Java`，请显式锁定兼容 JDK 8 的版本并核查 Apache-2.0 许可；也可直接用 JUnit 4 参数化表驱动快照断言（零新增依赖）。",
            "3. **必覆盖输入矩阵**:",
            "   - 正常主路径样本（典型输入组合）",
            "   - 关键边界样本（`null` / 空串 / 边界时间点 / 临界阈值 / 已拨打 vs 未拨打等）",
            "   - 灰度开关开/关与环境差异（`tcsprod` vs `sigprod`）",
            "4. **改动后验收**: 修改业务代码后运行 `agent-verify --changed-tests`，仅允许**预期变更的分支**快照变化，其余历史行为必须 100% 不变。",
        ]
        return "\n".join(lines)

    # Default: mode == "code"
    da = diff_analysis or {}
    changed = da.get("changed_files", [])
    violations = da.get("violations", [])
    design_signals = da.get("design_signals", [])
    dups = da.get("duplicate_infra_candidates", [])
    stale_docs = da.get("stale_doc_refs", [])
    doc_impacts = da.get("doc_impacts", [])
    cp_findings = da.get("critical_path_findings", [])
    impact_callers = da.get("impact_callers", [])
    receipt = da.get("verify_receipt", {})
    utils_sample = da.get("existing_utils_sample", [])

    lines = [
        "# 🧾 独立代码审查上下文包 (Independent Code Review Packet)",
        "",
        f"- **目标仓库**: `{abs_repo}` (Diff 模式: `{da.get('mode', 'worktree')}`)",
        f"- **变更文件数**: {len(changed)} 个 | **静态命中**: {len(violations)} 处 | **架构/热路径信号**: {len(design_signals)} 处 | **重复基建疑似**: {len(dups)} 处 | **文档影响/过期**: {len(doc_impacts) + len(stale_docs)} 处 | **核心链路提醒**: {len(cp_findings)} 处",
        f"- **本地验证凭证 (`agent-verify`)**: {'已匹配最新代码树' if receipt.get('matches_head') else '尚未匹配或未运行'}",
        "",
        "## 1. 变更文件清单",
    ]
    if changed:
        for item in changed[:30]:
            old = f" (from `{item['old_path']}`)" if item.get("old_path") else ""
            lines.append(f"- `{item['status']}` `{item['path']}`{old}")
    else:
        lines.append("- (当前未检测到工作区/指定范围的 Diff 变更)")

    if cp_findings:
        lines.extend(["", "## 1b. 核心链路门禁提醒 (Critical Paths)"])
        for cf in cp_findings:
            lines.append(f"- `[{cf['rule_id']}]` `{cf['file_path']}` — {cf['message']}（建议: {cf['fix_suggestion']}）")

    if impact_callers:
        lines.extend(["", "## 1c. 被修改公共方法的上游调用方影响面 (Impact Report)"])
        for ic in impact_callers:
            lines.append(
                f"- `{ic['symbol']}()` (`{ic['defined_in']}`) 被以下文件引用: {', '.join(f'`{c}`' for c in ic['callers'])}"
            )

    if doc_impacts:
        lines.extend(["", "## 1d. 绑定代码的文档影响提醒 (DOC-IMPACT)"])
        for di in doc_impacts:
            lines.append(
                f"- `[DOC-IMPACT]` `{di['doc']}` 声明覆盖 {', '.join(f'`{f}`' for f in di['matched_files'])}，请核对文档是否需要同步更新"
            )

    if design_signals:
        lines.extend(["", "## 2. 架构与热路径设计信号（重点复核）"])
        for sig in design_signals[:20]:
            lines.append(
                f"- `[{sig['signal_id']}]` `{sig['file_path']}:{sig['line_no']}` — {sig['message']}（建议: {sig['fix_suggestion']}）"
            )

    if dups:
        lines.extend(["", "## 3. 疑似重复造轮子警报"])
        for d in dups:
            lines.append(
                f"- `{d['file']}` 新增方法 `{d['method']}()` 与既有工具重复: {', '.join(d['existing_files'])}"
            )

    if stale_docs:
        lines.extend(["", "## 4. 删改文件导致的文档过期引用"])
        for sd in stale_docs[:15]:
            lines.append(f"- `{sd['doc']}:{sd['line_no']}` 仍引用已删除/重命名路径 `{sd['stale_ref']}`")

    if utils_sample:
        lines.extend(["", "## 5. 仓库既有工具参考（核查是否充分复用）"])
        for u in utils_sample[:8]:
            ms = ", ".join(f"`{m}()`" for m in u["methods"]) or "-"
            lines.append(f"- `{u['file']}`: {ms}")

    lines.extend(
        [
            "",
            "## 6. 独立 Review 五大必查项",
            "1. **历史主链路非侵入**: 新增前置守卫放行时是否零状态修改、未通过跨方法标志跳过既有拦截/清理逻辑？",
            "2. **数据驱动与热更新**: 语种/租户/渠道特化词表与阈值是否归拢至既有 `*Registry`/`*Config`/`*Spec`，支持独立降级？",
            "3. **热路径与短路成本**: 是否保持廉价 O(1) 长度/空值早退在前，避免无意义对象分配或重复规范化？",
            "4. **边界契约与冗余清理**: `null`/异常边界是否满足 fail-open（或明确契约），是否残留多余 `fallback` / 空 `catch`？",
            "5. **业务闭环与测试质量**: 核心流程是否跑通，是否复用既有基建，是否无低价值/假绿单测？",
        ]
    )
    return "\n".join(lines)

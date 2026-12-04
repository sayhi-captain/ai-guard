# -*- coding: utf-8 -*-
"""
Chinese (`zh`) Localization Catalog for Human-Facing Final Output.
------------------------------------------------------------------
Loaded lazily by `guard_lib.core.i18n` ONLY when the local machine's language
is Chinese (or `AI_GUARD_LANG=zh`). Core rules, source code, and AI-facing
instructions remain pure English for token and reasoning efficiency.
"""

import re
from typing import Any, Dict, List, Tuple

# Keyed UI / CLI / Hook / Report strings
MESSAGES: Dict[str, str] = {
    # --- bin/guard-audit ---
    "bin.audit.archive_path": "归档路径: {path}",
    "bin.audit.badge_needs_review": "待复核",
    "bin.audit.badge_superseded": "已取代",
    "bin.audit.feedback_recorded": "已记录规则处置反馈 `{rule_id}` -> `{disposition}`",
    "bin.audit.lesson_recorded": "已记录踩坑教训 [{scope}] {id} {tag}{commit_hint}: {summary}",
    "bin.audit.lesson_superseded_auto": "已自动将 {count} 条旧踩坑记录 (`{ref}`) 标记为 superseded。",
    "bin.audit.logs_archived": "历史审计日志已安全归档并重置:",
    "bin.audit.logs_reset_empty": "审计日志已重置（无历史数据需要归档）。",
    "bin.audit.promote_not_found": "错误: 在 {path} 中未找到标签 '{tag}' 的踩坑记录。",
    "bin.audit.promotion_triggered": "[沉淀触发] 标签 '{tag}' 已累计出现 {count} 次 (≥2 次)！请立即沉淀为 rules/{scope}/ 规范条目或静态规则。",
    "bin.audit.search_empty": "未找到匹配的踩坑记录。",
    "bin.audit.search_found": "共找到 {count} 条匹配的踩坑记录:",
    "bin.audit.stale_found": "检测到 {count} 条因绑定源码变更而待复核的踩坑记录:",
    "bin.audit.stale_none": "所有绑定源码的活跃踩坑记录均为最新状态。",
    "bin.audit.supersede_not_found": "未找到匹配的活跃踩坑记录: `{ref}`",
    "bin.audit.supersede_ok": "已将匹配 `{ref}` 的 {count} 条活跃踩坑记录标记为 superseded。",
    # --- bin/guard-hygiene ---
    "bin.hygiene.bloated_doc_item": "长文档 `{file}`（{lines} 行，建议精简以控制 Agent 上下文）",
    "bin.hygiene.bloated_map_item": "地图文件超长 `{file}`（{lines} 行 > 上限 {limit} 行，请拆分到专项指南）",
    "bin.hygiene.broken_link_item": "失效链接 `{file}:{line_no}` -> `{ref}` ({kind})",
    "bin.hygiene.churn_item": "`{file}`（{commits} 次提交，+{added}/-{deleted}，返工比 {ratio}）",
    "bin.hygiene.churn_summary": "分析提交数: **{commits}** | 涉及文件数: **{files}** | 高返工热点文件: **{hotspots}**",
    "bin.hygiene.churn_tip": "建议优先将与历史事故重叠的高返工热点文件纳入 `.ai-guard/critical-paths.json`。",
    "bin.hygiene.code_stale_item": "代码变更后绑定文档未同步 `{file}`（变更文件: {files}）",
    "bin.hygiene.dead_proc_item": "已退出测试进程残留记录 `{id}` (PID={pid})，可运行 `guard-ledger proc clean` 清理",
    "bin.hygiene.dir_not_found": "错误: 目录不存在: {path}",
    "bin.hygiene.disabled_test_item": "禁用/跳过测试 `{file}:{line_no}` — {snippet}",
    "bin.hygiene.docs_in_sync": "规则文档与代码元数据完全一致 ({files})",
    "bin.hygiene.docs_out_of_sync": "规则文档与代码不同步: {files}。请运行 `guard-hygiene docs --sync --dir {dir}`。",
    "bin.hygiene.docs_summary": "扫描 Markdown 文档: **{total}** | 失效链接: **{broken}** | 代码绑定陈旧: **{code_stale}** | 时间陈旧: **{stale}** | 冗长 (>300 行): **{bloated}** | 超长地图: **{maps}**",
    "bin.hygiene.docs_synced": "已根据代码元数据同步规则文档: {files}",
    "bin.hygiene.dup_body_item": "结构重复函数体 [{lang}]: {locs}",
    "bin.hygiene.dup_class_item": "同名工具类 `{cls}`: {files}",
    "bin.hygiene.dup_method_item": "跨文件重复方法 `{method}()`: 存在于 {files}",
    "bin.hygiene.dup_utils_summary": "发现工具模块: **{total}** | 同名类冲突: **{classes}** | 跨模块重复方法: **{methods}** | 重复函数体: **{bodies}**",
    "bin.hygiene.file_exists_skip": "文件已存在，跳过覆盖: {path}",
    "bin.hygiene.gitignore_gaps_item": "建议补充 `.gitignore` 条目: {gaps}",
    "bin.hygiene.inline_style_item": "内联样式过多 `{file}`（{count} 处 `style={{{{...}}}}`，请抽离公共类或组件）",
    "bin.hygiene.no_files_to_check": "无可检查文件",
    "bin.hygiene.not_git_repo": "当前目录非 Git 仓库",
    "bin.hygiene.oversized_test_item": "超大测试类 `{file}`（{lines} 行，{methods} 个 @Test 方法）",
    "bin.hygiene.plan_sprawl_item": "历史计划文档堆积 ({count} 份): {sample}... 建议归档清理",
    "bin.hygiene.repeated_color_item": "硬编码色值 `{color}` 在 {count} 个文件中重复出现: {files}",
    "bin.hygiene.report_title": "AI Local Guard 仓库健康巡检报告 (v{version})",
    "bin.hygiene.scaffold_archunit": "已生成 ArchUnit (JUnit 4 / Java 8) 架构测试模板: {path}",
    "bin.hygiene.scaffold_ci": "已生成 CI 门禁与关键路径变异测试模板: {path}",
    "bin.hygiene.scaffold_plans": "已初始化计划生命周期目录: {path}",
    "bin.hygiene.scaffold_progress": "已生成结构化进度追踪文件: {path}",
    "bin.hygiene.scaffold_review_md": "已生成仓库 Review 契约文件: {path}",
    "bin.hygiene.sec_churn": "代码返工热点 (近 {days} 天)",
    "bin.hygiene.sec_docs": "文档园丁巡检",
    "bin.hygiene.sec_dup_utils": "重复工具类与函数体去重",
    "bin.hygiene.sec_styles": "UI 样式与 Design Token 审计",
    "bin.hygiene.sec_tests": "单元测试瘦身巡检",
    "bin.hygiene.sec_workspace": "工作区卫生与台账巡检",
    "bin.hygiene.stale_branch_item": "过期分支台账 `{branch}`（本地分支已删除，请运行 `guard-ledger branch close --branch {branch}`）",
    "bin.hygiene.stale_doc_item": "疑似陈旧文档 `{file}`（落后最新代码提交 {days} 天）",
    "bin.hygiene.stale_plan_item": "滞留活跃计划 `{file}`（已 {days} 天未更新，完成后请移至 `docs/plans/done/`）",
    "bin.hygiene.stale_proc_item": "疑似陈旧测试进程 `{id}` (PID={pid}): {reasons}",
    "bin.hygiene.stray_dir_item": "残留构建/临时目录 `{path}`",
    "bin.hygiene.stray_file_item": "残留临时/转储文件 `{path}`",
    "bin.hygiene.styles_summary": "扫描 UI 文件: **{total}** | 重复硬编码十六进制色值: **{colors}** | 内联样式超标文件: **{inline}**",
    "bin.hygiene.target_dir": "**目标目录**: `{path}`",
    "bin.hygiene.tests_summary": "扫描测试文件: **{total}** | 低价值/无断言: **{trivial}** | 禁用/跳过: **{disabled}** | 超大测试类: **{oversized}**",
    "bin.hygiene.trivial_test_item": "低价值单测 `{file}:{line_no}` — {snippet}",
    "bin.hygiene.workspace_summary": "关联 Worktree: **{worktrees}**（待清理候选: **{cleanup}**）| 残留构建/临时产物: **{dirs}** 目录 / **{files}** 文件 | .gitignore 缺口: **{gaps}** | 本地测试进程: 存活 **{alive}** / 陈旧 **{stale}** / 已退出 **{dead}**",
    "bin.hygiene.wt_clean": "干净可移除",
    "bin.hygiene.wt_cleanup_item": "待清理 Worktree `{path}` (`{branch}`, {state}) — {reasons}",
    "bin.hygiene.wt_dirty": "存在未提交改动",
    # --- bin/guard-ledger ---
    "bin.ledger.branch_close_fail": "无法关闭分支记录: 当前非 Git 仓库或分支名为空。",
    "bin.ledger.branch_closed": "已关闭分支台账 `{branch}` (merged_into: `{merged_into}`)",
    "bin.ledger.branch_list_empty": "（暂无已登记分支）",
    "bin.ledger.branch_list_title": "分支意图台账 (`{repo_path}`, 当前分支: `{current}`)",
    "bin.ledger.branch_register_fail": "当前目录非 Git 仓库或处于游离 HEAD 状态，无法登记分支。",
    "bin.ledger.branch_registered": "已登记分支 `{branch}` (父分支: `{parent}`, 基线: `{base}`, 意图: {intent})",
    "bin.ledger.branch_stale_mark": "Git 分支已删除",
    "bin.ledger.branch_untracked": "未登记的本地分支 ({count} 个): {branches}",
    "bin.ledger.breaker_reset": "已重置分支 `{branch}` 的验证熔断器状态。",
    "bin.ledger.breaker_tripped": "已熔断",
    "bin.ledger.freeze_added": "已冻结 `{id}`: {paths} (原因: {reason})",
    "bin.ledger.freeze_default_reason": "冻结保护",
    "bin.ledger.freeze_list_empty": "（暂未配置冻结路径）",
    "bin.ledger.freeze_mode_include_new": "包含新建文件",
    "bin.ledger.freeze_mode_tracked_only": "仅已追踪文件",
    "bin.ledger.freeze_not_found": "动态冻结列表 `.ai-guard/frozen.json` 中未找到 `{id}`（若定义在 config.json 请手动编辑）。",
    "bin.ledger.freeze_thawed": "已解冻 `{id}`。",
    "bin.ledger.proc_cleaned": "已清理 {dead} 条已退出进程记录。",
    "bin.ledger.proc_cleaned_killed": "已清理 {dead} 条已退出进程记录，并终止 {killed} 个陈旧进程。",
    "bin.ledger.proc_none": "当前暂无已登记的本地测试进程。",
    "bin.ledger.proc_not_found": "未找到进程登记记录 `{id}`",
    "bin.ledger.proc_registered": "已登记进程 `{id}` (PID={pid}, port={port}, HEAD={head})",
    "bin.ledger.proc_unregistered": "已移除进程登记记录 `{id}`",
    # --- bin/guard-prompts ---
    "bin.prompts.clients_empty": "--clients 不能为空。可选客户端: {clients}",
    "bin.prompts.list_summary": "共匹配 {total} 条记录（展示最近 {shown} 条）:",
    "bin.prompts.packet_written": "习惯分析包已写入",
    "bin.prompts.purge_confirm_required": "错误: --all 将清空所有已采集的用户提示词，请附加 --yes 确认。",
    "bin.prompts.purge_done": "清理完成: 已移除 {removed} 条记录，剩余 {remaining} 条。",
    "bin.prompts.storage_dir": "存储目录: {path}",
    "bin.prompts.sync_counts": "新增提示词: {added} | 去重跳过: {deduped} | 过期清理: {pruned} | 累计留存: {total}",
    "bin.prompts.sync_done": "同步完成 ({clients}) | 扫描文件: {scanned}（跳过未变更/过期: {skipped}）",
    "bin.prompts.unsupported_client": "不支持的客户端 '{client}'。支持列表: {clients}",
    # --- bin/guard-release ---
    "bin.release.blocked": "发布门禁未通过，已阻断发布！",
    "bin.release.check_banner": "AI Local Guard 发布门禁检查 (v{version})",
    "bin.release.dir_not_found": "错误: 目录不存在: {path}",
    "bin.release.passed": "发布门禁检查通过！",
    "bin.release.rollback_changed_configs": "变更配置文件: {files}",
    "bin.release.rollback_command": "建议回滚命令: `{cmd}`",
    "bin.release.rollback_target": "目标版本: `{version}` | Commit SHA: `{sha}`",
    "bin.release.rollback_title": "回滚预案 (目标快照: {label} @ {timestamp})",
    "bin.release.snapshot_meta": "版本: {version} | SHA: {sha} | 文件数: {count}",
    "bin.release.snapshot_saved": "已保存发布快照: {path}",
    "bin.release.target_dir": "目标仓库: {repo_path} (版本: {version})",
    # --- bin/guard-review ---
    "bin.review.clean_diff": "本次 Diff 未发现红线违规、架构/热路径信号、重复工具类或文档漂移。",
    "bin.review.diff_title": "AI Local Guard Diff 审查报告 (v{version})",
    "bin.review.dir_not_found": "错误: 目录不存在: {path}",
    "bin.review.doc_impact_item": "`{doc}` 绑定了变更文件 {files}，请确认是否需同步更新",
    "bin.review.dup_item": "`{file}` 新增的 `{method}()` 与既有工具重复: {existing}",
    "bin.review.grouped_item": "共 **{count}** 处 ({files})",
    "bin.review.limit_reached": "**Review 收敛轮次已达上限 (第 {round}/{max_rounds} 轮)**: 请停止盲目循环修改，重新审视方案或运行 `guard-review packet --mode bug-triage`，后续审查请加 `--incremental`。",
    "bin.review.metrics_line": "**变更文件**: {changed} | **红线 ERROR**: {errors} | **规则 WARN**: {warns} | **架构/热路径信号**: {signals} | **疑似重复工具**: {dups} | **文档联动/失效**: {docs} | **关键路径告警**: {cp} | **测试退化**: {reg} | **档位**: `{profile}`",
    "bin.review.packet_written": "Review 审查数据包已写入",
    "bin.review.policy_line": "**仓库 Review 契约**: `{path}` ({lines} 行){over_hint}",
    "bin.review.policy_over_limit": "{lines} 行 > 上限 {max_lines} 行",
    "bin.review.receipt_line": "**本地验证凭证**: {status}",
    "bin.review.receipt_matched": "✅ 已匹配最新工作树",
    "bin.review.receipt_unmatched": "⚠️ 未验证或已过期",
    "bin.review.reset_done": "已重置分支 `{branch}` 的 Review 收敛轮次状态。",
    "bin.review.round_converged": "✅ 本轮已收敛",
    "bin.review.round_line": "**Review 收敛轮次**: `{rno}/{rmax}`{conv_part}{rep_part}",
    "bin.review.round_repeated": "跨轮复发: `{count}` 项",
    "bin.review.sec_critical_paths": "关键路径门禁提醒",
    "bin.review.sec_design_signals": "架构与热路径设计信号",
    "bin.review.sec_doc_drift": "文档漂移与代码绑定影响",
    "bin.review.sec_dup_utils": "Diff 新增方法与既有工具类重复",
    "bin.review.sec_grouped": "按规则聚合明细 (建议一次修复)",
    "bin.review.sec_impact_callers": "改动公共方法的上游调用方 (Impact Callers)",
    "bin.review.sec_regressions": "测试退化告警 (疑似删减测试或弱化断言)",
    "bin.review.sec_violations": "静态规则与红线命中明细",
    "bin.review.stale_doc_item": "`{doc}:{line_no}` 仍引用失效路径 `{stale_ref}`",
    "bin.review.suggestion_label": "建议",
    "bin.review.target_repo": "**目标仓库**: `{repo_path}` (模式: `{mode}`)",
    "bin.review.tests_clean": "未检测到删减测试用例或弱化断言的行为。",
    "bin.review.tier_summary": "**分级汇总**: `Important: {important} | Nit: {nit} | Pre-existing: {pre_existing}`",
    "bin.review.upstream_refs": "上游引用: {callers}",
    # --- bin/guard-ui ---
    "bin.ui.access_url": "访问链接: {url}",
    "bin.ui.banner_title": "AI Local Guard 本地研发治理驾驶舱 (v{version})",
    "bin.ui.listen_addr": "监听地址: http://127.0.0.1:{port} (仅限本机回环)",
    "bin.ui.listen_error": "[guard-ui] 无法监听 127.0.0.1:{port} ({exc})",
    "bin.ui.stop_hint": "按 Ctrl+C 停止服务。",
    "bin.ui.stopped": "[guard-ui] 服务已停止。",
    "bin.ui.token_line": "会话令牌: {token}",
    # --- guard_lib/cli/ai_guard_cli.py ---
    "cli.and_warns": " 及 {warns} 处告警",
    "cli.bypass_non_tty_hint": "请直接阅读上方拦截信息并修复代码，红线问题严禁绕过。",
    "cli.bypass_non_tty_title": "[ai-guard 安全拦截] 拒绝绕过：检测到非交互式终端，禁止 AI 自主禁用守门员！",
    "cli.ci_blocked": "[ai-guard ci] MR/PR 门禁阻断 ({base}..{head}): {blocking} 处阻断项{warn_suffix}",
    "cli.ci_passed": "[ai-guard ci] MR/PR 门禁通过 ({base}..{head}，共扫描 {count} 个变更文件)。",
    "cli.ci_warns": "[ai-guard ci] ({base}..{head}) 检测到 {warns} 处非阻断 WARN 提示:",
    "cli.commit_blocked": "[ai-guard] 红线阻断！提交 ({commit}) 存在 {blocking} 处红线违规{warn_suffix}",
    "cli.commit_warn_only": "[ai-guard 规范提醒] 提交 ({commit}) 存在 {warns} 处提醒 (已放行)",
    "cli.confirm_warn_commit_ok": "[ai-guard] ✅ 检测到人工显式确认 (AI_GUARD_CONFIRM_WARN=1)：已放行 {count} 处 WARN 并记入 audit/bypasses.jsonl。",
    "cli.confirm_warn_staged_ok": "[ai-guard] ✅ 检测到人工显式确认 (AI_GUARD_CONFIRM_WARN=1)：已放行 {count} 处 WARN 并记入 audit/bypasses.jsonl（ERROR 红线不可豁免）。",
    "cli.conflict_skip": "[ai-guard] 检测到正在解决冲突/分支集成 ({state})，跳过扫描。",
    "cli.description_label": "说明",
    "cli.dev_guidance": "开发者处理指引",
    "cli.dir_not_found": "目录不存在: {path}",
    "cli.err_guide_1": "直接阅读上方违规详情并修复代码（移除 FOR UPDATE、改用 javax.*、修复时间戳等）；",
    "cli.err_guide_2": "核心红线（显式数据库锁、事务隔离级别等）无例外情形，严禁绕过；",
    "cli.err_guide_3": "请彻底修复全部违规，切勿强行提交。",
    "cli.error_blocked": "[ai-guard] 安全红线阻断！检测到 {errors} 处违规{warn_suffix}",
    "cli.merge_commit_skip": "[ai-guard] 检测到 Merge 提交 ({commit})，跳过非分支级合并扫描。",
    "cli.packs_header": "AI Local Guard v{version} 规则分包清单 (core / language / team)",
    "cli.packs_usage": "示例: ai-guard --packs core --dir .  或  AI_GUARD_PACKS=core,java,team",
    "cli.post_commit_audit_bypass": "本次提交绕过了 pre-commit 检查（通过 git commit --no-verify）。",
    "cli.post_commit_audit_logged": "已将 {count} 处违规记录至 audit/bypasses.jsonl 供合规审计。",
    "cli.post_commit_audit_title": "[ai-guard 补偿审计告警] 提交 ({commit}) 包含红线或告警代码！",
    "cli.rule_count": "{count} 条规则",
    "cli.scan_clean": "[ai-guard] 扫描完成：未发现红线违规或事故隐患。",
    "cli.scope_core": "全语言核心 [core]",
    "cli.scope_language": "语言专项包 [language]",
    "cli.scope_local": "仓库私有包 [local]",
    "cli.scope_public": "公共通用 [public]",
    "cli.scope_team": "团队独有 [team]",
    "cli.skip_guard_clean": "[ai-guard] 检测到 SKIP_GUARD=1：未发现违规，已放行提交。",
    "cli.skip_guard_logged": "[ai-guard] 检测到 SKIP_GUARD=1：已放行提交并将 {count} 处违规记录至 audit/bypasses.jsonl。",
    "cli.warn_allowed": "[ai-guard 规范提醒] 检测到 {count} 处告警提醒 (已放行提交)",
    "cli.warn_guide_1": "优先就地修复告警（清理低价值单测、补齐 rollbackFor、复用 EnvUtil 等）；",
    "cli.warn_guide_2": "若确需保留，请向开发者完整展示所有告警并获得显式确认后执行:",
    "cli.warn_guide_3": "AI_GUARD_CONFIRM_WARN=1 git commit ...  （或行内 // guard:ignore <RULE>: <原因>）",
    "cli.warn_strict_blocked": "[ai-guard] WARN 硬阻断（修复或人工确认后提交）：检测到 {count} 处告警",
    # --- guard_lib/core/audit_analytics.py ---
    "core.audit.lesson_stale_reason": "关联源码自 `{commit}` 后发生变更 ({files})，请复核该教训是否仍适用",
    "core.audit.log_label_agent_hooks": "Agent 编辑期护栏",
    "core.audit.log_label_bypasses": "绕过 / 豁免",
    "core.audit.log_label_interceptions": "拦截事件",
    "core.audit.log_label_lessons": "人工踩坑",
    "core.audit.promote_history": "  - 历史复发记录 (共 {count} 次): {summaries}",
    "core.audit.promote_step1": "## 1. 写入研发规范 (`AGENTS.md` / `{doc}` / `rules/core/REVIEW-CHECKLIST.md`)",
    "core.audit.promote_step2": "## 2. 推荐：新增为仓库本地声明式规则包 (`.ai-guard/packs/{slug}.json`，无需改核心引擎)",
    "core.audit.promote_step3": "## 3. 或沉淀进全局静态规则包 (`{pack_dir}/`)",
    "core.audit.promote_title": "# 🚀 规则沉淀模板: `{tag}` (累计 {count} 次, scope={scope})",
    "core.audit.report_all_healthy": "✅ **全部规则运行健康**，未检测到过严规则或核心红线绕过。",
    "core.audit.report_base_dir": "- **基准目录**: `{base_dir}` (审计目录: `{audit_dir}`)",
    "core.audit.report_bypass_code": "- **放行代码**: `{code}`",
    "core.audit.report_bypass_file": "- **目标文件**: `{file_path}:{line_no}`",
    "core.audit.report_bypass_item_header": "### {idx}. 规则 `{rule_id}` (绕过时间: {ts}){noise_tag}",
    "core.audit.report_bypass_reason": "- **绕过/豁免原因**: `{reason}`",
    "core.audit.report_bypass_repo": "- **所属仓库**: `{repo}` (分支: `{branch}`)",
    "core.audit.report_bypasses": "- **人工绕过/豁免总数**: {total} (业务分支: {dev} / release 合并带入: {release})",
    "core.audit.report_empty_all": "ℹ️ 暂无拦截或绕过审计日志（尚未触发违规或刚部署完成）。",
    "core.audit.report_empty_since": "ℹ️ 在 `--since {since}` 时间窗内暂无拦截、绕过或踩坑记录。",
    "core.audit.report_feedback_rule_row": "  - `{rule_id}`: fixed={fixed}, intentional={intentional}, rejected={rejected}, ignored={ignored} (噪声率 `{noise_rate}%`)",
    "core.audit.report_feedback_summary": "- **人工处置反馈** (共 **{total}** 条，噪声率 `{noise_rate}%`): `fixed={fixed}` | `intentional={intentional}` | `rejected={rejected}` | `ignored={ignored}`",
    "core.audit.report_filtered_test": "- **已自动过滤测试/临时噪声**: {count} 条 (`source=test`，传 `--include-test` 可查看)",
    "core.audit.report_footer": "*💡 本报告由 `guard-audit` 生成。记录踩坑请运行 `guard-audit --record-lesson <tag> <summary> --scope common|team`。*",
    "core.audit.report_frozen_guidance": "  > **处置建议**: 该规则属于核心安全红线，**严禁放宽规则**，请人工复核涉事绕过代码。",
    "core.audit.report_frozen_heading": "### 🚫 核心红线绕过告警 (严禁放宽)",
    "core.audit.report_frozen_item": "- ⚠️ **规则 `{rule_id}` 被人工绕过 {count} 次！**",
    "core.audit.report_interceptions": "- **拦截事件总数**: {count}",
    "core.audit.report_large_logs": "> ⚠️ **日志体积提醒**: 检测到较大审计日志: {logs}。可运行 `guard-audit --clear-logs` 安全归档。",
    "core.audit.report_lessons": "- **人工复盘踩坑记录**: {count}",
    "core.audit.report_matrix_header": "| 规则 ID | 规则包 | 拦截次数 | 业务绕过 | release带入 | 业务豁免率 | 健康态评估 |",
    "core.audit.report_no_clusters": "ℹ️ 当前时间窗内暂无达到 ≥2 次阈值的复发踩坑聚簇。",
    "core.audit.report_release_noise_tag": " [仅 release 合并带入]",
    "core.audit.report_repeated_lesson_action": "  > **行动建议**: 按 ≥2 次沉淀规则，请尽快固化到 `{target_dir}` 或写入 `{target_rules_dir}` 与 `REVIEW-CHECKLIST.md`。",
    "core.audit.report_repeated_lesson_item": "- 📌 标签 **`{tag}`** (`scope={scope}`) 已累计复发 **{count}** 次！最新摘要: {summary}",
    "core.audit.report_repeated_lessons_heading": "### 2. 人工复盘踩坑已达沉淀阈值 (≥2 次 -> 固化为硬规则)",
    "core.audit.report_repeated_rule_action": "  > **行动建议**: 请在对应仓库 `AGENTS.md` 与 `{target_doc}` 强化约束，并确认编辑期 `guard-agent-hook` 已启用。",
    "core.audit.report_repeated_rule_item": "- 🔥 **`{rule_id}`** (`{pack}`) 累计触发 **{count}** 次 (涉及仓库: `{repos}`)",
    "core.audit.report_repeated_rules_heading": "### 1. 高频复发静态规则",
    "core.audit.report_review_runs": "- **Review 轮次统计**: 共 **{total_runs}** 轮 | 收敛 **{converged_cycles}** 次 | 平均 `cycles-to-pass`: **{avg_cycles}** | 最大轮次: **{max_round}** | 超限 (≥3 轮): **{over_limit}**",
    "core.audit.report_sec1": "## 1. 规则执行健康度矩阵",
    "core.audit.report_sec2": "## 2. 最近人工绕过 / 豁免明细",
    "core.audit.report_sec2_intro": "人工豁免通常意味着 **特殊业务场景、规则误报或历史代码兼容需求**，建议定期复核。",
    "core.audit.report_sec3": "## 3. 规则调优与风险处置建议",
    "core.audit.report_sec4": "## 4. 重复踩坑聚簇 (≥2 次待沉淀候选)",
    "core.audit.report_sec5": "## 5. Review 收敛效率与人工处置噪声分布",
    "core.audit.report_since": "- **统计时间窗**: `--since {since}` (起始时间: `{cutoff}`)",
    "core.audit.report_strict_guidance": "  > **调优建议**: 请检查绕过代码行是否为测试、注释或合理惯用法，收敛规则边界后运行 `tests/run-tests.sh` 验证。",
    "core.audit.report_strict_heading": "### 🛠️ 待调优规则候选 (疑似过严)",
    "core.audit.report_strict_item": "- 🔧 **规则 `{rule_id}` 业务豁免率达 {ratio:.1f}% (共 {count} 次绕过)**",
    "core.audit.report_title": "# 🛡️ AI Local Guard 审计与规则健康度报告 (v{version})",
    "core.audit.status_frozen_bypass": "⚠️ 核心红线被绕过",
    "core.audit.status_healthy": "正常",
    "core.audit.status_occasional_bypass": "⚡ 存在偶尔豁免",
    "core.audit.status_overly_strict": "🚨 疑似过严 / 误报率偏高",
    "core.audit.status_release_only": "ℹ️ 仅 release 合并带入",
    # --- guard_lib/core/cli_io.py ---
    "core.cli_io.written_label": "已写入",
    # --- guard_lib/core/doctor.py ---
    "core.doctor.agent_exists_not_wired": "文件存在但尚未接入 ai-guard: {path} (请运行 ./install.sh --setup-agents)",
    "core.doctor.agent_not_configured": "未配置: {path} (请运行 ./install.sh --setup-agents)",
    "core.doctor.agent_read_failed": "读取失败: {path}",
    "core.doctor.agent_unconfigured_default": "{path} (请运行 ./install.sh --setup-agents)",
    "core.doctor.audit_dir_unwritable": "不可写: {path}",
    "core.doctor.audit_dir_writable": "就绪 (可写): {path}",
    "core.doctor.cli_no_exec": "缺少可执行权限: {path}",
    "core.doctor.cli_not_deployed": "未部署: {name}",
    "core.doctor.config_sources": "来源: {sources}",
    "core.doctor.fmt_audit_dir_fail": "  [FAIL] 审计日志目录不可写: {path}",
    "core.doctor.fmt_audit_dir_ok": "  [OK] 审计日志目录就绪 (可写): {path}",
    "core.doctor.fmt_cli_info": "  [INFO] CLI 未部署: {name}",
    "core.doctor.fmt_cli_ok": "  [OK] CLI 就绪: {name}",
    "core.doctor.fmt_cli_warn": "  [WARN] CLI 缺少可执行权限: {path}",
    "core.doctor.fmt_effective_config": "  [INFO] 当前生效配置: {summary}",
    "core.doctor.fmt_git_fail": "  [FAIL] Git 环境异常: {version}",
    "core.doctor.fmt_git_ok": "  [OK] Git 环境: {version}",
    "core.doctor.fmt_hook_latency_ok": "  [OK] Hook 延迟预算健康: p50={p50}ms / p95={p95}ms ({samples} 次采样)",
    "core.doctor.fmt_hook_latency_warn": "  [WARN] Hook 延迟超出预算: PostToolUse p95={p95}ms > {budget}ms",
    "core.doctor.fmt_hooks_dir_fail": "  [FAIL] Hooks 目录缺失: {path}",
    "core.doctor.fmt_hooks_path_ok": "  [OK] 全局 core.hooksPath 已锁定: {current}",
    "core.doctor.fmt_hooks_path_warn": "  [WARN] 全局 core.hooksPath 当前为 '{current}'，建议设为 '{expected}'",
    "core.doctor.fmt_hooks_shims_ok": "  [OK] Hook 转发垫片完整: {executable}/{total} 个 Hook 可执行",
    "core.doctor.fmt_jdk_info_mismatch": "  [INFO] 系统默认 JDK: {version}（项目期望 JDK {expected} [来源: {source}]，agent-verify 将自动定位）",
    "core.doctor.fmt_jdk_info_missing": "  [INFO] 未检测到 java 命令",
    "core.doctor.fmt_jdk_info_missing_expected": "  [INFO] 未检测到 java 命令（项目期望 JDK {expected} [来源: {source}]）",
    "core.doctor.fmt_jdk_ok_default": "  [OK] 系统默认 JDK: {version}",
    "core.doctor.fmt_jdk_ok_match": "  [OK] 当前 JDK 版本: {version}（匹配项目 JDK {expected}，来源: {source}）",
    "core.doctor.fmt_pack_ok": "  [OK] 规则包已加载: {name} [{scope}] ({count} 条规则)",
    "core.doctor.fmt_precommit_warn_gate": "  [INFO] pre-commit WARN 门禁策略: {mode}（默认 warn=仅提醒 / error=阻断直到修复或确认）",
    "core.doctor.fmt_prompt_store_info": "  [INFO] 用户提示词档案索引: 未同步（运行 guard-prompts sync · {path}）",
    "core.doctor.fmt_prompt_store_ok": "  [OK] 用户提示词档案索引: {total} 条（留存 {days} 天 · {path}）",
    "core.doctor.fmt_python_fail": "  [FAIL] Python 运行环境: {version}（要求 >= 3.7）",
    "core.doctor.fmt_python_ok": "  [OK] Python 运行环境: {version} (>= 3.7)",
    "core.doctor.fmt_verify_gate": "  [INFO] pre-push 本地验证门禁: {mode}（可选: warn / error / off）",
    "core.doctor.footer_all_ok": "  🎉 全部核心健康检查通过！AI Local Guard 工作正常。",
    "core.doctor.footer_has_issues": "  ⚠️ 检测到环境异常项，请逐一排查上方明细。",
    "core.doctor.header": "  🏥 AI Local Guard (ai-guard v{version}) 环境健康诊断",
    "core.doctor.hook_latency_empty": "暂无 Hook 延迟采样（PostToolUse 预算 <= {budget}ms）",
    "core.doctor.hook_latency_exceeded": "PostToolUse p95={p95}ms 超出 {budget}ms 预算（{samples} 次采样）",
    "core.doctor.hook_latency_ok": "p50={p50}ms / p95={p95}ms (PostToolUse p95={post_p95}ms <= {budget}ms，{samples} 次采样)",
    "core.doctor.hooks_path_mismatch": "当前: '{current}'，建议: '{expected}'",
    "core.doctor.hooks_path_read_err": "无法读取全局 Git 配置: {err}",
    "core.doctor.hooks_shims_detail": "{executable}/{total} 个 Hook 可执行",
    "core.doctor.java_not_detected": "未检测到 java 命令",
    "core.doctor.jdk_match_detail": "{version}（匹配项目 JDK {expected}，来源: {source}）",
    "core.doctor.jdk_mismatch_detail": "{version}（项目期望 JDK {expected} [来源: {source}]，agent-verify 将自动定位）",
    "core.doctor.label_audit_dir": "审计日志目录",
    "core.doctor.label_effective_config": "当前仓库生效配置",
    "core.doctor.label_git": "Git 环境",
    "core.doctor.label_git_error": "Git 执行异常",
    "core.doctor.label_git_missing": "未检测到 Git",
    "core.doctor.label_hook_latency": "Hook 延迟预算 (p95)",
    "core.doctor.label_hooks_dir_missing": "Hooks 目录缺失",
    "core.doctor.label_hooks_path": "全局 core.hooksPath",
    "core.doctor.label_hooks_path_ok": "全局 core.hooksPath 已锁定",
    "core.doctor.label_hooks_shims_ok": "Hook 转发垫片",
    "core.doctor.label_jdk_current": "当前 JDK 版本",
    "core.doctor.label_jdk_default": "系统默认 JDK",
    "core.doctor.label_jdk_env": "JDK 环境",
    "core.doctor.label_pack_loaded": "规则包已加载: {name}",
    "core.doctor.label_precommit_warn_gate": "pre-commit WARN 门禁策略",
    "core.doctor.label_prompt_store": "用户提示词档案索引",
    "core.doctor.label_python": "Python 运行环境",
    "core.doctor.label_verify_gate": "pre-push 本地验证门禁",
    "core.doctor.pack_detail": "[{scope}] ({count} 条规则)",
    "core.doctor.precommit_warn_gate_detail": "{mode}（默认 warn=仅提醒 / error=阻断直到修复或确认）",
    "core.doctor.prompt_store_empty": "尚未同步（运行 guard-prompts sync · 留存 {days} 天 · {path}）",
    "core.doctor.prompt_store_ready": "{total} 条提示词（留存 {days} 天 · {path}）",
    "core.doctor.python_need_upgrade": "{version}（要求 >= 3.7）",
    "core.doctor.verify_gate_detail": "{mode}（可选: warn / error / off）",
    # --- guard_lib/core/eval_runner.py ---
    "core.eval_runner.all_passed": "✅ 全部历史事故样本精准召回，且干净基线零误报。",
    "core.eval_runner.fp_heading": "## ⚠️ 干净样本误报明细",
    "core.eval_runner.fp_item": "- `{id}` {title} (`{file_name}`): 意外命中 `{rules}`",
    "core.eval_runner.fp_line": "- **干净基线误报**: **{fp}/{total}** (`{pct}%` | 阻断类误报: `{blocking}`)",
    "core.eval_runner.missed_heading": "## ❌ 历史事故漏报明细",
    "core.eval_runner.missed_item": "- `{id}` {title} (`{file_name}`): 期望 `{expected}`，实际 `{actual}`",
    "core.eval_runner.no_hit": "无命中",
    "core.eval_runner.recall_line": "- **历史事故召回**: **{hits}/{total}** (`{pct}%`)",
    "core.eval_runner.report_title": "# 🧪 历史事故与误报回归评测报告 ({verdict})",
    "core.eval_runner.suite_line": "- **评测套件**: `{name}` (`{path}`)",
    # --- guard_lib/core/git_utils.py ---
    "core.git_utils.untracked_guardignore": "[ai-guard] ⚠️  [安全提示] 检测到未纳入 Git 追踪的 .guardignore 文件。未提交的忽略规则不会被应用，以防未经授权绕过。",
    "core.git_utils.wildcard_guardignore_blocked": "[ai-guard] ⚠️  [安全拦截] .guardignore 中禁止使用通配符 '{pattern}'（防止屏蔽全仓文件），已忽略该条目。",
    # --- guard_lib/core/maven_fallback.py ---
    "core.maven_fallback.javac_exec_failed": "执行 {javac_bin} 失败: {err}",
    "core.maven_fallback.no_target_tests": "没有可编译的目标 Java 测试文件。",
    # --- guard_lib/core/scanner.py ---
    "core.scanner.redline_block_tag": "[ai-guard 红线拦截]",
    "core.scanner.staged_fail_closed": "[ai-guard] 🚫 暂存区扫描出现内部异常，已阻断提交 (Fail-Closed) 以防安全绕过！",
    "core.scanner.suppress_block_tag": "[ai-guard 抑制拦截]",
    "core.scanner.suppress_missing_reason": "第 {line_no} 行: 抑制规则 [{rule_id}] 必须附带理由，格式: // guard:ignore {rule_id} <原因>",
    "core.scanner.unsuppressible_redline": "规则 [{rule_id}] 属于绝对安全红线，严禁添加 guard:ignore 绕过！",
    "core.scanner.wildcard_suppress_forbidden": "第 {line_no} 行: 严禁使用通配符 '*' 批量抑制规则！",
    # --- guard_lib/core/verify_selector.py ---
    "core.verify_selector.diff_symbol_narrowed": "按 Diff 变更符号收敛 {stem} 候选单测 ({total} -> {kept})，跳过无关候选: {skipped}",
    # --- guard_lib/agent_hook/handler.py ---
    "hook.action_required": "必须处理",
    "hook.confirm_warn_deny": "禁止 AI 单方面传入 AI_GUARD_CONFIRM_WARN=1 绕过 WARN 门禁。",
    "hook.confirm_warn_force_ask": "[ai-guard 人工确认门禁] AI 请求使用 AI_GUARD_CONFIRM_WARN=1 放行 WARN 提交（ERROR 红线仍阻断）。请确认你已审阅全部 WARN 明细后再批准。",
    "hook.confirm_warn_hint": "请先向开发者完整展示所有 WARN 明细，由其确认后执行 `AI_GUARD_CONFIRM_WARN=1 git commit ...` 或批准行内 `// guard:ignore`。",
    "hook.edit_check_user_summary": "`{file}` 命中 {errors} 个 ERROR、{warns} 个 WARN",
    "hook.edit_check_user_title": "ai-guard 编辑期检查",
    "hook.git_gate_user_title": "ai-guard Git 门禁报告 ({status} · {count} 项)",
    "hook.git_status_blocked": "已阻断提交/推送",
    "hook.git_status_recorded": "已记录告警",
    "hook.line_label": "第",
    "hook.post_error_banner": "[guard-agent-hook PostToolUse 阻断] 编辑文件存在 {count} 处红线违规:",
    "hook.post_error_footer": "请立即修复上方红线违规后再继续。",
    "hook.post_test_hygiene_banner": "[guard-agent-hook PostToolUse 测试卫生阻断] 检测到低价值或堆量单测:",
    "hook.post_test_hygiene_footer": "请移除低价值用例，仅保留核心业务逻辑单测。",
    "hook.post_warn_banner": "[guard-agent-hook PostToolUse 规范提醒] 检测到 {count} 处告警（提交时提醒，建议顺手修复）:",
    "hook.pre_block_prefix": "[guard-agent-hook PreToolUse 阻断]",
    "hook.suggested_action": "建议处理",
    "hook.test_hygiene_tip": "请移除无断言/POJO/纯 Mock 自证/机械堆量单测，仅保留核心业务逻辑测试。",
    # --- guard_lib/hygiene/branch_ledger.py ---
    "hygiene.branch_ledger.detached_head": "当前处于游离 HEAD 状态，已跳过分支基线检查。",
    "hygiene.branch_ledger.disallowed_release_parent": "[LSN-008 分支基线告警] 分支 `{branch}` 切自发布分支 `{parent}`（严禁从 release/* 切需求/修复分支），请基于 {allowed} 重新创建。",
    "hygiene.branch_ledger.intent_filled": "，意图: {intent}",
    "hygiene.branch_ledger.intent_missing": "（未填写意图）",
    "hygiene.branch_ledger.not_git_repo": "当前非 Git 仓库，已跳过分支基线检查。",
    "hygiene.branch_ledger.on_baseline": "当前位于受控基线分支 `{branch}`。",
    "hygiene.branch_ledger.parent_not_allowed": "分支 `{branch}` 登记的父分支 `{parent}` 不在允许基线列表 ({allowed}) 中，请核对基线。",
    "hygiene.branch_ledger.registered_ok": "分支 `{branch}` 已登记（父分支 `{parent}`，基线 `{base_sha}`{intent_note}）。",
    "hygiene.branch_ledger.unregistered": "分支 `{branch}` 尚未登记到分支台账，请运行 `guard-ledger branch register --intent \"...\" --parent <parent>` 记录意图与父分支。",
    # --- guard_lib/hygiene/churn_analyzer.py ---
    "hygiene.churn_analyzer.not_git_repo": "目标目录非 Git 仓库，无法统计代码返工热点。",
    # --- guard_lib/hygiene/critical_paths.py ---
    "hygiene.critical_paths.any_matching_test": "任意匹配测试",
    "hygiene.critical_paths.none": "（无）",
    "hygiene.critical_paths.receipt_missing_match": "修改关键路径 `{cid}` 必须执行匹配 {test_globs} 的单元测试；当前验证凭证仅执行了 {executed}。",
    "hygiene.critical_paths.receipt_no_tests": "关键路径 `{cid}` 要求推送前运行相关测试 ({tests})，但当前验证凭证未执行任何测试 (mode={mode})。",
    "hygiene.critical_paths.user_banner": "> [!IMPORTANT] **已触发关键路径保护**: `{rel_path}` (`{ids}`)",
    "hygiene.critical_paths.user_entry": "- **关键路径 `{cid}`** (负责人: `{owner}`)",
    "hygiene.critical_paths.user_entry_with_max": "- **关键路径 `{cid}`** (负责人: `{owner}`，最大改动 <= {max_lines} 行)",
    "hygiene.critical_paths.user_invariant": "  - 核心不变量: {inv}",
    "hygiene.critical_paths.user_requirements": "  - 门禁要求: `{reqs}`",
    "hygiene.critical_paths.user_tests": "  - 必跑测试: {tests}",
    # --- guard_lib/hygiene/frozen_paths.py ---
    "hygiene.frozen_paths.builtin_migrations_reason": "已提交的 Flyway/Liquibase 版本化迁移脚本禁止修改（会破坏生产 checksum，请新增更高版本号迁移脚本）",
    "hygiene.frozen_paths.default_reason": "已冻结保护",
    "hygiene.frozen_paths.denied": "[冻结路径拦截] `{target}` 属于冻结清单 `{entry_id}` ({reason})，禁止修改。",
    "hygiene.frozen_paths.fix_hint": "严禁通过修改冻结文件来凑过实现；如确需调整范围，请先请开发者执行 `guard-ledger freeze thaw <id>` 解冻。",
    # --- guard_lib/hygiene/infra_indexer.py ---
    "hygiene.infra_indexer.empty_row": "| （未发现 `*Util`/`*Helper` 或 TS/JS 工具模块） | - | - | - |",
    "hygiene.infra_indexer.methods_more": " (共 {count} 个)",
    "hygiene.infra_indexer.notice": "> AI 助手在新增工具方法前**必须先检索本索引**，禁止重复造轮子。",
    "hygiene.infra_indexer.table_header": "| 模块 / 类名 | 包名 / 目录 | 路径 | 导出方法 / 符号 |",
    "hygiene.infra_indexer.title": "# 既有基建与公共工具类索引 (Infra Index)",
    # --- guard_lib/hygiene/process_ledger.py ---
    "hygiene.process_ledger.head_changed": "HEAD 已变更 ({old_sha} -> {new_sha})",
    "hygiene.process_ledger.port_not_listening": "端口 {port} 未监听",
    "hygiene.process_ledger.source_modified": "工作区存在晚于进程启动时间的源码修改，测试可能正在命中旧进程",
    # --- guard_lib/hygiene/release_gate.py ---
    "hygiene.release_gate.branch_not_repo": "当前目录非 Git 仓库，跳过分支基线检查。",
    "hygiene.release_gate.file_missing": "{path}(缺失)",
    "hygiene.release_gate.git_clean": "工作树干净，无未提交改动。",
    "hygiene.release_gate.git_dirty": "工作树存在 {count} 处未提交改动，请在发布前干净提交。",
    "hygiene.release_gate.git_not_repo": "当前目录非 Git 仓库，跳过干净工作树检查。",
    "hygiene.release_gate.no_snapshot": "尚未保存任何发布快照。请先在发布前运行 `guard-release snapshot --dir .`。",
    "hygiene.release_gate.receipt_missing": "缺少本地验证凭证 (.git/.ai_guard_verified)；请先运行 `agent-verify --full-verify`（或 `--changed-tests`）。",
    "hygiene.release_gate.receipt_mode_invalid": "当前验证模式 '{mode}' 不满足要求 {allowed_modes}，请补跑测试验证。",
    "hygiene.release_gate.receipt_read_error": "读取本地验证凭证失败: {error}",
    "hygiene.release_gate.receipt_skipped": "未配置严格验证模式且非 Maven 仓库，跳过凭证检查。",
    "hygiene.release_gate.receipt_stale": "本地验证凭证已过期（与当前 HEAD 树不匹配），请重新运行 `agent-verify`。",
    "hygiene.release_gate.receipt_valid": "本地验证凭证有效 (mode={mode}, timestamp={timestamp})。",
    "hygiene.release_gate.revert_cmd": "git revert --no-edit {latest_sha}  # 或先核对差异: git diff {target_sha}..HEAD",
    "hygiene.release_gate.safe_mode_missing": "缺少 Safe Mode / 降级兜底标记: {markers}",
    "hygiene.release_gate.safe_mode_passed": "已校验 {count} 处 Safe Mode / 降级兜底标记均存在。",
    "hygiene.release_gate.safe_mode_skipped": "未配置 safe_mode_markers。",
    "hygiene.release_gate.static_blocking": "静态扫描发现 {count} 处阻断项（如 {sample}）。",
    "hygiene.release_gate.static_passed": "静态扫描通过（{warnings} 处非阻断告警）。",
    "hygiene.release_gate.version_not_bumped": "版本号 `{version}` 与上次发布快照相同但 HEAD 已变更，发布前请升级版本号。",
    "hygiene.release_gate.version_skipped": "未指定 --version 且 .ai-guard-release.json 中未配置 version_files。",
    "hygiene.release_gate.version_synced": "版本号 `{version}` 在所有声明文件与发布快照中保持一致。",
    "hygiene.release_gate.version_unsynced": "目标版本号 `{version}` 尚未同步更新到: {files}",
    # --- guard_lib/hygiene/review_helper.py ---
    "hygiene.review_helper.doc_impact_msg": "绑定了变更文件: {files}",
    "hygiene.review_helper.dup_infra_msg": "新增 `{method}()` 与既有公共工具重复",
    "hygiene.review_helper.not_git_repo": "目标目录非 Git 仓库。",
    "hygiene.review_helper.stale_doc_msg": "仍引用已删除/重命名路径 `{stale_ref}`",
    # --- guard_lib/hygiene/test_regression.py ---
    "hygiene.test_regression.deleted_file": "删除了整个测试文件，但对应被测类并未删除",
    "hygiene.test_regression.extra_total": "（共 {total} 个）",
    "hygiene.test_regression.message": "[反测试删减] {detail}；如确属合理重构，请向开发者确认后执行 `agent-verify --allow-test-reduction`",
    "hygiene.test_regression.removed_tests": "删减了 @Test 方法 {listed}{extra} ({old_count} -> {new_count})",
    "hygiene.test_regression.weakened_assertions": "断言数量减少: {detail}",
    # --- guard_lib/hygiene/verify_breaker.py ---
    "hygiene.verify_breaker.current_scope": "（当前改动范围）",
    "hygiene.verify_breaker.user_notice": "> [!CAUTION] **验证熔断器已触发**（分支 `{branch}` 已连续失败 **{fails}/{threshold}** 次）\n\n- 改动范围: {files}\n- 建议动作: 停止盲目重试，立即运行 `guard-review packet --mode bug-triage` 进行根因止损排查。",
    # --- guard_lib/hygiene/workspace_hygiene.py ---
    "hygiene.workspace_hygiene.wt_merged": "分支已合入 HEAD",
    "hygiene.workspace_hygiene.wt_prunable": "目录已缺失 / 可清理 (git worktree prune)",
    "hygiene.workspace_hygiene.wt_stale": "已 {age_days} 天无新提交",
    # --- guard_lib/prompts/analyzer.py ---
    "prompts.analyzer.no_clusters_hint": "本地未聚合出 ≥2 次的重复纠偏聚簇；可运行 `guard-prompts packet` 导出明细交由 AI 做语义聚类。",
    "prompts.analyzer.rep_corr_row": "{idx}. **[{count} 次 / {sessions} 个会话 | 均分 {avg_score}]** (`{categories}`): {representative}",
    "prompts.analyzer.rep_open_row": "{idx}. **[{count} 次 / {sessions} 个会话]** ({clients}): {representative}",
    "prompts.analyzer.section_by_client": "## 1. 按客户端分布",
    "prompts.analyzer.section_rep_corr": "## 3. 重复纠偏聚簇 (≥2 次)",
    "prompts.analyzer.section_rep_open": "## 4. 跨会话开场约束聚簇 (≥2 个会话)",
    "prompts.analyzer.section_weekly": "## 2. 每周纠偏率趋势",
    "prompts.analyzer.stats_clusters": "- **待沉淀候选聚簇**: {corr_clusters} 个纠偏聚簇 · {open_clusters} 个开场习惯聚簇",
    "prompts.analyzer.stats_corrections": "- **疑似纠偏 / 硬约束**: {count} 条 (**纠偏率: {rate}%**)",
    "prompts.analyzer.stats_effective": "- **有效提示词**: {effective} 条（共采集 {total}，已过滤短确认噪声 {noise}、纯翻译 {translation}，覆盖 {sessions} 个会话）",
    "prompts.analyzer.stats_opening": "- **开场约束**: {count} 条",
    "prompts.analyzer.stats_scope": "- **统计范围**: `--since {since}`",
    "prompts.analyzer.stats_title": "# AI 提示词与纠偏习惯统计 (v{version})",
    "prompts.analyzer.table_by_client": "| 客户端 | 有效条数 | 总条数 | 纠偏条数 |",
    "prompts.analyzer.table_weekly": "| 周次 | 有效条数 | 纠偏条数 | 纠偏率 |",
    "prompts.analyzer.unlinked_repo": "（未关联仓库）",
    # --- guard_lib/packs/__init__.py & ui_server/api.py ---
    "pack.desc.core": "全语言核心规则包 (AI 代码质量/防腐化/测试瘦身 + 通用静态安全)",
    "pack.desc.java": "Java 语言专项规则包 (Java 8 遗留栈/中间件兼容 + Java 静态安全审查)",
    "pack.desc.team": "团队独有规则包 (LSN-001~012 生产事故防线 + 阿里云 RocketMQ ONS 选型 + 分支规范)",
    "pack.desc.local": "仓库私有声明式规则包 (.ai-guard/packs/*.json)",
    "pack.category.local": "仓库私有规则",
    "pack.category.core_security": "通用静态安全",
    "pack.category.ai_hygiene": "AI 代码质量",
    "pack.category.java_security": "Java 静态安全",
    "pack.category.java_legacy": "Java 8 遗留栈",
    "pack.category.team_lessons": "团队生产事故防线",
    "pack.category.team_middleware": "团队中间件",
    "ui.pack_desc.core": "全语言核心规则包 (AI 代码质量/防腐化/测试瘦身 + 通用静态安全)",
    "ui.pack_desc.java": "Java 语言专项规则包 (Java 8 遗留栈/中间件兼容 + Java 静态安全审查)",
    "ui.pack_desc.team": "团队独有规则包 (LSN-001~012 生产事故防线 + 阿里云 RocketMQ ONS 选型 + 分支规范)",
    "ui.pack_desc.local": "仓库私有声明式规则包 (.ai-guard/packs/*.json)",
    "ui.category.core_hygiene": "AI 代码质量",
    "ui.category.core_security": "通用静态安全",
    "ui.category.java_legacy": "Java 8 遗留栈",
    "ui.category.java_security": "Java 静态安全",
    "ui.category.local": "仓库私有规则",
    "ui.category.team_lesson": "团队生产事故防线",
    "ui.category.team_middleware": "团队中间件",
    "ui.rule_status.idle": "窗口内未触发",
    "ui.rule_status.healthy": "正常",
    "ui.rule_status.frozen_bypass": "⚠️ 关键红线被绕过",
    "ui.rule_status.overly_strict": "🚨 疑似过严 / 误报率偏高",
    "ui.rule_status.occasional_bypass": "⚡ 存在偶尔豁免",
    "ui.rule_status.release_only": "ℹ️ 仅 release 合并带入",
    # --- guard_lib/core/models.py ---
    "violation.code_label": "代码",
    "violation.fix_label": "修复建议",
    "violation.reason_error": "拦截原因",
    "violation.reason_warn": "告警原因",
}

# Per-rule localized catalog metadata & static pattern message maps
RULE_TEXTS: Dict[str, Dict[str, Any]] = {
    "AI-HYGIENE-001-TRIVIAL-TEST": {
        "name": "低价值/POJO/Mock自证/爆量单测检测 (测试瘦身)",
        "summary": "无断言、恒等断言、POJO Getter/Setter/DTO、纯 Mock 自证、单类超量薄弱单测",
        "doc_fix": "仅覆盖核心业务逻辑方法，清理机械铺量与无意义单测（核心算法高断言密度测试类免误报）",
        "fix": "仅对含真实业务逻辑的核心方法编写精简单测；清理无断言、恒等断言、Getter/Setter/DTO、纯 Mock 自证及机械铺量用例。",
        "messages": {
            "[Test Slimming] Pure DTO/VO/Entity/constant/enum test class invokes no real business logic; remove boilerplate tests": "[测试瘦身] 纯 DTO/VO/Entity/常量/枚举测试类未调用真实业务逻辑，请清理机械样板单测",
            "[Test Slimming] @Test method has no assertions (assert*/verify/fail); remove assertion-free boilerplate test": "[测试瘦身] @Test 方法无任何断言 (assert*/verify/fail)，请清理无意义样板单测",
            "[Test Slimming] Tautological assertion detected (e.g. assertTrue(true) / assertEquals(1, 1)); does not verify real business logic": "[测试瘦身] 检测到恒等/自证断言 (如 assertTrue(true) / assertEquals(1, 1))，未验证真实业务逻辑",
            "[Test Slimming] Trivial test only exercising POJO getters/setters/builders/toString; cover core business logic instead": "[测试瘦身] 低价值单测仅覆盖 POJO Getter/Setter/Builder/toString，请聚焦核心业务逻辑",
            "[Test Slimming] Mock self-verification test stubs and asserts only its own mock without calling the real SUT; remove or test core business logic": "[测试瘦身] 纯 Mock 自证单测仅桩模拟并校验自身 Mock 而未调用真实被测对象，请清理或改为测试核心业务逻辑",
        },
    },
    "AI-HYGIENE-002-REDUNDANT-FALLBACK": {
        "name": "空 catch 吞异常与冗余 fallback 堆积检测",
        "summary": "空 `catch` 块及单文件 `>= 3` 处 `fallback` 堆积",
        "doc_fix": "清理废弃旧分支，禁止空 `catch`",
        "fix": "移除不再使用的旧版 fallback 兜底逻辑，禁止空 catch 块静默吞异常。",
        "messages": {
            "[Redundant Fallback] Empty catch block silently swallows exceptions; log, rethrow, or document explicit compensation": "[冗余兜底] 检测到空 catch 块静默吞异常；请记录日志、重新抛出或补充显式补偿逻辑",
        },
    },
    "AI-HYGIENE-003-HARDCODE-ENV": {
        "name": "业务代码硬编码内网 IP 或环境 URL",
        "summary": "Java/TS/JS 业务代码中硬编码内网 IP 或环境域名 URL",
        "doc_fix": "收口至 Apollo 或环境配置",
        "fix": "将环境相关 URL/IP 收口至 Apollo 配置、环境变量或统一常量配置中心，避免多环境硬编码。",
        "messages": {
            "[Hardcoded Env] Private IP address hardcoded in business code; breaks across environments and containerized deployments": "[硬编码环境] 业务代码中硬编码内网 IP 地址，将破坏跨环境与容器化部署",
            "[Hardcoded Env] Environment HTTP/HTTPS URL hardcoded in business code; move to Apollo or environment configuration": "[硬编码环境] 业务代码中硬编码环境 HTTP/HTTPS URL，请收口至 Apollo 或环境配置",
        },
    },
    "AI-HYGIENE-004-NEW-DEPENDENCY": {
        "name": "新增第三方依赖复用与协议核查提醒",
        "summary": "`pom.xml` / `package.json` 新增依赖（不随 `--strict` 阻断）",
        "doc_fix": "核查是否可复用既有基建与开源协议",
        "fix": "优先复用现有成熟依赖与工具类；确认新增依赖 License 允许商用且与 Java 8 / Spring Boot 2.1.x 兼容。",
        "messages": {
            "[Dependency Governance] Maven dependency added/modified; verify existing internal libraries cannot be reused and check OSS license compatibility (MIT/Apache vs GPL/AGPL)": "[依赖治理] 检测到 Maven 依赖新增/变更，请核查是否可复用既有内部库并检查开源协议兼容性 (MIT/Apache vs GPL/AGPL)",
            "[Dependency Governance] Frontend dependency manifest modified; verify reuse of existing packages and check OSS license compliance": "[依赖治理] 检测到前端依赖清单变更，请核查是否可复用既有依赖并检查开源协议合规性",
        },
    },
    "AI-HYGIENE-004-COPYLEFT-LICENSE": {
        "name": "传染性开源协议 (GPL/AGPL/LGPL) 告警",
        "summary": "显式 `GPL`/`AGPL`/`LGPL` 协议标识",
        "doc_fix": "优先选用 MIT / Apache-2.0 替代库",
        "fix": "优先选择 MIT / Apache-2.0 / BSD 协议的成熟替代方案。",
        "messages": {
            "[OSS License Compliance] Copyleft license marker (GPL/AGPL/LGPL) detected; requires architecture/legal approval for closed-source commercial projects": "[开源协议合规] 检测到传染性开源协议标识 (GPL/AGPL/LGPL)，闭源商业项目需经架构/法务审批",
        },
    },
    "AI-HYGIENE-005-PROTECT-TESTS": {
        "name": "测试完整性保护 (禁止无故禁用/跳过/注释 @Test)",
        "summary": "裸 `@Ignore`/`@Disabled`、`Assume.assumeTrue(false)`、`return;`、注释 `// @Test`",
        "doc_fix": "修复测试本体，严禁制造“假绿”",
        "fix": "修复失败用例本身或移除已废弃逻辑的测试，禁止通过 @Ignore / return / 注释 @Test 制造构建假绿。",
        "messages": {
            "[Anti-Fake-Green] Do not disable unit tests without a reason (@Ignore/@Disabled must include an issue ID or justification)": "[反假绿保护] 禁止无故禁用单元测试（@Ignore/@Disabled 必须附带单号或明确原因）",
            "[Anti-Fake-Green] Always-false Assume condition skips test execution; fix the test or remove dead cases": "[反假绿保护] 检测到恒假 Assume 条件跳过测试执行，请修复测试本体或删除废弃用例",
            "[Anti-Fake-Green] @Test method starts with an immediate return; skipping test execution": "[反假绿保护] 检测到 @Test 方法开头直接 return 跳过测试执行",
            "[Anti-Fake-Green] Commented-out @Test detected; restore verification or cleanly delete obsolete tests": "[反假绿保护] 检测到被注释掉的 @Test，请恢复验证或干净删除已废弃测试",
        },
    },
    "AI-HYGIENE-006-COMMENTED-CODE": {
        "name": "注释掉的代码块堆积检测 (>=3 行连续代码注释)",
        "summary": "连续 ≥3 行疑似被注释掉的代码块（含分号/花括号/控制流语句）",
        "doc_fix": "删除废弃注释代码块（依赖 Git 历史回溯而非保留大段注释代码）",
        "fix": "直接删除废弃代码块并依赖 Git 历史回溯，避免注释代码污染阅读与 AI 上下文。",
    },
    "AI-HYGIENE-007-DUPLICATE-VARIANT": {
        "name": "平行副本类/方法命名检测 (*V2/*New/*Copy/*Old/*Bak)",
        "summary": "新增 `*V2`/`*New`/`*Copy`/`*Old`/`*Bak` 副本类或方法且原版仍存在",
        "doc_fix": "直接在原类/原方法演进或重构替换，禁止平行保留多套副本实现",
        "fix": "直接在原类/原方法演进或完成替换后删除旧版，禁止平行保留多套副本实现。",
    },
    "AI-HYGIENE-008-STUB-PLACEHOLDER": {
        "name": "空壳占位实现检测 (not implemented 异常 / TODO implement 占位)",
        "summary": "非测试代码中的 `not implemented` 异常空壳或 `TODO implement` / `placeholder` 占位注释",
        "doc_fix": "补齐真实实现，分期交付范围在方案中显式列出并移除占位代码",
        "fix": "补齐真实实现；确需分期交付的范围请在方案中显式列出并移除占位代码，禁止带着空壳宣称完成。",
    },
    "SECURITY-001-HARDCODED-SECRET": {
        "name": "硬编码云凭据/API密钥/私钥检测",
        "summary": "业务代码/配置中硬编码云 AK/SK、API Token、私钥内容或明文密钥字面量",
        "doc_fix": "移除明文凭据并轮换，统一通过 Apollo 加密配置 / KMS / 环境变量注入",
        "fix": "移除明文密钥并立即轮换泄露凭据；统一通过加密配置中心、KMS 或运行时环境变量注入。",
        "messages": {
            "[Security Redline] Detected hardcoded secret literal in code/config; inject via config center, KMS, or environment variables": "[安全红线] 检测到代码/配置中存在硬编码明文密钥字面量，请改由配置中心、KMS 或环境变量注入",
        },
    },
    "LEGACY-001-SYNTAX": {
        "name": "Java 高版本语法与 API 越界泄漏",
        "summary": "`var`, `List/Set/Map.of`, `.toList()`, `.isBlank()`, `record`, `\"\"\"`, Java 9+ API",
        "doc_fix": "降级为 Java 8 兼容语法与 `StringUtils.isBlank`",
        "fix": "请改用与当前项目目标 JDK 版本兼容的语法和 API（如需调整目标版本，可在 .ai-guard/config.json 配置 toolchain.java.version）。",
        "messages": {
            "Java 10+ local variable type inference 'var' is forbidden": "禁止使用 Java 10+ 局部变量类型推断 'var'",
            "Java 10+ 'var' in enhanced for-loop is forbidden": "禁止在增强 for 循环中使用 Java 10+ 'var'",
            "Java 11+ 'var' lambda parameters are forbidden": "禁止使用 Java 11+ Lambda 'var' 参数",
            "Java 9+ immutable collection factories List.of / Set.of / Map.of are forbidden": "禁止使用 Java 9+ 不可变集合工厂方法 List.of / Set.of / Map.of",
            "Java 10+ List.copyOf / Set.copyOf / Map.copyOf are forbidden": "禁止使用 Java 10+ List.copyOf / Set.copyOf / Map.copyOf",
            "Java 16+ Stream.toList() is forbidden; use .collect(Collectors.toList())": "禁止使用 Java 16+ Stream.toList()，请改用 .collect(Collectors.toList())",
            "Java 11+ String.isBlank() is forbidden; use StringUtils.isBlank()": "禁止使用 Java 11+ String.isBlank()，请改用 StringUtils.isBlank()",
            "Java 14+ record syntax is forbidden; use a standard POJO with Lombok or getters/setters": "禁止使用 Java 14+ record 语法，请改用标准 POJO（Lombok 或 Getter/Setter）",
            'Java 15+ text blocks (""") are forbidden': '禁止使用 Java 15+ 文本块语法 (""")',
            "Java 11+ Files.readString / Files.writeString are forbidden; use IOUtils or Files.readAllBytes": "禁止使用 Java 11+ Files.readString / Files.writeString，请改用 IOUtils 或 Files.readAllBytes",
            "Java 9+ Map.entry() factory method is forbidden": "禁止使用 Java 9+ Map.entry() 工厂方法",
            "Java 11+ String methods repeat/strip are forbidden; use trim() or StringUtils": "禁止使用 Java 11+ String.repeat/strip 方法，请改用 trim() 或 StringUtils",
            "Java 11+ Optional.isEmpty() is forbidden; use !opt.isPresent()": "禁止使用 Java 11+ Optional.isEmpty()，请改用 !opt.isPresent()",
        },
    },
    "LEGACY-002-JAKARTA": {
        "name": "现代 jakarta.* 包名泄漏",
        "summary": "`import jakarta.*`, `<groupId>jakarta.*`",
        "doc_fix": "替换为 `javax.*`",
        "fix": "将所有 jakarta.* 替换为对应的 javax.* 包名及依赖版本。",
        "messages": {
            "jakarta.* namespace is forbidden; Spring Boot 2.x requires javax.*": "禁止使用 jakarta.* 命名空间，Spring Boot 2.x 必须使用 javax.*",
            "Do not add jakarta.* dependencies in pom.xml; use the corresponding javax.* artifacts": "禁止在 pom.xml 中新增 jakarta.* 依赖，请使用对应的 javax.* 构件",
        },
    },
    "LEGACY-003-JUNIT5": {
        "name": "JUnit 5 / PowerMock 混入",
        "summary": "`org.junit.jupiter.*`, `org.powermock.*`, `junit-jupiter`",
        "doc_fix": "纯 JUnit 4 + Mockito 2",
        "fix": "统一使用 org.junit.Test (JUnit 4) + SpringRunner + Mockito 2.x；难测静态方法改用适配器注入。",
        "messages": {
            "JUnit 5 (org.junit.jupiter.*) is forbidden; this project uses JUnit 4": "禁止使用 JUnit 5 (org.junit.jupiter.*)，本项目使用 JUnit 4",
            "PowerMock is forbidden (breaks JaCoCo coverage and pollutes classloaders)": "禁止使用 PowerMock（会破坏 JaCoCo 覆盖率并污染类加载器）",
            "Do not add junit-jupiter dependencies in pom.xml": "禁止在 pom.xml 中新增 junit-jupiter 依赖",
        },
    },
    "LEGACY-004-DUBBO": {
        "name": "Dubbo 2.7.3 注解与配置偏差",
        "summary": "`@DubboReference`, `@DubboService`",
        "doc_fix": "Dubbo 2.7.3 原生 `@Reference` / `@Service`",
        "fix": "使用 Dubbo 2.7.3 原生 @Reference 与 @Service，并在 @Reference 显式声明 timeout 和 retries 参数。",
        "messages": {
            "Dubbo 2.7.3 does not support @DubboReference (added in 2.7.7+); use org.apache.dubbo.config.annotation.Reference": "Dubbo 2.7.3 不支持 @DubboReference（2.7.7+ 引入），请使用 org.apache.dubbo.config.annotation.Reference",
            "Dubbo 2.7.3 does not support @DubboService (added in 2.7.7+); use org.apache.dubbo.config.annotation.Service": "Dubbo 2.7.3 不支持 @DubboService（2.7.7+ 引入），请使用 org.apache.dubbo.config.annotation.Service",
        },
    },
    "LEGACY-005-SQL-INJECTION": {
        "name": "MyBatis ${} 动态 SQL 拼接",
        "summary": "MyBatis XML statement `${var}`（放行 `${ew.*}` 与 `<sql>`）",
        "doc_fix": "使用 `#{var}`",
        "fix": "必须使用 #{} 占位符传参；若是排序字段或表名，必须走严格的白名单校验枚举。MyBatis-Plus 自带的 ${ew.customSqlSegment} 等安全封装已默认放行。",
    },
    "LEGACY-006-MP-SAFETY": {
        "name": "MyBatis-Plus 安全拼接红线",
        "summary": "MyBatis-Plus `apply()` / `last()` 字符串 `+` 拼接",
        "doc_fix": "占位符传参或标准 QueryWrapper",
        "fix": '使用占位符传参：apply("date_format(date,\'%Y-%m-%d\') = {0}", dateVal) 或改用标准 QueryWrapper 条件构造器。',
    },
    "LEGACY-007-REDIS": {
        "name": "Redis 高危命令",
        "summary": "Redis `keys(\"*\")` 模糊匹配",
        "doc_fix": "精确 Key 或 `SCAN`",
        "fix": "改用 SCAN 迭代或通过业务逻辑设计直接定位具体的精确 Key；Key 必须经由 RedisKeys 工具类生成。",
        "messages": {
            "Never call wildcard Redis keys() in business code; it blocks the single-threaded Redis server": "严禁在业务代码中调用模糊匹配 Redis keys()，会阻塞单线程 Redis 服务",
        },
    },
    "LEGACY-008-DATEFORMAT": {
        "name": "SimpleDateFormat 静态多线程安全事故隐患",
        "summary": "`static SimpleDateFormat`",
        "doc_fix": "`DateTimeFormatter` 或 `ThreadLocal`",
        "fix": "Java 8 环境请统一使用不可变、线程安全的 java.time.format.DateTimeFormatter，或使用 ThreadLocal<SimpleDateFormat> 包装。",
        "messages": {
            "[P0 Concurrency Hazard] SimpleDateFormat shares a mutable Calendar; never declare it static (causes corrupted dates or 100% CPU)": "[P0 并发事故隐患] SimpleDateFormat 共享可变 Calendar，严禁声明为 static（会导致日期错乱或 CPU 100%）",
        },
    },
    "LEGACY-009-TEST-RUNNER": {
        "name": "JUnit 5 运行器与注解误用",
        "summary": "`@ExtendWith(SpringExtension.class)`",
        "doc_fix": "`@RunWith(SpringRunner.class)`",
        "fix": "单元测试类必须使用 @RunWith(SpringRunner.class) 与 org.junit.Test；若漏写 @RunWith 会导致 @SpringBootTest 无法启动上下文。",
        "messages": {
            "JUnit 5 @ExtendWith(SpringExtension.class) is forbidden; Spring Boot 2.1.7 uses JUnit 4": "禁止使用 JUnit 5 @ExtendWith(SpringExtension.class)，Spring Boot 2.1.7 必须使用 JUnit 4",
        },
    },
    "LEGACY-010-DYNAMIC-PROPERTY": {
        "name": "Spring 5.2+ 动态属性注入泄漏",
        "summary": "`@DynamicPropertySource`",
        "doc_fix": "`ApplicationContextInitializer` + `TestPropertyValues`",
        "fix": "在集成测试中使用 ApplicationContextInitializer 配合 TestPropertyValues.of(...).applyTo(context) 注入容器动态端口。",
        "messages": {
            "Spring 5.1.9 (Boot 2.1.7) does not include @DynamicPropertySource (added in 5.2.5+); fails to compile": "Spring 5.1.9 (Boot 2.1.7) 不包含 @DynamicPropertySource（5.2.5+ 引入），会导致编译失败",
            "DynamicPropertySource does not exist in Spring 5.1.9": "Spring 5.1.9 中不存在 DynamicPropertySource",
        },
    },
    "LEGACY-011-MP-INTERCEPTOR": {
        "name": "MyBatis-Plus 3.4+ 高版本类与主键枚举泄漏",
        "summary": "`MybatisPlusInterceptor`, `PaginationInnerInterceptor`",
        "doc_fix": "`PaginationInterceptor`",
        "fix": "请配置原生的 PaginationInterceptor (com.baomidou.mybatisplus.extension.plugins.PaginationInterceptor)；主键策略在 3.3 以下使用 IdType.ID_WORKER，3.3.0+ 可按文档使用 IdType.ASSIGN_ID。",
        "messages": {
            "MyBatis-Plus 3.1~3.3 does not include MybatisPlusInterceptor (added in 3.4.0+); throws ClassNotFoundException": "MyBatis-Plus 3.1~3.3 不包含 MybatisPlusInterceptor（3.4.0+ 引入），会抛出 ClassNotFoundException",
        },
    },
    "LEGACY-012-DUBBO-ALIBABA-MIX": {
        "name": "Dubbo 2.6 旧版包名混用",
        "summary": "`import com.alibaba.dubbo.*`",
        "doc_fix": "`org.apache.dubbo.*`",
        "fix": "统一替换为 org.apache.dubbo.* 包名及其注解/接口。",
        "messages": {
            "Do not mix legacy com.alibaba.dubbo.* packages with Dubbo 2.7.3; causes Spring scanning misses and class conflicts": "禁止在 Dubbo 2.7.3 中混用旧版 com.alibaba.dubbo.* 包名，会导致 Spring 扫描漏注与类冲突",
        },
    },
    "LEGACY-014-SELECT-STAR": {
        "name": "MyBatis / SQL 手写 SELECT * 检测",
        "summary": "`SELECT * FROM`",
        "doc_fix": "显式指定查询列名",
        "fix": "明确指定需要查询的列名，避免使用 SELECT *。若为日志/异常提示中引用的文字说明，可使用单行抑制 // guard:ignore LEGACY-014-SELECT-STAR 放行。",
        "messages": {
            "Avoid SELECT *; it defeats covering indexes and wastes bandwidth—specify columns explicitly": "禁止使用 SELECT *，会破坏覆盖索引并浪费网络带宽，请显式指定查询列名",
        },
    },
    "LEGACY-015-TX-ISOLATION": {
        "name": "@Transactional 严禁设置 isolation 隔离级别",
        "summary": "`@Transactional(isolation = ...)`",
        "doc_fix": "全场景严禁设置隔离级别（不可抑制）",
        "fix": "严禁设置 isolation 参数，直接移除 isolation 配置，统一遵循底层数据库/数据源全局默认隔离级别。",
        "messages": {
            "[Transaction Redline] Never set the isolation level on @Transactional": "[事务红线] 全场景严禁在 @Transactional 上指定 isolation 隔离级别",
        },
    },
    "LEGACY-015-TX-ROLLBACK": {
        "name": "@Transactional 事务规范综合校验 (防滥用/propagation/rollbackFor)",
        "summary": "滥用 `readOnly=true`、`propagation=`、缺 `rollbackFor`",
        "doc_fix": "精简事务，必须加写事务时显式 `rollbackFor = Exception.class`",
        "fix": "代码中尽可能不添加 @Transactional 注解：1. 方法内全是查询的直接依靠底层 autocommit，严禁加事务；2. 涉及不同数据库的操作当前默认不保护分布式事务，严禁加本地事务；3. 单库多个增删改在不影响主链路时也尽量不加事务；4. 若核心写链路必须加事务，全场景禁止设置 isolation，尽可能不配置 propagation，且显式声明 rollbackFor = Exception.class。",
        "messages": {
            "[Transaction Policy] Avoid @Transactional on read-only queries; @Transactional(readOnly = true) unnecessarily holds DB connections": "[事务规范] 纯查询严禁添加 @Transactional，@Transactional(readOnly = true) 会不必要地占用数据库连接",
            "[Transaction Policy] Avoid overriding propagation (Propagation.REQUIRES_NEW suspends the outer transaction and acquires a second connection, risking pool deadlock)": "[事务规范] 避免覆写 propagation（Propagation.REQUIRES_NEW 会挂起外层事务并申请新连接，易引发连接池死锁）",
            "[Transaction Policy] Declare rollbackFor = Exception.class explicitly on required write transactions so checked exceptions roll back": "[事务规范] 必须加写事务时请显式声明 rollbackFor = Exception.class，确保受检异常也能回滚",
        },
    },
    "LEGACY-016-REDIS-TTL": {
        "name": "Redis 写操作未设置过期时间 TTL",
        "summary": "`opsForValue().set(k, v)` / `jedis.set(k, v)` 缺 TTL",
        "doc_fix": "显式设置过期时间",
        "fix": "所有 Redis 写操作必须设置过期时间 (TTL)，例如 opsForValue().set(k, v, timeout, TimeUnit.SECONDS) 或使用 setex。",
    },
    "LEGACY-017-DUBBO-TIMEOUT": {
        "name": "Dubbo @Reference 缺少超时或重试配置",
        "summary": "`@Reference` 缺少 `timeout` / `retries`",
        "doc_fix": "显式声明超时与重试次数",
        "fix": "改为 @Reference(timeout = 5000, retries = 0) 并根据业务场景调整超时时间与重试次数。",
        "messages": {
            "Declare explicit timeout on Dubbo @Reference to prevent default timeouts from exhausting thread pools": "请在 Dubbo @Reference 上显式声明 timeout，防止默认超时拖垮线程池",
            'Declare explicit retries on Dubbo @Reference (use retries = 0, cluster = "failfast" for non-idempotent writes)': '请在 Dubbo @Reference 上显式声明 retries（非幂等写接口需配 retries = 0, cluster = "failfast"）',
        },
    },
    "LEGACY-018-APOLLO-CONFIG": {
        "name": "Apollo 配置 @Value 作为方法/构造器参数注入 (无法实时刷新)",
        "summary": "构造器/方法形参 `@Value` 注入（`@Bean` 除外）",
        "doc_fix": "改用成员变量字段 `@Value`",
        "fix": '严禁在构造函数或方法形参中使用 @Value（因 Spring 实例化后无法动态刷新参数）。正确方案：在消费类中使用 @Value 声明成员变量字段（如 @Value("${...}") boolean enabled;），Apollo 会原生提供字段级动态反射热更新；若使用 @ConfigurationProperties，需显式结合 @ApolloConfigChangeListener。',
        "messages": {
            "[Apollo Redline] Do not inject @Value in constructors or regular method parameters; Apollo cannot hot-refresh parameter bindings": "[Apollo 红线] 严禁在构造函数或普通方法形参中注入 @Value，Apollo 无法动态热刷新参数绑定",
        },
    },
    "LEGACY-019-PUBSUB-OVERENGINEER": {
        "name": "低频配置引入 Redis Pub/Sub 缓存清理过度保护告警",
        "summary": "低频配置引入 `RedisMessageListenerContainer` / Redis `MessageListener`",
        "doc_fix": "本地缓存短 TTL (1~5 分钟) 自然失效",
        "fix": "评估业务变更频率：若属于低频变动配置（如企业时区、租户基础信息），建议在调用侧直接使用 LoadingCache 配置 expireAfterWrite(1~5, TimeUnit.MINUTES) 自然失效，彻底移除全套 RedisMessageListenerContainer 与常驻长连接。",
        "messages": {
            "[Over-Engineering] RedisMessageListenerContainer holds dedicated Redis connections for unreliable broadcast invalidation; check whether a short-TTL local cache suffices for low-frequency config": "[过度设计] RedisMessageListenerContainer 占用常驻连接且广播失效不可靠，请评估低频配置是否可用短 TTL 本地缓存替代",
            "[Over-Engineering] Implementing Redis MessageListener for cross-node cache invalidation is unnecessary for low-frequency config; prefer short-TTL (1-5 min) local cache expiration": "[过度设计] 低频配置无需实现 Redis MessageListener 做跨节点失效，优先使用短 TTL (1~5 分钟) 本地缓存自然过期",
        },
    },
    "SECURITY-002-UNSAFE-DESERIALIZATION": {
        "name": "不安全 Java 反序列化 / Fastjson 全局 AutoType 检测",
        "summary": "非测试 Java 代码使用 `ObjectInputStream` / `XMLDecoder` 或开启 Fastjson 全局 `setAutoTypeSupport(true)`",
        "doc_fix": "改用显式类型 JSON 反序列化，禁止开启全局 autoType",
        "fix": "使用 Jackson/Gson 等显式类型 JSON 反序列化替代原生反序列化；严禁开启 Fastjson 全局 autoType，必要时仅使用严格类白名单。",
        "messages": {
            "[Security Review] Native ObjectInputStream deserialization carries critical RCE risk on untrusted input": "[安全审查] 原生 ObjectInputStream 反序列化对不可信输入存在严重 RCE 风险",
            "[Security Review] XMLDecoder deserialization carries arbitrary code execution risk": "[安全审查] XMLDecoder 反序列化存在任意代码执行风险",
            "[Security Review] Fastjson global autoType (setAutoTypeSupport(true)) exposes known deserialization vulnerabilities": "[安全审查] 开启 Fastjson 全局 autoType (setAutoTypeSupport(true)) 存在已知反序列化漏洞风险",
        },
    },
    "SECURITY-003-SPEL-INJECTION": {
        "name": "SpEL 表达式注入风险 (StandardEvaluationContext)",
        "summary": "`SpelExpressionParser` / `parseExpression` 搭配 `StandardEvaluationContext` 存在表达式注入风险",
        "doc_fix": "替换为 `SimpleEvaluationContext.forReadOnlyDataBinding()` 并禁止拼接不可信输入",
        "fix": "将 StandardEvaluationContext 替换为受限的 SimpleEvaluationContext.forReadOnlyDataBinding()，禁止将用户输入直接传入 parseExpression()。",
        "messages": {
            "[Security Review] SpEL parsing with StandardEvaluationContext allows arbitrary method invocation and can lead to RCE on untrusted input": "[安全审查] SpEL 解析配合 StandardEvaluationContext 允许任意方法调用，处理不可信输入时存在 RCE 风险",
        },
    },
    "LEGACY-013-ROCKETMQ-CLIENT-MIX": {
        "name": "阿里云 ONS 与开源版 RocketMQ 客户端混用",
        "summary": "误引入开源版 `org.apache.rocketmq.client.*`",
        "doc_fix": "统一接入阿里云商业版 `ons-client` 或 `MessageProducer`",
        "fix": "业务代码统一调用项目封装的 MessageProducer/MessageConsumer 端口接口，或使用 com.aliyun.openservices.ons.api.*。",
        "messages": {
            "Do not import the open-source RocketMQ client in business code; this stack uses Aliyun commercial ons-client with incompatible protocol and endpoints": "禁止在业务代码中引入开源版 RocketMQ 客户端；当前技术栈使用阿里云商业版 ons-client，协议与接入点不兼容",
        },
    },
    "LESSON-003-009-LOCK-BAN": {
        "name": "全局无例外禁止显式数据库锁 (FOR UPDATE / FOR SHARE / 显式行锁)",
        "summary": "开户事务锁 company 行后同步调 Dubbo 超时雪崩；高频归账争抢数据库锁",
        "doc_fix": "全场景禁用显式锁；读路径建有界本地缓存，写路径用版本 CAS / 唯一约束 / 异步消息",
        "fix": "执行全场景禁用显式数据库锁约束：改为 CAS 条件版本更新 (UPDATE ... SET ver=ver+1 WHERE ver=#{ver})、唯一约束幂等、或同键在途请求合并。高频配置回源必须建立本地有界缓存！",
        "messages": {
            "[LSN-003/LSN-009 redline] Explicit database lock FOR UPDATE is strictly forbidden in all scenarios.": "[LSN-003/LSN-009 红线] 全场景严禁使用显式数据库锁 FOR UPDATE！",
            "[LSN-003/LSN-009 redline] Explicit database lock FOR SHARE is strictly forbidden.": "[LSN-003/LSN-009 红线] 全场景严禁使用显式数据库锁 FOR SHARE！",
            "[LSN-003/LSN-009 redline] Explicit shared lock LOCK IN SHARE MODE is strictly forbidden.": "[LSN-003/LSN-009 红线] 全场景严禁使用显式共享锁 LOCK IN SHARE MODE！",
            "[LSN-003/LSN-009 redline] Locking database tables from application code is strictly forbidden.": "[LSN-003/LSN-009 红线] 严禁在应用代码中显式锁表 (LOCK TABLES)！",
            "[LSN-003/LSN-009 redline] MySQL named lock GET_LOCK() is strictly forbidden.": "[LSN-003/LSN-009 红线] 严禁使用 MySQL 命名锁 GET_LOCK()！",
            "[LSN-003 redline] Calling lockCompany() is forbidden (causes circular waits and onboarding timeouts).": "[LSN-003 红线] 禁止调用 lockCompany()（会引发循环等待与开户超时雪崩）！",
            "[LSN-009 redline] Calling lockPeriod() is forbidden (causes hot-row lock contention and pool exhaustion).": "[LSN-009 红线] 禁止调用 lockPeriod()（会引发热点行锁争抢与连接池耗尽）！",
            "[LSN-003/LSN-009 redline] Calling ORM pessimistic lock method selectForUpdate() is forbidden.": "[LSN-003/LSN-009 红线] 禁止调用 ORM 悲观锁方法 selectForUpdate()！",
        },
    },
    "LESSON-003-TX-RPC": {
        "name": "事务内嵌套 Dubbo RPC 调用",
        "summary": "事务内同步调用 Dubbo/HTTP 远程服务导致连接池耗尽与超时雪崩",
        "doc_fix": "将跨服务 RPC 移出本地事务，事务提交后再异步通知下游",
        "fix": "将 RPC 调用移到事务外部。先提交本地事务，再通过 Transactional Outbox 或异步消息通知下游。",
        "messages": {
            "[LSN-003 incident] @Reference remote RPC found near @Transactional; risks connection-pool exhaustion and timeout cascades.": "[LSN-003 事故防线] @Transactional 附近存在 @Reference 远程 RPC，易导致连接池耗尽与超时雪崩。",
            "[LSN-003 incident] Class combines @Reference and @Transactional; ensure remote RPC is never invoked inside a DB transaction.": "[LSN-003 事故防线] 类中同时存在 @Reference 与 @Transactional，请确保绝不在数据库事务内发起远程 RPC。",
        },
    },
    "LESSON-001-DRAFT-PUBLISH": {
        "name": "发布链路逆向调用草稿接口",
        "summary": "已发布 SOP 修改时间后，新增的 `updateDraft` 触发状态校验拒绝发布",
        "doc_fix": "显式时间修改随原 publish 请求传入 `scheduleInput` 一次处理，禁止函数体内逆向调草稿",
        "fix": "发布入参有显式时间修改时，直接随原 publish 请求传入 scheduleInput 并在原入口处理；严禁为了统一字段处理前置触发草稿保存！",
    },
    "LESSON-002-NETTY-BLOCKING": {
        "name": "Netty/网络 I/O 线程同步执行阻塞写事务",
        "summary": "SMPP 回执在 Netty I/O 线程同步执行事务导致阻塞死锁",
        "doc_fix": "交给共享有界业务执行器；处理成功或可靠持久化交接后再回成功 ACK",
        "fix": "将状态回执交给共享的有界业务执行器，保留同连接顺序。业务处理成功或完成可靠持久化交接后才返回成功 ACK，严禁内存入队即盲目发 ACK！",
        "messages": {
            "[LSN-002 incident] Never annotate Netty I/O handlers with @Transactional; blocking I/O threads causes deadlocks and write amplification.": "[LSN-002 事故防线] 严禁在 Netty I/O 线程回调方法上使用 @Transactional，阻塞 I/O 线程会导致死锁与写放大。",
            "[LSN-002 incident] Never annotate Netty I/O handlers with @Transactional.": "[LSN-002 事故防线] 严禁在 Netty I/O 线程回调方法上使用 @Transactional。",
        },
    },
    "LESSON-004-BUILD-UPLOAD": {
        "name": "构建/测试脚本附带未授权远程上传",
        "summary": "本地自测误带 `-u`/`--upload` 触发远端静态资源上传",
        "doc_fix": "本地自测仅用纯本地入口，上传隔离到授权流水线",
        "fix": "本地自测使用实际核实过的纯本地入口；上传动作必须隔离在独立且明确授权的发布流水线步骤中。",
        "messages": {
            "[LSN-004 incident] `nano build -u/--upload` uploads to remote CDN/OSS during build; forbidden in local dev/test.": "[LSN-004 事故防线] `nano build -u/--upload` 会在构建时上传远端 CDN/OSS，本地开发/自测严禁使用。",
            "[LSN-004 incident] Build/test command carries --upload flag; remote upload is forbidden in local dev/test.": "[LSN-004 事故防线] 构建/测试命令携带 --upload 参数，本地开发/自测严禁触发远端上传。",
            "[LSN-004 incident] Remote OSS upload command detected; forbidden in local dev/test tasks.": "[LSN-004 事故防线] 检测到远端 OSS 上传命令，本地开发/自测任务严禁执行。",
        },
    },
    "LESSON-005-TIMEZONE-OVERWRITE": {
        "name": "毫秒时间戳契约被时区偏移覆盖",
        "summary": "回调将日期字符串写回或加减 8 小时破坏 epoch 毫秒契约",
        "doc_fix": "保持 `callRepeat.startTime/endTime` 毫秒数字契约，文本按 `timeMeta.zoneId` 解析一次",
        "fix": "callRepeat.startTime/endTime 必须继续保持 JSON epoch 毫秒数值契约；本地文本仅在展示或按 timeMeta.zoneId 解析一次，不得覆盖原有时间戳字段类型。",
        "messages": {
            "[LSN-005 incident] Never add timezone hour offsets to epoch millisecond timestamps; breaks epoch contract and double-shifts time.": "[LSN-005 事故防线] 严禁直接对 epoch 毫秒时间戳加减时区小时偏移，会破坏时间戳契约并导致二次偏移。",
            "[LSN-005 incident] Never add timezone hour offsets directly to epoch millisecond timestamps.": "[LSN-005 事故防线] 严禁直接对 epoch 毫秒时间戳加减时区小时偏移。",
            "[LSN-005 incident] Never add TimeUnit.HOURS offsets directly to epoch millisecond timestamps.": "[LSN-005 事故防线] 严禁直接用 TimeUnit.HOURS 对 epoch 毫秒时间戳做时区偏移加减。",
            "[LSN-005 incident] Never assign formatted date text to callRepeat epoch millisecond timestamp fields.": "[LSN-005 事故防线] 严禁将格式化日期文本赋值给 callRepeat 毫秒时间戳字段。",
            "[LSN-005 incident] Never pass formatted date text into callRepeat epoch millisecond setters.": "[LSN-005 事故防线] 严禁向 callRepeat 毫秒时间戳 setter 传入格式化日期文本。",
        },
    },
    "LESSON-006-STATE-GUARD": {
        "name": "已拨实例豁免有效期导致过期重拨",
        "summary": "以 `hasDialed` 豁免有效期校验导致过期实例被重拨",
        "doc_fix": "首拨和重拨统一走严格 `isAfter` 边界校验",
        "fix": "首拨和重拨必须统一走严格的有效期判断 (isAfter 边界)，移除“曾拨打即豁免”的错误短路逻辑。",
        "messages": {
            "[LSN-006 incident] Never let hasDialed/isDialed bypass validity-window checks; expired instances must not be redialed.": "[LSN-006 事故防线] 严禁以 hasDialed/isDialed 绕过有效期边界校验，避免过期实例被重拨。",
        },
    },
    "LESSON-007-LOCALE-GUARD": {
        "name": "多语言别名冲突与逻辑层硬编码语种/词表防范",
        "summary": "全局意图复用地区多语合同且 `fil-PH`/`tl-PH` 异构冲突、逻辑层硬编码语种分支与词表",
        "doc_fix": "复用当前环境已启用 ASR/配置语种枚举，走 `LocaleHelper` 别名映射；语种特化词表与阈值归拢到 `*Registry`/`*Config`/`*Spec` 并接入热更新",
        "fix": "多语别名走 LocaleHelper/LanguageCodeMapping；语种特化词表与规则阈值应归拢到 *Registry / *Config / *Spec 数据模型并接入热更新，严禁在逻辑编排或文本处理类中硬编码语种分支与词表。",
        "messages": {
            "[LSN-007 advisory] Hardcoded Filipino locale (fil-PH / tl-PH) detected; normalize via LocaleHelper alias mapping.": "[LSN-007 提醒] 检测到硬编码菲律宾语种 (fil-PH / tl-PH)，请统一通过 LocaleHelper 别名映射归一化。",
        },
    },
    "LESSON-008-BRANCH-GUARD": {
        "name": "临时旁路分支提交防漏发检查 (LSN-008)",
        "summary": "旁路分支或错将 `release/*` 冲突反向合入/推送到功能分支导致漏发或污染",
        "doc_fix": "核对 `tcsprod`/`sigprod` 基线并收敛回原需求分支；解发布冲突仅在 `release/*` 部署分支进行",
        "fix": "核对“修复 → 原需求分支 → 最终 release SHA → 制品 digest”，确保改动收敛到正确的业务需求分支。",
    },
    "LESSON-010-DS-TX-POLLUTION": {
        "name": "动态数据源与 Spring 事务连接污染",
        "summary": "事务内串行跨库调用 `@DS` Mapper 导致连接污染报表不存在",
        "doc_fix": "采样前校验 `!TransactionSynchronizationManager.isActualTransactionActive()`，活跃事务内跳过",
        "fix": "非核心监控/采样等跨库查询在执行前必须检查 !TransactionSynchronizationManager.isActualTransactionActive()，在活跃事务内直接跳过或异步执行。",
        "messages": {
            "[LSN-010 incident] Combining @DS and @Transactional pins the physical connection to the initial datasource, routing cross-DB queries to the wrong DB.": "[LSN-010 事故防线] @DS 与 @Transactional 混用会将物理连接锁定在初始数据源，导致跨库查询路由错库。",
            "[LSN-010 incident] Combining @DS and @Transactional pins the physical connection to the initial datasource.": "[LSN-010 事故防线] @DS 与 @Transactional 混用会将物理连接锁定在初始数据源。",
        },
    },
    "LESSON-011-HOTPATH-GATE": {
        "name": "核心主链路高频校验缺乏灰度与环境门禁",
        "summary": "核心调度热路径无条件穿透执行多时区排程查询",
        "doc_fix": "入口前置环境判定 (`sigprod` vs `tcsprod`) 与 Apollo 灰度开关",
        "fix": "在 checkCurrentSchedule 等核心主链路调度入口，前置校验当前部署环境 (如仅新加坡海外环境生效) 或 Apollo 灰度开关；未命中时直接短路返回成功/沿用上海本地规则，杜绝未经灰度的穿透查询拖垮主站。",
        "messages": {
            "[LSN-011 redline] Hot-path call scheduling must not unconditionally invoke schedule/timezone guards without an environment check (e.g. sigprod vs tcsprod) or Apollo grayscale switch.": "[LSN-011 红线] 核心外呼调度热路径严禁未经环境判定 (sigprod vs tcsprod) 或 Apollo 灰度开关直接无条件执行多时区排程校验。",
        },
    },
    "LESSON-012-ENV-UTIL-REUSE": {
        "name": "业务代码重复实现环境判断或原生 Apollo 读取（未复用公共 Util）",
        "summary": "业务类重复注入 `spring.profiles.active` 硬编码环境常量或直接调用原生 Apollo `ConfigService` 而不复用公共工具类",
        "doc_fix": "统一复用项目公共 `EnvUtil` / Apollo 配置工具类，严禁在业务类中多处复制环境判断或原生配置读取代码",
        "fix": "优先复用项目公共 EnvUtil / Apollo 配置工具类统一判定环境与读取开关，严禁在业务类中重复声明 profile 常量、@Value 注入或直接调原生 ConfigService。",
        "messages": {
            "[LSN-012 advisory] Business code duplicates spring.profiles.active injection or hardcodes tcsprod/sigprod checks; reuse shared EnvUtil.": "[LSN-012 提醒] 业务代码重复注入 spring.profiles.active 或硬编码 tcsprod/sigprod 判断，请复用公共 EnvUtil。",
            "[LSN-012 advisory] Business class calls raw Apollo `ConfigService.getAppConfig/getConfig`; reuse existing shared Apollo/config utility instead.": "[LSN-012 提醒] 业务类直接调用原生 Apollo `ConfigService.getAppConfig/getConfig`，请复用项目公共配置工具类。",
        },
    },
    "DESIGN-001-LAYER-LEAK": {
        "name": "逻辑层语种/词表分层泄漏信号",
        "summary": "逻辑类（非 `*Registry`/`*Config`/`*Spec`/`*Helper`/`*Test`）新增 BCP-47 语种分支或硬编码多语词表/阈值常量",
        "doc_fix": "数据下沉至同包 `*Registry`/`*Config`/`*Spec` 并支持热更新与独立降级",
        "fix": "将语种规则、词表与阈值下沉至 *Registry / *Config / *Spec 并支持热更新，保持逻辑层语种无关。",
    },
    "DESIGN-002-LEGACY-BYPASS": {
        "name": "历史主链路非侵入旁路信号",
        "summary": "Diff 将既有方法调用包裹进新增 `if (...)` 旁路块，或在既有大型类中新增 `private boolean last*/*Authoritative/*Handled` 跨方法隐式标志",
        "doc_fix": "放行路径保持历史主链路零改动、零状态污染；决策通过显式返回值传递",
        "fix": "放行路径保持历史主链路零改动、零状态污染；决策通过显式返回值传递而非跨方法可变布尔标志。",
    },
    "DESIGN-003-HOTPATH-COST": {
        "name": "热路径短路顺序与重复计算信号",
        "summary": "同一文件重复 `Normalizer.normalize(...)`、将重计算提到廉价 `TOO_LONG`/长度早退之前，或将正则/Key匹配放在廉价环境/开关短路判定之前",
        "doc_fix": "保持 O(1) 长度/空值/开关早退在前（如 `isSigEnabled() && isTargetKey(k)`），命中分支后按需延迟计算并复用规范化结果",
        "fix": "保持 O(1) 长度/空值/开关早退在前，命中分支后按需延迟计算并复用规范化结果。",
        "messages": {
            "[Hot-path short-circuit order signal] Regex/key matching runs before env or feature-flag guard, incurring matching cost even when disabled": "[热路径短路顺序信号] 正则/Key 匹配位于环境或开关判定之前，即使开关关闭也会产生匹配开销",
        },
    },
    "DESIGN-004-NULL-FAILOPEN": {
        "name": "空值 fail-open 边界契约信号",
        "summary": "`*Decider`/`*Guard`/`*Filter`/`*Processor`/`*Gate` 中新增 `if (x != null && (<范围>)) { return false; }`（`x == null` 穿透执行）",
        "doc_fix": "若契约要求不确定时 fail-open 放行，改为 `if (x == null || ...)`",
        "fix": "若契约要求不确定时 fail-open 放行，请改为 `if (x == null || ...)`；如刻意穿透请显式注释说明。",
    },
    "DESIGN-005-UNUSED-PRIVATE": {
        "name": "未引用私有死代码信号",
        "summary": "Diff 新增的 `private` 方法在当前文件内无任何调用点（排除框架反射注解与序列化钩子）",
        "doc_fix": "确认是否遗漏接入调用，或删除无引用的私有死代码",
        "fix": "确认是否遗漏接入调用点，或删除无引用的私有死代码。",
    },
    "DESIGN-006-INDENT-NOISE": {
        "name": "最小 Diff 缩进/空白噪音信号",
        "summary": "Diff 中存在 ≥3 行无代码块层级变化的纯缩进/空白噪音改动",
        "doc_fix": "遵守最小 Diff 原则，还原无关行的缩进/格式化变更以降低人工 Review 风险",
        "fix": "遵守最小 Diff 原则，还原无关行的缩进/格式化变更以降低人工 Review 风险。",
    },
}

# Ordered regex-based translators for dynamic violation messages (preserving dynamic parameters)
DYNAMIC_MESSAGE_PATTERNS: List[Tuple[re.Pattern, str]] = [
    # AI-HYGIENE-001
    (
        re.compile(
            r"^\[Test Slimming\] Single test class contains (\d+) @Test methods \((\d+) lines, avg ([0-9.]+) assertions\), suggesting mechanical test padding; keep only core business logic and key boundary cases$"
        ),
        r"[测试瘦身] 单测试类包含 \1 个 @Test 方法（\2 行，平均 \3 个断言），疑似机械堆量单测，请仅保留核心业务逻辑与关键边界用例",
    ),
    (
        re.compile(
            r"^\[Test Slimming\] Single test class contains (\d+) @Test methods \((\d+) lines\), suggesting mechanical test padding; keep only core business logic and key boundary cases$"
        ),
        r"[测试瘦身] 单测试类包含 \1 个 @Test 方法（\2 行），疑似机械堆量单测，请仅保留核心业务逻辑与关键边界用例",
    ),
    # AI-HYGIENE-002
    (
        re.compile(
            r"^\[Redundant Fallback\] (\d+) fallback symbols detected in a single file; check for obsolete AI iteration leftovers$"
        ),
        r"[冗余兜底] 单文件检测到 \1 处 fallback 符号，请排查是否残留 AI 迭代遗留的废弃兜底分支",
    ),
    # AI-HYGIENE-006
    (
        re.compile(
            r"^\[Commented Code\] Detected (\d+) consecutive commented-out code lines; delete dead code instead of keeping commented blocks$"
        ),
        r"[注释代码块] 检测到连续 \1 行被注释掉的代码，请直接删除死代码而非保留大段注释",
    ),
    # AI-HYGIENE-007
    (
        re.compile(
            r"^\[Duplicate Variant\] Variant file `([^`]+)` exists alongside original `([^`]+)`; evolve in place instead of keeping parallel copies$"
        ),
        r"[平行副本] 副本文件 `\1` 与原文件 `\2` 并存，请直接在原文件演进并删除平行副本",
    ),
    (
        re.compile(
            r"^\[Duplicate Variant\] Variant method `([^`]+)\(\)` coexists with `([^`]+)\(\)` in the same file; evolve the original and remove the duplicate$"
        ),
        r"[平行副本] 同文件中副本方法 `\1()` 与原方法 `\2()` 并存，请在原方法演进并删除副本",
    ),
    # AI-HYGIENE-008
    (
        re.compile(
            r"^\[Stub Placeholder\] Detected a stub method throwing 'not implemented'; complete the implementation or explicitly drop the scope before sign-off$"
        ),
        r"[空壳占位] 检测到抛出 'not implemented' 的空壳方法，请补齐真实实现或在交付前显式移除该范围",
    ),
    (
        re.compile(
            r"^\[Stub Placeholder\] Detected a 'TODO implement / not implemented / placeholder' comment; complete the implementation or explicitly drop the scope before sign-off$"
        ),
        r"[空壳占位] 检测到 'TODO implement / not implemented / placeholder' 占位注释，请补齐真实实现或显式移除该范围",
    ),
    # SECURITY-001
    (
        re.compile(
            r"^\[Security Redline\] Detected hardcoded private key content \(PRIVATE KEY\); never commit plaintext credentials to source control$"
        ),
        r"[安全红线] 检测到硬编码私钥内容 (PRIVATE KEY)，严禁将明文凭据提交至代码仓库",
    ),
    (
        re.compile(
            r"^\[Security Redline\] Detected suspected hardcoded AWS Access Key ID \(AKIA\.\.\.\); never commit plaintext credentials to source control$"
        ),
        r"[安全红线] 检测到疑似硬编码 AWS Access Key ID (AKIA...)，严禁将明文凭据提交至代码仓库",
    ),
    (
        re.compile(
            r"^\[Security Redline\] Detected suspected hardcoded Aliyun AccessKey ID \(LTAI\.\.\.\); never commit plaintext credentials to source control$"
        ),
        r"[安全红线] 检测到疑似硬编码阿里云 AccessKey ID (LTAI...)，严禁将明文凭据提交至代码仓库",
    ),
    (
        re.compile(
            r"^\[Security Redline\] Detected suspected hardcoded GitHub Personal/App Token; never commit plaintext credentials to source control$"
        ),
        r"[安全红线] 检测到疑似硬编码 GitHub Token，严禁将明文凭据提交至代码仓库",
    ),
    (
        re.compile(
            r"^\[Security Redline\] Detected suspected hardcoded API Secret Key \(sk-\.\.\.\); never commit plaintext credentials to source control$"
        ),
        r"[安全红线] 检测到疑似硬编码 API Secret Key (sk-...)，严禁将明文凭据提交至代码仓库",
    ),
    (
        re.compile(
            r"^\[Security Redline\] Detected (.+); never commit plaintext credentials to source control$"
        ),
        r"[安全红线] 检测到敏感凭据 (\1)，严禁将明文凭据提交至代码仓库",
    ),
    # LEGACY-005 / 006 / 016
    (
        re.compile(
            r"^Do not interpolate \$\{([^}]+)\} inside MyBatis XML statements; use #\{\} to prevent SQL injection$"
        ),
        r"禁止在 MyBatis XML 语句中使用 ${\1} 动态拼接 SQL，请改用 #{} 防止 SQL 注入",
    ),
    (
        re.compile(r"^Do not concatenate variables with '\+' inside MyBatis-Plus (\w+)\(\)$"),
        r"禁止在 MyBatis-Plus \1() 中使用 '+' 拼接变量",
    ),
    (
        re.compile(
            r"^\[Redis Policy\] ([^(]+)\(k, v\) has no expiration TTL; never write permanent keys without TTL in production$"
        ),
        r"[Redis 规范] \1(k, v) 未设置过期时间 TTL，生产环境严禁写入无过期时间的永久 Key",
    ),
    # LESSON-001 / 007 / 008
    (
        re.compile(
            r"^\[LSN-001 incident\] `([^`]+)` must not reverse-call draft API `([^`]+)` inside its body\.$"
        ),
        r"[LSN-001 事故防线] `\1` 方法体内严禁逆向调用草稿接口 `\2`。",
    ),
    (
        re.compile(
            r"^\[LSN-007 architecture\] Logic layer hardcodes locale branch \(([^)]+)\), causing multi-locale if-else decay and bypassing hot-reload(.*)$"
        ),
        r"[LSN-007 架构防线] 逻辑层硬编码语种分支 (\1)，将导致多语 if-else 腐化并绕过热更新\2",
    ),
    (
        re.compile(
            r"^\[LSN-007 architecture\] Logic layer hardcodes locale wordlist/threshold constant \(([^)]+)\), breaking data-driven layering(.*)$"
        ),
        r"[LSN-007 架构防线] 逻辑层硬编码语种词表/阈值常量 (\1)，破坏数据驱动分层\2",
    ),
    (
        re.compile(
            r"^\[LSN-007 architecture\] Logic layer hardcodes multi-locale wordlist collection \((\d+) items\), bypassing hot-reload(.*)$"
        ),
        r"[LSN-007 架构防线] 逻辑层硬编码多语词表集合 (\1 项)，绕过热更新\2",
    ),
    (
        re.compile(
            r"^\[LSN-008 incident guard\] Committing on temporary detour branch '([^']+)'; fixes must converge on the original feature branch to prevent release omissions\.$"
        ),
        r"[LSN-008 防漏发提醒] 当前正提交于临时旁路分支 '\1'，修复必须收敛回原需求分支以防漏发。",
    ),
    # DESIGN-001 .. 006
    (
        re.compile(
            r"^\[Layer-leak signal\] Logic class adds hardcoded locale branch \(([^)]+)\)(.*); move to data-driven lexicon/config model$"
        ),
        r"[分层泄漏信号] 逻辑类新增硬编码语种分支 (\1)\2，请下沉至数据驱动词表/配置模型",
    ),
    (
        re.compile(
            r"^\[Layer-leak signal\] Logic class adds locale wordlist/threshold constant \(([^)]+)\)(.*), bypassing config hot-reload$"
        ),
        r"[分层泄漏信号] 逻辑类新增语种词表/阈值常量 (\1)\2，将绕过配置热更新",
    ),
    (
        re.compile(
            r"^\[Layer-leak signal\] Logic class adds hardcoded multi-language wordlist \((\d+) entries\)(.*); move to lexicon/config class$"
        ),
        r"[分层泄漏信号] 逻辑类新增硬编码多语词表 (\1 项)\2，请下沉至词表/配置类",
    ),
    (
        re.compile(
            r"^\[Legacy-path bypass signal\] Existing call `([^`]+)` is wrapped in a new conditional branch and may skip legacy interception/cleanup$"
        ),
        r"[历史主链路旁路信号] 既有调用 `\1` 被包裹进新增条件分支，可能导致跳过历史拦截或清理逻辑",
    ),
    (
        re.compile(
            r"^\[Implicit state-flag signal\] Added cross-method instance boolean flag `([^`]+)` to an existing large class; risks reentrancy/stale state and implicit downstream control-flow shifts$"
        ),
        r"[隐式状态标志信号] 在既有大型类中新增跨方法实例布尔标志 `\1`，存在重入/脏状态与隐式跳过下游链路风险",
    ),
    (
        re.compile(
            r"^\[Hot-path duplicate work signal\] File contains (\d+) `Normalizer\.normalize\(\.\.\.\)` calls; may normalize the same input repeatedly$"
        ),
        r"[热路径重复计算信号] 同文件存在 \1 处 `Normalizer.normalize(...)` 调用，可能对同一输入重复规范化",
    ),
    (
        re.compile(
            r"^\[Hot-path short-circuit regression signal\] Added `([^`]+)` runs before the cheap length/early-return guard on line (\d+), causing wasted allocations/scans on non-matching traffic$"
        ),
        r"[热路径短路倒退信号] 新增重计算 `\1` 位于第 \2 行廉价长度/早退判定之前，会导致不命中流量白白分配与扫描",
    ),
    (
        re.compile(
            r"^\[Fail-open boundary signal\] Guard `([^`]+) != null && \(\.\.\.\)` returns false only when non-null; `[^`]+ == null` skips the boundary check and falls through$"
        ),
        r"[Fail-open 边界信号] 条件 `\1 != null && (...)` 仅在非空时返回 false，`\1 == null` 将绕过边界校验继续穿透",
    ),
    (
        re.compile(
            r"^\[Unused private method signal\] Newly added private method `([^`]+)\(\)` has no call sites in this file and looks like dead code$"
        ),
        r"[未引用私有方法信号] 新增 private 方法 `\1()` 在本文件内无任何调用点，疑似死代码",
    ),
    (
        re.compile(
            r"^\[Minimal-diff noise signal\] Detected (\d+) whitespace/indentation-only lines without structural block changes, polluting the diff$"
        ),
        r"[最小 Diff 噪音信号] 检测到 \1 行无代码块层级变化的纯缩进/空白改动，污染 Diff 审查",
    ),
]

# Ordered regex-based translators for dynamic fix hints
DYNAMIC_FIX_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (
        re.compile(
            r"^If the contract requires fail-open when uncertain, use `if \(([^`]+) == null \|\| \.\.\.\)`; if null fall-through is intentional, document it explicitly\.$"
        ),
        r"若契约要求不确定时 fail-open 放行，请改为 `if (\1 == null || ...)`；若空值穿透属刻意设计，请显式注释说明。",
    ),
]


def localize_violation(rule_id: str, message: str, fix: str) -> Tuple[str, str]:
    """Translate an English violation (message, fix) pair into Chinese."""
    loc_msg = message
    matched_msg = False
    for pattern, repl in DYNAMIC_MESSAGE_PATTERNS:
        new_msg, count = pattern.subn(repl, loc_msg, count=1)
        if count > 0:
            loc_msg = new_msg
            matched_msg = True
            break

    rule_entry = RULE_TEXTS.get(rule_id, {})
    if not matched_msg:
        exact_map = rule_entry.get("messages")
        if isinstance(exact_map, dict) and message in exact_map:
            loc_msg = exact_map[message]
        elif rule_entry.get("message"):
            loc_msg = rule_entry["message"]

    loc_fix = fix
    matched_fix = False
    for pattern, repl in DYNAMIC_FIX_PATTERNS:
        new_fix, count = pattern.subn(repl, loc_fix, count=1)
        if count > 0:
            loc_fix = new_fix
            matched_fix = True
            break
    if not matched_fix and rule_entry.get("fix"):
        loc_fix = rule_entry["fix"]

    return loc_msg, loc_fix


def localize_rule_meta(rule_id: str, base: Dict[str, str]) -> Dict[str, str]:
    """Overlay Chinese metadata fields onto a rule catalog entry."""
    entry = RULE_TEXTS.get(rule_id)
    if not entry:
        return base
    out = dict(base)
    for field in ("name", "summary", "doc_fix", "fix"):
        if entry.get(field):
            out[field] = entry[field]
    return out

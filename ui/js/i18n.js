// Zero-dependency client localization for Local Governance Web UI (en / zh).

const LANG_STORAGE_KEY = "ai_guard_ui_lang";
let currentLocale = "en";

const MESSAGES = {
  en: {
    "app.title": "AI Local Guard · Local Governance Console",
    "app.loading": "Loading governance data...",
    "app.loadError": "Failed to load view",

    "nav.ariaLabel": "Governance views",
    "nav.status": "Guard Status",
    "nav.audit": "Audit & Evolution",
    "nav.rules": "Rule Catalog",

    "sidebar.scopeTitle": "Scope Boundary",
    "sidebar.scopeDesc":
      "Cross-repo, cross-agent, long-term rule governance and lesson evolution console. Code editing and diffs remain in your IDE.",

    "filter.repoLabel": "Repository",
    "filter.allRepos": "All discovered repos",
    "filter.packLabel": "Rule Pack",
    "filter.packAll": "All (core + java + team)",
    "filter.packCore": "All-language core (core)",
    "filter.packJava": "Java pack (java)",
    "filter.packTeam": "Team pack only (team)",
    "filter.sinceLabel": "Window",
    "filter.since24h": "Last 24h",
    "filter.since7d": "Last 7d",
    "filter.since30d": "Last 30d",
    "filter.since90d": "Last 90d",
    "filter.sinceAll": "All history",
    "filter.clear": "Clear filters",

    "topbar.checking": "Checking...",
    "topbar.refresh": "Refresh",
    "topbar.themeLight": "Light Theme",
    "topbar.themeDark": "Dark Theme",
    "topbar.armedError": "Guardrails degraded",
    "topbar.hooksUnlocked": "Global hooks unlocked · {armed}/{total} Agents",
    "topbar.armedOk": "Guardrails armed · {armed}/{total} Agents",
    "lang.toggle": "中文",
    "lang.toggleAria": "Switch to Chinese",

    "drawer.ariaLabel": "Detail drawer",

    "auth.title": "Session Token Required",
    "auth.hintBeforeCmd": "Copy the session token from the ",
    "auth.hintBetween": " terminal output (or open the startup link with ",
    "auth.hintAfter": ").",
    "auth.unlock": "Unlock Console",
    "auth.verifyFailed": "Token verification failed",
    "auth.expired": "Session token is invalid or expired. Please enter it again.",

    "common.close": "Close",
    "common.retry": "Retry",
    "common.frozenRedline": "Frozen Redline",
    "common.frozenShort": "Frozen",
    "common.unsuppressible": "Unsuppressible",

    "toast.refreshed": "Governance status refreshed",

    "copy.defaultLabel": "content",
    "copy.success": "Copied {label}",
    "copy.failed": "Failed to copy {label}; please copy manually",
    "copy.path": "path",
    "copy.doctorCmd": "doctor command",
    "copy.installCmd": "setup command",
    "copy.auditCmd": "audit command",
    "copy.packsCmd": "packs command",
    "copy.scanCmd": "scan command",
    "copy.location": "location",
    "copy.ruleDoc": "rule entry",
    "copy.ruleSkeleton": "rule skeleton",
    "copy.fullPromo": "promotion template",
    "copy.promoCmd": "promote command",

    "statusCode.idle": "Not triggered in window",
    "statusCode.idleShort": "— Idle",
    "statusCode.healthy": "Healthy",
    "statusCode.frozen_bypass": "Frozen redline bypassed",
    "statusCode.overly_strict": "Possibly overly strict / high false-positive rate",
    "statusCode.occasional_bypass": "Occasional bypasses",
    "statusCode.release_only": "Release merge noise only",

    "logFile.interceptions.jsonl": "Interceptions",
    "logFile.bypasses.jsonl": "Bypasses",
    "logFile.lessons.jsonl": "Manual Lessons",
    "logFile.agent_hooks.jsonl": "Agent Edit Guardrails",

    "status.copyPathTitle": "Click to copy full path: {path}",
    "status.agentArmed": "Armed",
    "status.agentPartial": "Partial",
    "status.agentUnarmed": "Not connected",
    "status.realtimeHooks": "Realtime Hooks",
    "status.hookActive": "Active",
    "status.hookInactive": "Not connected",
    "status.hooksPath": "Hooks Path",
    "status.globalRules": "Global Rules",
    "status.rulesLinked": "Referenced",
    "status.rulesUnlinked": "Not referenced",
    "status.rulesPath": "Rules Path",
    "status.genericRepo": "Generic Repo",
    "status.pageTitle": "Global Guardrail Status",
    "status.pageSubtitle":
      "Base dir {baseDir} · Verify multi-agent guardrails, global Git shims, and local repository defenses",
    "status.copyDoctorBtn": "Copy CLI: ai-guard doctor",
    "status.bannerOk": "All core health checks passed — guardrail system is healthy",
    "status.bannerFail": "Environment issues detected — review check details below",
    "status.copyInstallBtn": "Copy Setup CLI (--setup-agents)",
    "status.kpiAgents": "AI Agent Guardrails Armed",
    "status.kpiShims": "Global Git Shims",
    "status.hooksLocked": "core.hooksPath locked",
    "status.hooksNotLocked": "core.hooksPath not locked",
    "status.kpiRules": "Loaded Guardrail Rules",
    "status.kpiHooks": "Agent Edit-Time Interceptions",
    "status.kpiHooksMeta": "Blocked {denies} · Warned {warns}",
    "status.runtimeCardTitle": "Runtime Base & Git Gates",
    "status.healthy": "Healthy",
    "status.unhealthy": "Issue",
    "status.pythonEnv": "Python Runtime",
    "status.gitVersion": "Git Version",
    "status.defaultJdk": "Default JDK",
    "status.globalHooksPath": "Global core.hooksPath",
    "status.unset": "(unset)",
    "status.verifyGate": "pre-push verifyGate",
    "status.auditDir": "Audit Directory",
    "status.packsCardTitle": "Rule Packs & CLI Toolchain",
    "status.cliCount": "{count} executables",
    "status.packRow": "Pack {name} [{scope}]",
    "status.ruleCount": "{count} rules",
    "status.cliReady": "Ready",
    "status.cliNoPerm": "No exec perm",
    "status.cliMissing": "Missing",
    "status.reposCardTitle": "Active Local Repository Snapshots",
    "status.reposCardSub":
      "Click any repository to jump straight to its audit events and rule matrix",
    "status.reposEmpty":
      "No repository audit records yet. Repositories appear here when intercepted or launched with --repo.",
    "status.colRepo": "Repository",
    "status.colBranch": "Current Branch",
    "status.colStack": "Tech Stack",
    "status.colOverride": "Local Hooks Override",
    "status.colVerify": "agent-verify Receipt",
    "status.colEvents": "Audit Events",
    "status.colAction": "Action",
    "status.dirMissing": "Dir missing",
    "status.receiptMatched": "Matched ({mode})",
    "status.receiptExpired": "Receipt expired",
    "status.receiptMissing": "Not issued",
    "status.overrideBadge": "Override: {path}",
    "status.followGlobal": "Follows global",
    "status.tempBranch": "LSN-008 Bypass Branch",
    "status.viewAudit": "View audit →",
    "status.hooksCardTitle": "AI Agent Edit-Time Interceptions (agent_hooks.jsonl)",
    "status.hooksEmpty":
      "No agent edit-time interceptions yet (recorded automatically when Antigravity / Claude / Codex triggers PreToolUse or PostToolUse).",
    "status.colTime": "Time",
    "status.colAgent": "Agent",
    "status.colPhase": "Phase",
    "status.colDecision": "Decision",
    "status.colReasonTarget": "Reason / Target",
    "status.drawerDenyTitle": "Agent Tool Call Block Details",
    "status.drawerWarnTitle": "Agent Edit-Time Warning Details",
    "status.drawerReason": "Reason",

    "audit.timelineEmpty": "No timeline events for the current filters.",
    "audit.dayReadout":
      "{date} · Interceptions {interceptions} · Dev Bypasses {devBypasses} · Release Noise {releaseBypasses} · Agent Hooks {agentHooks}",
    "audit.segIntercept": "Interceptions",
    "audit.segDevBypass": "Dev Bypasses",
    "audit.segRelNoise": "Release Noise",
    "audit.segRelNoiseLegend": "Release merge noise",
    "audit.segAgentHook": "Agent Hook",
    "audit.promoTabDoc": "Rule Entry ({target})",
    "audit.promoTabPy": "Python Rule Skeleton ({target})",
    "audit.promoModalTitle": "Rule Promotion Template · {tag} ({count} hits, scope={scope})",
    "audit.copySnippetBtn": "Copy Active Snippet",
    "audit.copyFullMdBtn": "Copy Full Markdown Report",
    "audit.copyPromoCliBtn": "Copy CLI: guard-audit --promote-lesson {tag}",
    "audit.releaseNoiseBadge": "Release merge noise",
    "audit.releaseNoiseShort": "Release noise",
    "audit.fieldRepo": "Repository",
    "audit.fieldBranch": "Branch",
    "audit.fieldUser": "Committer",
    "audit.fieldLocation": "Location / Target",
    "audit.sectionTarget": "Triggered Content / Command",
    "audit.sectionLine": "Matched Code Line",
    "audit.sectionHookReason": "Interception Reason",
    "audit.sectionRuleMsg": "Rule Warning Details",
    "audit.sectionBypassReason": "Bypass / Exemption Reason",
    "audit.copyLocBtn": "Copy path:line",
    "audit.viewInRulesBtn": "View in Rule Catalog",
    "audit.pageTitle": "Long-Term Audit & Rule Evolution",
    "audit.pageSubtitle":
      "Separate release/* merge noise to measure real false-positive rates · Detect ≥2x recurring clusters and promote into hard rules",
    "audit.copyAuditCliBtn": "Copy CLI: guard-audit",
    "audit.frozenAlertTitle":
      "Critical frozen redlines bypassed on dev branches (relaxation strictly forbidden)",
    "audit.frozenAlertSuffix": " — Click a matrix row below to review the offending code.",
    "audit.countUnit": "{count}x",
    "audit.strictAlertTitle": "Potentially overly strict / high-bypass flexible rules (≥30%)",
    "audit.kpiIntercepts": "Total Interceptions",
    "audit.kpiBypassRate": "Real Dev Bypass Rate",
    "audit.kpiBypassMeta": "Dev bypasses {dev} · Release noise excluded {rel}",
    "audit.kpiFrozen": "Frozen Redline Bypasses",
    "audit.kpiFrozenMeta": "LOCK-BAN / TX-ISOLATION and other core redlines",
    "audit.kpiClusters": "≥2x Pending Promotion Clusters",
    "audit.kpiClustersMeta": "Recurring rules {rules} · Manual lessons {lessons}",
    "audit.trendTitle": "Daily Interceptions & Bypasses Trend",
    "audit.trendSub": "Hover or focus bars to inspect daily breakdown",
    "audit.inspectorAria": "Event details panel",
    "audit.inspectorEmpty":
      "Select any event row on the left to inspect code context, bypass reason, and jump to the rule definition.",
    "audit.loadingEvents": "Loading events...",
    "audit.filteredByRule": "Filtered by rule: {ruleId} ✕",
    "audit.eventsEmpty": "No events match the current filters.",
    "audit.colTime": "Time",
    "audit.colRuleAgent": "Rule / Agent",
    "audit.colRepoBranch": "Repo / Branch",
    "audit.colTarget": "Target Location",
    "audit.colBypassReason": "Bypass Reason",
    "audit.colMatchSummary": "Match Summary",
    "audit.matrixTitle": "Rule Health Matrix",
    "audit.matrixSub": "Click a row to filter events below",
    "audit.matrixEmpty": "No rule hits in the current window.",
    "audit.colRuleId": "Rule ID",
    "audit.colPack": "Pack",
    "audit.colIntercepts": "Intercepts",
    "audit.colDevBypass": "Dev Bypass",
    "audit.colRelNoise": "Release Merge",
    "audit.colDevRate": "Dev Bypass Rate",
    "audit.colStatus": "Status",
    "audit.tabInterceptions": "Interceptions",
    "audit.tabBypasses": "Bypasses / Exemptions",
    "audit.tabAgentHooks": "Agent Live Hooks",
    "audit.searchPlaceholder": "Search rule / file / branch / reason...",
    "audit.explorerTitle": "Event Stream Explorer",
    "audit.hideReleaseNoise": "Hide release/* merge noise",
    "audit.tagPlaceholder": "Tag (e.g. DTO_TIME)",
    "audit.scopeTeam": "team (Team)",
    "audit.scopeCore": "core (All-language Core)",
    "audit.scopeJava": "java (Java Pack)",
    "audit.summaryPlaceholder":
      "Describe root cause and constraint in plain words (≥2 hits trigger promotion)",
    "audit.lessonRecordedReady": "Recorded {tag} ({count} hits — promotion threshold reached!)",
    "audit.lessonRecorded": "Recorded lesson {tag}",
    "audit.recordFailed": "Failed to record lesson",
    "audit.fieldTag": "Lesson Tag (TAG)",
    "audit.fieldScope": "Target Pack",
    "audit.fieldSummary": "Lesson Summary",
    "audit.recordBtn": "Record Lesson",
    "audit.promoCardTitle": "≥2x Lesson Clusters & Rule Promotion Workbench",
    "audit.promoCardSub":
      "Promote issues occurring ≥2 times into AGENTS.md guidelines or static rules",
    "audit.manualClustersTitle": "Manual Lesson Clusters Ready for Promotion (≥2x)",
    "audit.manualClustersEmpty": "No manual lesson tags have reached the ≥2x threshold yet.",
    "audit.generateSkeletonBtn": "Generate Skeleton",
    "audit.generateFailed": "Generation failed",
    "audit.ruleClustersTitle": "High-Frequency Recurring Static Rules (≥2x)",
    "audit.ruleClustersEmpty": "No static rules have recurred ≥2 times yet.",
    "audit.reposPrefix": "Repos: {repos}",
    "audit.filterEventsBtn": "Filter Events",
    "audit.recentLessons": "Recent Manual Lessons ({count})",
    "audit.previewSkeletonBtn": "Preview Skeleton",
    "audit.archiveBtn": "Archive Current Logs",
    "audit.archiveConfirmBtn": "Click again to archive to audit/archive/",
    "audit.archiveSuccess": "Safely archived {count} log files",
    "audit.archiveFailed": "Archive failed",
    "audit.storageTitle": "Audit Log Storage & Safe Archiving",
    "audit.logFileMeta": "{lines} lines · 10MB auto-rotate ({pct}%)",
    "audit.archivesLabel": "Archives:",

    "rules.detectionKind": "Detection: {kind}",
    "rules.incidentBg": "Incident / Spec Background",
    "rules.fixGuidance": "Standard Fix Guidance",
    "rules.fileTypes": "Target Files",
    "rules.strictUpgrade": "Block in strict mode",
    "rules.strictYes": "Yes",
    "rules.strictNo": "No (warn only)",
    "rules.windowMetrics": "Window Intercepts / Dev Bypasses",
    "rules.healthStatus": "Health Status",
    "rules.traceInAuditBtn": "Trace Hits in Audit",
    "rules.copyScanBtn": "Copy Scan Command",
    "rules.pageTitle": "Live Rule Catalog",
    "rules.pageSubtitle":
      "Connects static rule specs (core / java / team) with live audit hit rates · Click KPIs or use ↑/↓ keys to browse details",
    "rules.copyPacksBtn": "Copy CLI: ai-guard --list-packs",
    "rules.kpiVisible": "Visible Rules",
    "rules.kpiFrozen": "Frozen Non-Relaxable Redlines",
    "rules.kpiFrozenMeta": "Click to filter LSN-003/009 and core redlines",
    "rules.kpiActive": "Active in Window",
    "rules.kpiActiveMeta": "Window: {since} (click to filter)",
    "rules.kpiPacks": "Isolated Rule Packs",
    "rules.kpiPacksMeta": "Shared packs vs team incident guardrails",
    "rules.sevAll": "All Severities",
    "rules.sevError": "ERROR Only",
    "rules.sevWarn": "WARN Only",
    "rules.traitAll": "All Traits",
    "rules.traitActive": "Hit in Window",
    "rules.traitFrozen": "Frozen Redlines",
    "rules.traitUnsup": "Non-ignorable",
    "rules.sortActive": "Sort: Active Hits First",
    "rules.sortId": "Sort: Rule ID",
    "rules.sortSeverity": "Sort: Severity (ERROR first)",
    "rules.searchPlaceholder": "Search Rule ID / incident code / keyword...",
    "rules.pillAll": "All ({count})",
    "rules.pillActive": "Active ({count})",
    "rules.pillFrozen": "Frozen ({count})",
    "rules.pillUnsup": "Unsuppressible ({count})",
    "rules.inspectorAria": "Rule details panel",
    "rules.inspectorEmpty":
      "Select any rule on the left to inspect its incident background, fix guidance, and hit metrics.",
    "rules.empty": "No rules match the current filters.",
    "rules.colId": "Rule ID",
    "rules.colPackCat": "Pack / Category",
    "rules.colSevConstraints": "Severity & Constraints",
    "rules.colName": "Description",
    "rules.colFiles": "Target Files",
    "rules.colHits": "Intercepts / Bypasses",
    "rules.colHealth": "Health",
  },

  zh: {
    "app.title": "AI Local Guard · 本机研发治理驾驶舱",
    "app.loading": "正在加载治理数据...",
    "app.loadError": "加载视图失败",

    "nav.ariaLabel": "治理视图",
    "nav.status": "守护态势",
    "nav.audit": "审计与进化",
    "nav.rules": "规则资产库",

    "sidebar.scopeTitle": "职责边界",
    "sidebar.scopeDesc":
      "跨仓库、跨 Agent、长周期规则守护与踩坑进化台。代码编辑与 Diff 仍归属 IDE。",

    "filter.repoLabel": "仓库",
    "filter.allRepos": "全部已发现仓库",
    "filter.packLabel": "规则包",
    "filter.packAll": "全部 (core + java + team)",
    "filter.packCore": "全语言核心 (core)",
    "filter.packJava": "Java 语言包 (java)",
    "filter.packTeam": "仅团队包 (team)",
    "filter.sinceLabel": "时间窗",
    "filter.since24h": "近 24 小时",
    "filter.since7d": "近 7 天",
    "filter.since30d": "近 30 天",
    "filter.since90d": "近 90 天",
    "filter.sinceAll": "全部历史",
    "filter.clear": "清除筛选",

    "topbar.checking": "检查中...",
    "topbar.refresh": "刷新",
    "topbar.themeLight": "浅色主题",
    "topbar.themeDark": "深色主题",
    "topbar.armedError": "防线存在异常",
    "topbar.hooksUnlocked": "全局 Hook 未锁定 · {armed}/{total} Agent",
    "topbar.armedOk": "防线已武装 · {armed}/{total} Agent",
    "lang.toggle": "EN",
    "lang.toggleAria": "切换为英文",

    "drawer.ariaLabel": "详情抽屉",

    "auth.title": "需要会话访问令牌",
    "auth.hintBeforeCmd": "请从 ",
    "auth.hintBetween": " 终端启动输出中复制会话令牌（或直接使用启动链接中的 ",
    "auth.hintAfter": " 访问）。",
    "auth.unlock": "解锁控制台",
    "auth.verifyFailed": "令牌校验失败",
    "auth.expired": "会话令牌无效或已过期，请重新输入。",

    "common.close": "关闭",
    "common.retry": "重试",
    "common.frozenRedline": "冻结红线",
    "common.frozenShort": "冻结",
    "common.unsuppressible": "不可抑制",

    "toast.refreshed": "已刷新治理态势",

    "copy.defaultLabel": "内容",
    "copy.success": "已复制{label}",
    "copy.failed": "复制{label}失败，请手动复制",
    "copy.path": "路径",
    "copy.doctorCmd": "诊断命令",
    "copy.installCmd": "安装命令",
    "copy.auditCmd": "审计命令",
    "copy.packsCmd": "分包命令",
    "copy.scanCmd": "扫描命令",
    "copy.location": "位置引用",
    "copy.ruleDoc": "规范条目",
    "copy.ruleSkeleton": "规则骨架",
    "copy.fullPromo": "完整沉淀模板",
    "copy.promoCmd": "沉淀命令",

    "statusCode.idle": "窗口内未触发",
    "statusCode.idleShort": "— 未触发",
    "statusCode.healthy": "正常",
    "statusCode.frozen_bypass": "⚠️ 关键红线被绕过",
    "statusCode.overly_strict": "🚨 疑似过严 / 误报率偏高",
    "statusCode.occasional_bypass": "⚡ 存在偶尔豁免",
    "statusCode.release_only": "ℹ️ 仅 release 合并带入",

    "logFile.interceptions.jsonl": "拦截事件",
    "logFile.bypasses.jsonl": "豁免/绕过",
    "logFile.lessons.jsonl": "人工踩坑",
    "logFile.agent_hooks.jsonl": "Agent 编辑期护栏",

    "status.copyPathTitle": "点击复制完整路径: {path}",
    "status.agentArmed": "已武装",
    "status.agentPartial": "部分接入",
    "status.agentUnarmed": "未接入",
    "status.realtimeHooks": "实时 Hooks",
    "status.hookActive": "已激活",
    "status.hookInactive": "未接入",
    "status.hooksPath": "Hooks 路径",
    "status.globalRules": "全局指令规则",
    "status.rulesLinked": "已引用",
    "status.rulesUnlinked": "未引用",
    "status.rulesPath": "规则路径",
    "status.genericRepo": "通用仓库",
    "status.pageTitle": "全局守护态势",
    "status.pageSubtitle":
      "基准目录 {baseDir} · 验证多端 AI Agent 护栏、Git 全局垫片与本机仓库防线状态",
    "status.copyDoctorBtn": "复制 CLI: ai-guard doctor",
    "status.bannerOk": "全部核心健康检查通过，守门员系统工作正常",
    "status.bannerFail": "检测到环境异常项，请核对下方检查明细",
    "status.copyInstallBtn": "复制接入命令 (--setup-agents)",
    "status.kpiAgents": "AI Agent 护栏激活",
    "status.kpiShims": "Git 全局垫片",
    "status.hooksLocked": "core.hooksPath 已锁定",
    "status.hooksNotLocked": "core.hooksPath 未锁定",
    "status.kpiRules": "已加载防线规则",
    "status.kpiHooks": "Agent 编辑期拦截记录",
    "status.kpiHooksMeta": "阻断 {denies} · 提醒 {warns}",
    "status.runtimeCardTitle": "运行基座与 Git 门禁",
    "status.healthy": "健康",
    "status.unhealthy": "异常",
    "status.pythonEnv": "Python 运行环境",
    "status.gitVersion": "Git 版本",
    "status.defaultJdk": "默认 JDK",
    "status.globalHooksPath": "全局 core.hooksPath",
    "status.unset": "(未设置)",
    "status.verifyGate": "pre-push verifyGate",
    "status.auditDir": "审计目录",
    "status.packsCardTitle": "规则包与 CLI 工具链",
    "status.cliCount": "{count} 个可执行入口",
    "status.packRow": "规则包 {name} [{scope}]",
    "status.ruleCount": "{count} 条规则",
    "status.cliReady": "就绪",
    "status.cliNoPerm": "无权限",
    "status.cliMissing": "缺失",
    "status.reposCardTitle": "本机活跃仓库守护快照",
    "status.reposCardSub": "点击任意仓库直接跳转至对应审计明细与规则矩阵",
    "status.reposEmpty":
      "暂无仓库审计记录；当任一仓库触发拦截或通过 --repo 启动时将在此显示。",
    "status.colRepo": "仓库",
    "status.colBranch": "当前分支",
    "status.colStack": "技术栈",
    "status.colOverride": "局部 Hooks 覆盖",
    "status.colVerify": "agent-verify 凭证",
    "status.colEvents": "审计事件",
    "status.colAction": "操作",
    "status.dirMissing": "目录不存在",
    "status.receiptMatched": "已匹配 ({mode})",
    "status.receiptExpired": "凭证已过期",
    "status.receiptMissing": "未签发",
    "status.overrideBadge": "覆盖: {path}",
    "status.followGlobal": "跟随全局",
    "status.tempBranch": "LSN-008 旁路分支",
    "status.viewAudit": "查看审计 →",
    "status.hooksCardTitle": "AI Agent 编辑期实时拦截动态 (agent_hooks.jsonl)",
    "status.hooksEmpty":
      "暂无 Agent 编辑期拦截记录（当 Antigravity / Claude / Codex 触发 PreToolUse 或 PostToolUse 拦截时自动写入）。",
    "status.colTime": "时间",
    "status.colAgent": "Agent",
    "status.colPhase": "阶段",
    "status.colDecision": "决策",
    "status.colReasonTarget": "拦截原因 / 目标",
    "status.drawerDenyTitle": "Agent 工具调用阻断详情",
    "status.drawerWarnTitle": "Agent 编辑期告警详情",
    "status.drawerReason": "原因",

    "audit.timelineEmpty": "当前筛选条件下暂无时间序列事件。",
    "audit.dayReadout":
      "{date} · 拦截 {interceptions} · 业务绕过 {devBypasses} · release噪声 {releaseBypasses} · Agent Hook {agentHooks}",
    "audit.segIntercept": "拦截",
    "audit.segDevBypass": "业务绕过",
    "audit.segRelNoise": "release噪声",
    "audit.segRelNoiseLegend": "release 带入噪声",
    "audit.segAgentHook": "Agent Hook",
    "audit.promoTabDoc": "规范条目 ({target})",
    "audit.promoTabPy": "Python 规则骨架 ({target})",
    "audit.promoModalTitle": "规则沉淀模板 · {tag} (累计 {count} 次, scope={scope})",
    "audit.copySnippetBtn": "复制当前片段",
    "audit.copyFullMdBtn": "复制完整 Markdown 报告",
    "audit.copyPromoCliBtn": "复制 CLI: guard-audit --promote-lesson {tag}",
    "audit.releaseNoiseBadge": "release 合并噪声",
    "audit.releaseNoiseShort": "release噪声",
    "audit.fieldRepo": "仓库",
    "audit.fieldBranch": "分支",
    "audit.fieldUser": "提交人",
    "audit.fieldLocation": "位置 / 目标",
    "audit.sectionTarget": "触发内容 / 命令",
    "audit.sectionLine": "命中代码行摘要",
    "audit.sectionHookReason": "拦截原因",
    "audit.sectionRuleMsg": "规则告警说明",
    "audit.sectionBypassReason": "豁免 / 绕过理由",
    "audit.copyLocBtn": "复制路径:行号",
    "audit.viewInRulesBtn": "在规则库查看",
    "audit.pageTitle": "长周期审计与规则进化",
    "audit.pageSubtitle":
      "剥离 release/* 合并噪声评估真实误报率 · 识别 ≥2 次复发聚簇并沉淀为硬规则",
    "audit.copyAuditCliBtn": "复制 CLI: guard-audit",
    "audit.frozenAlertTitle": "关键冻结红线被业务分支绕过（严禁放宽规则）",
    "audit.frozenAlertSuffix": " — 请点击下方矩阵行复核涉事代码。",
    "audit.countUnit": "{count} 次",
    "audit.strictAlertTitle": "存在疑似过严/高豁免率弹性规则 (≥30%)",
    "audit.kpiIntercepts": "拦截事件总数",
    "audit.kpiBypassRate": "业务真实豁免率",
    "audit.kpiBypassMeta": "业务绕过 {dev} 次 · 已剥离 release 噪声 {rel} 次",
    "audit.kpiFrozen": "冻结红线绕过",
    "audit.kpiFrozenMeta": "LOCK-BAN / TX-ISOLATION 等核心红线",
    "audit.kpiClusters": "≥2 次待沉淀聚簇",
    "audit.kpiClustersMeta": "静态复发 {rules} · 人工踩坑 {lessons}",
    "audit.trendTitle": "每日拦截与豁免趋势",
    "audit.trendSub": "悬停或聚焦柱段查看单日明细",
    "audit.inspectorAria": "事件详情面板",
    "audit.inspectorEmpty":
      "选择左侧任意事件行，即可在此固定面板查看上下文代码、豁免原因并跳转到规则。",
    "audit.loadingEvents": "正在加载明细...",
    "audit.filteredByRule": "已按规则过滤: {ruleId} ✕",
    "audit.eventsEmpty": "当前筛选条件下暂无事件记录。",
    "audit.colTime": "时间",
    "audit.colRuleAgent": "规则 / Agent",
    "audit.colRepoBranch": "仓库 / 分支",
    "audit.colTarget": "目标位置",
    "audit.colBypassReason": "豁免理由",
    "audit.colMatchSummary": "命中摘要",
    "audit.matrixTitle": "规则执行健康度矩阵",
    "audit.matrixSub": "点击行过滤下方事件流水",
    "audit.matrixEmpty": "当前窗口内暂无规则命中数据。",
    "audit.colRuleId": "规则 ID",
    "audit.colPack": "包",
    "audit.colIntercepts": "拦截",
    "audit.colDevBypass": "业务绕过",
    "audit.colRelNoise": "release带入",
    "audit.colDevRate": "业务豁免率",
    "audit.colStatus": "状态评估",
    "audit.tabInterceptions": "拦截事件",
    "audit.tabBypasses": "绕过 / 豁免明细",
    "audit.tabAgentHooks": "Agent 实时拦截",
    "audit.searchPlaceholder": "搜索规则 / 文件 / 分支 / 理由...",
    "audit.explorerTitle": "事件明细追溯",
    "audit.hideReleaseNoise": "隐藏 release/* 分支带入噪声",
    "audit.tagPlaceholder": "标签 (如 DTO_TIME)",
    "audit.scopeTeam": "team (团队)",
    "audit.scopeCore": "core (全语言核心)",
    "audit.scopeJava": "java (Java 语言包)",
    "audit.summaryPlaceholder": "用人话描述踩坑根因与约束（累计 >=2 次触发沉淀）",
    "audit.lessonRecordedReady": "已记录 {tag}（累计 {count} 次，已达沉淀阈值！）",
    "audit.lessonRecorded": "已记录踩坑 {tag}",
    "audit.recordFailed": "记录失败",
    "audit.fieldTag": "踩坑标签 (TAG)",
    "audit.fieldScope": "归属包",
    "audit.fieldSummary": "踩坑摘要",
    "audit.recordBtn": "记录踩坑",
    "audit.promoCardTitle": "≥2 次踩坑聚簇与规则沉淀工作台",
    "audit.promoCardSub": "同类问题出现 ≥2 次即固化为 AGENTS.md 规范或静态规则",
    "audit.manualClustersTitle": "人工踩坑待沉淀聚簇 (≥2 次)",
    "audit.manualClustersEmpty": "暂无达到 ≥2 次阈值的人工踩坑标签。",
    "audit.generateSkeletonBtn": "生成沉淀骨架",
    "audit.generateFailed": "生成失败",
    "audit.ruleClustersTitle": "静态规则高频复发 (≥2 次)",
    "audit.ruleClustersEmpty": "暂无累计 ≥2 次的静态规则复发聚簇。",
    "audit.reposPrefix": "仓库: {repos}",
    "audit.filterEventsBtn": "筛选明细",
    "audit.recentLessons": "最近人工踩坑记录 ({count} 条)",
    "audit.previewSkeletonBtn": "预览骨架",
    "audit.archiveBtn": "归档当前日志",
    "audit.archiveConfirmBtn": "再次点击确认安全归档至 audit/archive/",
    "audit.archiveSuccess": "已安全归档 {count} 个日志文件",
    "audit.archiveFailed": "归档失败",
    "audit.storageTitle": "审计日志存储与安全归档",
    "audit.logFileMeta": "{lines} 条 · 10MB 自动轮转 ({pct}%)",
    "audit.archivesLabel": "历史归档:",

    "rules.detectionKind": "检测: {kind}",
    "rules.incidentBg": "事故 / 规范背景",
    "rules.fixGuidance": "标准修复建议",
    "rules.fileTypes": "适用文件",
    "rules.strictUpgrade": "strict 模式阻断",
    "rules.strictYes": "是",
    "rules.strictNo": "否 (仅提示)",
    "rules.windowMetrics": "窗口拦截 / 业务绕过",
    "rules.healthStatus": "健康态",
    "rules.traceInAuditBtn": "在审计页追溯命中记录",
    "rules.copyScanBtn": "复制扫描命令",
    "rules.pageTitle": "活规则资产库",
    "rules.pageSubtitle":
      "打通静态规则规范 (core / java / team) 与真实审计命中率 · 点击 KPI 或使用 ↑/↓ 键快速浏览规则详情",
    "rules.copyPacksBtn": "复制 CLI: ai-guard --list-packs",
    "rules.kpiVisible": "当前可见规则",
    "rules.kpiFrozen": "不可放宽冻结红线",
    "rules.kpiFrozenMeta": "点击筛选 LSN-003/009 等核心红线",
    "rules.kpiActive": "窗口内活跃触发",
    "rules.kpiActiveMeta": "统计窗口: {since} (点击筛选)",
    "rules.kpiPacks": "规则包严格隔离",
    "rules.kpiPacksMeta": "公共通用 vs 团队事故防线",
    "rules.sevAll": "全部级别",
    "rules.sevError": "仅 ERROR",
    "rules.sevWarn": "仅 WARN",
    "rules.traitAll": "全部特性",
    "rules.traitActive": "窗口内有命中",
    "rules.traitFrozen": "冻结红线",
    "rules.traitUnsup": "不可 guard:ignore",
    "rules.sortActive": "排序: 活跃命中优先",
    "rules.sortId": "排序: 规则编号",
    "rules.sortSeverity": "排序: 级别 (ERROR 优先)",
    "rules.searchPlaceholder": "搜索 Rule ID / 事故编号 / 关键字...",
    "rules.pillAll": "全部 ({count})",
    "rules.pillActive": "活跃命中 ({count})",
    "rules.pillFrozen": "冻结红线 ({count})",
    "rules.pillUnsup": "不可抑制 ({count})",
    "rules.inspectorAria": "规则详情面板",
    "rules.inspectorEmpty":
      "选择左侧任意规则即可在此固定面板查看事故背景、修复指引与命中统计。",
    "rules.empty": "没有匹配当前筛选条件的规则。",
    "rules.colId": "规则 ID",
    "rules.colPackCat": "包 / 分类",
    "rules.colSevConstraints": "级别与约束",
    "rules.colName": "规则说明",
    "rules.colFiles": "适用文件",
    "rules.colHits": "拦截 / 绕过",
    "rules.colHealth": "健康态",
  },
};

function normalizeLocale(raw) {
  if (!raw) {
    return "";
  }
  const s = String(raw).trim().toLowerCase();
  if (s.startsWith("zh")) {
    return "zh";
  }
  if (s.startsWith("en")) {
    return "en";
  }
  return "";
}

function getStoredLocale() {
  try {
    return normalizeLocale(window.localStorage.getItem(LANG_STORAGE_KEY));
  } catch (err) {
    console.warn("localStorage read failed:", err);
    return "";
  }
}

export function getLocale() {
  return currentLocale;
}

export function detectInitialLocale(serverLocale) {
  const stored = getStoredLocale();
  const fromServer = normalizeLocale(serverLocale);
  const fromNav = normalizeLocale(
    (typeof navigator !== "undefined" && (navigator.language || (navigator.languages && navigator.languages[0]))) || ""
  );
  currentLocale = stored || fromServer || fromNav || "en";
  applyStaticTranslations();
  return currentLocale;
}

export function setLocale(lang) {
  currentLocale = normalizeLocale(lang) || "en";
  try {
    window.localStorage.setItem(LANG_STORAGE_KEY, currentLocale);
  } catch (err) {
    console.warn("localStorage write failed:", err);
  }
  applyStaticTranslations();
  return currentLocale;
}

export function t(key, params) {
  const table = MESSAGES[currentLocale] || MESSAGES.en;
  let template = table[key] !== undefined ? table[key] : MESSAGES.en[key];
  if (template === undefined) {
    return key;
  }
  if (params && typeof params === "object") {
    template = template.replace(/\{(\w+)\}/g, (match, name) =>
      params[name] !== undefined && params[name] !== null ? String(params[name]) : match
    );
  }
  return template;
}

export function localizeStatusCode(statusCode, fallbackLabel) {
  const key = `statusCode.${statusCode || "idle"}`;
  const table = MESSAGES[currentLocale] || MESSAGES.en;
  if (table[key] !== undefined) {
    return table[key];
  }
  return fallbackLabel || statusCode || "-";
}

export function localizeLogFileLabel(filename, fallbackLabel) {
  const key = `logFile.${filename || ""}`;
  const table = MESSAGES[currentLocale] || MESSAGES.en;
  if (table[key] !== undefined) {
    return table[key];
  }
  return fallbackLabel || filename || "-";
}

export function applyStaticTranslations() {
  if (typeof document === "undefined") {
    return;
  }
  document.documentElement.lang = currentLocale === "zh" ? "zh-CN" : "en";
  document.title = t("app.title");

  for (const el of document.querySelectorAll("[data-i18n]")) {
    const key = el.dataset.i18n;
    if (key) {
      el.textContent = t(key);
    }
  }
  for (const el of document.querySelectorAll("[data-i18n-aria]")) {
    const key = el.dataset.i18nAria;
    if (key) {
      el.setAttribute("aria-label", t(key));
    }
  }
  for (const el of document.querySelectorAll("[data-i18n-placeholder]")) {
    const key = el.dataset.i18nPlaceholder;
    if (key) {
      el.setAttribute("placeholder", t(key));
    }
  }

  const langBtn = document.getElementById("btn-lang");
  if (langBtn) {
    langBtn.textContent = t("lang.toggle");
    langBtn.setAttribute("aria-label", t("lang.toggleAria"));
  }
}

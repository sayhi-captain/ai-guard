# AI Local Guard (v3.1) — 仓库 AGENTS 地图

> 仅作项目导航索引（≤ 120 行），详细规则见 [rules/AGENTS-SYSTEM-PROMPT.md](rules/AGENTS-SYSTEM-PROMPT.md)。

## 1. 技术栈与目录结构
- **运行基座**: Python 3.7+（标准库零第三方依赖）+ Bash 3.2+（兼容 macOS/Linux）+ Git Hooks (`core.hooksPath`)
- **核心引擎**: `guard_lib/core/`（扫描器、多语言栈探测 `stack_detector`、分词屏蔽、Git 适配、环境诊断 `doctor`、结构化审计与分析）
- **三层规则分包**:
  - `guard_lib/packs/core/`（全语言核心: AI 代码质量 `AI-HYGIENE-001~008` + 通用静态安全 `SECURITY-001`）
  - `guard_lib/packs/languages/java/`（Java 语言专项包 `java`: Java 8 语法/中间件 `LEGACY-*` + Java 安全 `SECURITY-002~003`，预留多语言扩展位）
  - `guard_lib/packs/team/`（团队独有: 阿里云 ONS + `LSN-001~012` 线上事故防线）
- **治具与审查**: `guard_lib/hygiene/`（文档巡检、测试瘦身/防删测试、重复工具、UI 样式、Diff 审查与轻重轨、冻结路径、验证熔断、分支/进程台账、工作区卫生、发版门禁）
- **提问习惯归集**: `guard_lib/prompts/`（Antigravity + Codex 用户提问离线同步、脱敏、90 天保留与习惯分析包）
- **本机治理驾驶舱**: `guard_lib/ui_server/` + `ui/`（纯 stdlib 本地回环 HTTP 服务 + 零构建原生 ESM 前端，Token + Host/Origin 鉴权）
- **可执行入口 (`bin/`)**: `ai-guard` · `guard-agent-hook` · `agent-verify` · `guard-hygiene` · `guard-audit` · `guard-prompts` · `guard-review` · `guard-release` · `guard-ledger` · `guard-ui`
- **全局垫片**: `hooks/`（11 个 Git hook 垫片，支持 worktree 与链式调用仓库本地 hook）

## 2. 开发与验证入口
- **全量自检套件**: `./tests/run-tests.sh`（改动规则、引擎或 Hook 后必须全量跑通）
- **环境诊断**: `./bin/ai-guard doctor`
- **仓库体检**: `./bin/guard-hygiene all --dir .`
- **安装 / 激活 AI Agent 护栏**: `./install.sh --setup-agents --verify-gate error`

## 3. 修改红线
- 严禁降低 `LESSON-003-009-LOCK-BAN` 与 `LEGACY-015-TX-ISOLATION` 的不可抑制约束。
- 严禁在非 TTY 环境下允许 `SKIP_GUARD=1` 逃逸；Antigravity Hook 必须保持 stdout 仅输出合法 JSON 且 Safe Mode 兜底放行。
- 新增或修改任何规则后，必须在 `tests/run-tests.sh` 中同时补充反例拦截与正例放行测试，并同步更新 `rules/lessons-lint-mapping.md`。

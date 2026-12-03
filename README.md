# AI Local Guard (全语言本地 AI Agent 治理与质量防御套件) v3.1

> 面向全语言 AI 编程的本地治理基座，采用「**全语言核心 (`core`)** + **可插拔语言包 (`languages/java` 等)** + **团队事故防线 (`team`: LSN-001 ~ LSN-012)**」三层解耦架构，结合全流程工程治具，打造“方案调研交叉评审 → 编辑期实时纠偏 → 多语言分层验证凭证 → 独立 Diff 审查与置信度止损 → 仓库/样式熵增体检 → ≥2 次踩坑固化 → 发版硬门禁与安全模式 → CI 兜底”的本机与流水线闭环。

---

## 一、 三层解耦架构：`core` / `languages/*` / `team`

```text
ai-guard/
├── guard_lib/
│   ├── core/                         # 公共核心引擎 (扫描器/多语言栈探测/分词屏蔽/Git适配/环境诊断/审计分析)
│   ├── cli/                          # ai-guard 主命令行实现
│   ├── packs/
│   │   ├── core/                     # 【全语言核心 scope=core】AI代码质量(AI-HYGIENE-001~008) + 通用安全(SECURITY-001)
│   │   ├── languages/
│   │   │   └── java/                 # 【语言专项 scope=language】Java 8 遗留栈(LEGACY-*) + Java 安全(SECURITY-002~003)
│   │   └── team/                     # 【团队独有 scope=team】阿里云ONS + LSN-001~012 生产事故红线
│   ├── hygiene/                      # 工程治具 (文档/测试/重复代码/UI样式/Diff审查/发版门禁/台账)
│   ├── agent_hook/                   # 多端 Agent 编辑期实时拦截 (Antigravity / Claude Code / Codex)
│   ├── prompts/                      # 用户提问离线归集与习惯规则挖掘
│   └── ui_server/                    # 本机治理驾驶舱后端 (纯 stdlib ThreadingHTTPServer + Token 鉴权)
├── ui/                               # 本机治理驾驶舱前端 (零构建原生 ESM + CSS Design Tokens)
├── bin/
│   ├── ai-guard                      # 核心扫描 & doctor 诊断 & CI 门禁 CLI
│   ├── guard-agent-hook              # 编辑期实时拦截 (兼容 Antigravity / Claude Code / Codex)
│   ├── guard-hygiene                 # 仓库健康体检 (docs / tests / dup-utils / styles / churn / workspace / init-repo)
│   ├── agent-verify                  # 多语言分层验证 (Java/Maven, Python, Node/TS, Go, Rust + 凭证/熔断/防删测)
│   ├── guard-review                  # Diff 独立审查(含轻重轨/防删测) & 交叉评审/Bug止损包 (diff / tests / packet)
│   ├── guard-release                 # 程序化发版门禁(含分支基线) & 回滚快照 (check / snapshot / rollback-plan)
│   ├── guard-ledger                  # 分支台账 / 冻结路径 / 本地测试进程台账 / 验证熔断管理 (branch / freeze / proc / breaker)
│   ├── guard-audit                   # 巡检、踩坑生命周期沉淀与按需检索 (--record-lesson / --search / --supersede / --check-stale)
│   ├── guard-prompts                 # Antigravity + Codex 用户提问离线归集与习惯规则挖掘
│   └── guard-ui                      # 启动本机治理驾驶舱 Web 控制台 (仅监听 127.0.0.1)
├── hooks/                            # 全局 core.hooksPath 11 个垫片 (含 pre-push 凭证与发版门禁联动)
├── rules/                            # 规范手册 (core/ + languages/java/ + team/)
├── integrations/                     # Antigravity / Claude Code / Codex Hook 接入模板
└── tests/                            # 回归测试套件、单元测试与正反例样本库
```

- 仅启用全语言核心规则（适用于 Python/TS/Go/Rust 等任意语言仓库）：`ai-guard --packs core --dir /path/to/repo`（或 `AI_GUARD_PACKS=core`）；
- 启用公共规则（`core` + `java`，兼容别名 `common`）：`ai-guard --packs common --dir /path/to/repo`；
- 查看所有分包与规则归属：`ai-guard --list-packs`。

---

## 二、 核心能力清单

1. **三层规则包体系 (`core` / `java` / `team` + `local`)**
   - **`core`（全语言通用）**：`AI-HYGIENE-001~008`（无断言/恒等单测、冗余 `fallback` 与空 `catch`、硬编码内网 IP/环境 URL、新增依赖与 `GPL/AGPL` 协议提醒、防假绿、注释代码块、副本变体类/方法、空壳占位实现）+ `SECURITY-001-HARDCODED-SECRET`（多语言明文密钥/私钥检测）。
   - **`java`（Java 语言专项）**：`LEGACY-001~012`、`LEGACY-014~019`（Java 8、`javax.*`、JUnit 4、Dubbo 2.7.3、MyBatis/MP、Redis TTL/禁 `keys`、线程安全时间、事务极简、Apollo `@Value` 字段刷新）+ `SECURITY-002~003`（不安全反序列化/Fastjson AutoType、SpEL 注入）。
   - **`team`（团队独有）**：`LEGACY-013-ROCKETMQ-CLIENT-MIX` + `LESSON-001` ~ `LESSON-012`。
   - **`local`（仓库本地声明式）**：`<repo>/.ai-guard/packs/*.json`。
2. **多端编辑期实时拦截 (`guard-agent-hook`)**
   - 自动识别 **Antigravity** (`PreToolUse`/`PostToolUse`/`PreInvocation` JSON 协议) 与 **Claude Code / Codex** (`exit 2` 协议)；
   - 硬阻断 `SKIP_GUARD=1`、`git commit --no-verify/-n`、`nano build -u`、`ossutil cp`、篡改 `hooks/`/`bin/`、通配 `.guardignore` 及无范围全量 `mvn test` / `gradle test`；
   - 文件写入后即时扫描 `ERROR` 并立即反馈/注入上下文督促 AI 就地修复。
3. **独立 Diff 审查与多模型交叉评审 (`guard-review`)**
   - `guard-review diff`：增量扫描变动行、比对既有 `*Util`/`*Helper` 防重复造轮子、检测删改文件引发的文档过期引用；
   - `guard-review packet --mode plan|code|bug-triage`：一键生成对抗式交叉评审包或 **Bug 置信度止损包**（`≥90%` 精准修、`70~89%` 先复现、`<70%` 果断止损变通）。
4. **多语言分层验证与发版硬门禁 (`agent-verify` & `guard-release`)**
   - `agent-verify --changed-tests`（自动识别 Java/Maven、Node/TS、Python、Go、Rust；Java/Maven 严格锁定 JDK 8，非 Java 仓库自适应运行对应工具链）：同时签发索引树与工作区树哈希至 `.git/.ai_guard_verified`；
   - `hooks/pre-push` 联动 `ai-guard.verifyGate`（`warn|error|off`，纯 `release/*` 合并推送智能免误杀）及 `.ai-guard-release.json` 发版门禁；
   - `guard-release check / snapshot / rollback-plan`：校验工作区洁净、测试凭证、版本号同步递增与安全模式标记，并保留最近 10 份配置快照。
5. **仓库/样式熵增体检 (`guard-hygiene`) 与踩坑沉淀 (`guard-audit`)**
   - `guard-hygiene`：文档断链/过期/`AGENTS.md` 超限 (>120 行)/方案堆积、测试瘦身、多语言重复工具索引、UI 硬编码色值/内联样式巡检，及 `init-repo` 一键生成精简 `AGENTS.md` 地图；
   - `guard-audit`：剥离 `release/` 合并带入噪声准确评估误报率，支持 `--record-lesson`（≥2 次自动提醒）与 `--promote-lesson` 一键输出规范条目与静态规则骨架。

---

## 三、 常用命令速查

| 操作 | 命令 | 说明 |
| :--- | :--- | :--- |
| **一键安装并激活全部 Agent 护栏** | `./install.sh --setup-agents --verify-gate error` | 配置 Git 垫片、Antigravity/Claude/Codex Hooks 与强验证门禁 |
| **环境健康诊断** | `ai-guard doctor` | 诊断 CLI、分包、Git 垫片与三大 Agent Hook 接入状态 |
| **多语言分层局部测试** | `agent-verify --changed-tests` | 自动适配技术栈（Java 锁定 JDK 8）并只跑关联单测，签发双树哈希凭证 |
| **Diff 独立审查 / 收敛复审 / 评审与 PR 包** | `guard-review diff --profile auto --track-round` / `guard-review diff --incremental` / `guard-review packet --mode pr-summary` / `guard-review reset` | 轻重轨分层(`Important/Nit/Pre-existing`)、读取仓库 `REVIEW.md`、防审修死循环(3 轮收敛+增量复审)、两阶段反证审查包与 PR 三问摘要 |
| **仓库体检 / 工作区卫生 / Churn 热点** | `guard-hygiene all --dir .` / `guard-hygiene init-repo --with-review-md --dir .` / `guard-hygiene docs --sync` / `guard-hygiene churn --days 30` | 巡检文档/单测/重复代码/样式、生成 `AGENTS.md`/`REVIEW.md`、清理冗余 Worktree 与临时产物、定位返工热点 |
| **分支/冻结/进程/熔断台账** | `guard-ledger branch list` / `guard-ledger freeze add` / `guard-ledger proc check` / `guard-ledger breaker status` | 登记分支意图与母分支基线(LSN-008)、冻结黑盒测试与已上线迁移脚本、防测老进程与自动熔断 |
| **CI / MR 流水线兜底 (SARIF)** | `ai-guard ci --base origin/main --format sarif` | 在 MR/PR 流水线中对 Diff 范围执行兜底拦截并输出 SARIF 2.1.0 |
| **发版门禁与回滚预案** | `guard-release check` / `snapshot` / `rollback-plan` | 程序化拦阻未验证/未升版/错基线发布，留存配置快照 |
| **踩坑沉淀 / 事故 Eval 评测 / 噪声反馈** | `guard-audit --record-lesson TAG "摘要"` / `guard-audit --eval --strict` / `guard-audit --record-feedback RULE fixed` / `guard-audit --search 关键词` | 事故/干净样本回归评测、人工处置噪声统计、踩坑生命周期检索与规则一键固化 |
| **用户习惯归集与规则挖掘** | `guard-prompts sync` / `stats` / `packet` | 离线归集 Antigravity+Codex 用户提问(90天)并导出习惯规则分析包 |
| **本机治理驾驶舱 (Web UI)** | `guard-ui` (`--port 17890 --no-open`) | 启动零依赖原生 ESM 控制台：查看多 Agent 护栏、审计矩阵与踩坑沉淀 |
| **全量回归测试** | `./tests/run-tests.sh` | 运行完整自动化测试套件 |

# Java AI Local Guard (本地 AI Agent 治理与质量防御套件) v3.1

> 结合 **Java 8 遗留技术栈防线**、**团队生产事故防线 (LSN-001 ~ LSN-012)** 与 **《AI 长期复杂项目开发实战指南》全流程工程治具**，打造“方案调研交叉评审 → 编辑期实时纠偏 → 分层测试凭证 → 独立 Diff 审查与置信度止损 → 仓库/样式熵增体检 → ≥2 次踩坑固化 → 发版硬门禁与安全模式 → CI 兜底”的本机与流水线闭环。

---

## 一、 分包架构：严格区分「公共 (`common`)」与「团队独有 (`team`)」

```text
java-ai-guard/
├── guard_lib/
│   ├── core/                         # 公共核心引擎 (分词屏蔽/Git适配/环境诊断/审计与分析/扫描器)
│   ├── packs/
│   │   ├── common/                   # 【公共包 scope=public】Java8兼容 + AI代码质量(AI-HYGIENE-001~007)
│   │   └── team/                     # 【团队独有 scope=team】阿里云ONS + LSN-001~012生产事故红线
│   ├── hygiene/                      # 工程治具 (文档/测试/Java+TS重复Util/UI样式/Diff审查/发版门禁)
│   └── ui_server/                    # 本机治理驾驶舱后端 (纯 stdlib ThreadingHTTPServer + Token 鉴权)
├── ui/                               # 本机治理驾驶舱前端 (零构建原生 ESM + CSS Design Tokens)
├── bin/
│   ├── java-guard                    # 核心扫描 & doctor 诊断 CLI
│   ├── guard-agent-hook              # 编辑期实时拦截 (兼容 Antigravity / Claude Code / Codex)
│   ├── guard-hygiene                 # 仓库健康体检 (docs / tests / dup-utils / styles / init-repo)
│   ├── agent-verify                  # 分层局部验证 (--changed-tests / --since / --full-verify + 凭证)
│   ├── guard-review                  # Diff 独立审查 & 交叉评审/Bug止损数据包 (diff / packet)
│   ├── guard-release                 # 程序化发版门禁 & 回滚快照 (check / snapshot / rollback-plan)
│   ├── guard-audit                   # 巡检与 >=2 次踩坑沉淀 CLI (--record-lesson / --promote-lesson)
│   ├── guard-prompts                 # Antigravity + Codex 用户提问离线归集与习惯规则挖掘
│   └── guard-ui                      # 启动本机治理驾驶舱 Web 控制台 (仅监听 127.0.0.1)
├── hooks/                            # 全局 core.hooksPath 11 个垫片 (含 pre-push 凭证与发版门禁联动)
├── rules/                            # 规范手册、方案/Review模板、发版与安全模式指南
├── integrations/                     # Antigravity / Claude Code / Codex Hook 接入模板
└── tests/                            # 回归测试套件与正反例样本库
```

- 仅对公共 Java 8 仓库启用公共规则：`java-guard --packs common --dir /path/to/repo`（或 `JAVA_GUARD_PACKS=common`）；
- 查看所有分包与规则归属：`java-guard --list-packs`。

---

## 二、 核心能力清单

1. **规则包体系 (`common` vs `team`)**
   - **`common`**：`LEGACY-001~012`、`LEGACY-014~019`（Java 8、`javax.*`、JUnit 4、Dubbo 2.7.3、MyBatis/MP、Redis TTL/禁 `keys`、线程安全时间、事务极简、Apollo `@Value` 字段刷新）+ `AI-HYGIENE-001~007`（无断言/恒等单测、冗余 `fallback` 与空 `catch`、Java/TS 硬编码内网 IP/环境 URL、新增依赖与 `GPL/AGPL` 协议提醒、防假绿、注释代码块、副本变体类/方法）。
   - **`team`**：`LEGACY-013-ROCKETMQ-CLIENT-MIX` + `LESSON-001` ~ `LESSON-012`。
2. **多端编辑期实时拦截 (`guard-agent-hook`)**
   - 自动识别 **Antigravity** (`PreToolUse`/`PostToolUse`/`PreInvocation` JSON 协议) 与 **Claude Code / Codex** (`exit 2` 协议)；
   - 硬阻断 `SKIP_GUARD=1`、`git commit --no-verify/-n`、`nano build -u`、`ossutil cp`、篡改 `hooks/`/`bin/`、通配 `.guardignore` 及无范围全量 `mvn test` / `gradle test`；
   - 文件写入后即时扫描 `ERROR` 并立即反馈/注入上下文督促 AI 就地修复。
3. **独立 Diff 审查与多模型交叉评审 (`guard-review`)**
   - `guard-review diff`：增量扫描变动行、比对既有 `*Util`/`*Helper` 防重复造轮子、检测删改文件引发的文档过期引用；
   - `guard-review packet --mode plan|code|bug-triage`：一键生成对抗式交叉评审包或 **Bug 置信度止损包**（`≥90%` 精准修、`70~89%` 先复现、`<70%` 果断止损变通）。
4. **分层验证与发版硬门禁 (`agent-verify` & `guard-release`)**
   - `agent-verify --changed-tests`（支持 `--since <ref>` 与提交后自动回退扫描）：同时签发索引树与工作区树哈希至 `.git/.java_guard_verified`；
   - `hooks/pre-push` 联动 `java-guard.verifyGate`（`warn|error|off`，纯 `release/*` 合并推送智能免误杀）及 `.java-guard-release.json` 发版门禁；
   - `guard-release check / snapshot / rollback-plan`：校验工作区洁净、测试凭证、版本号同步递增与安全模式标记，并保留最近 10 份配置快照。
5. **仓库/样式熵增体检 (`guard-hygiene`) 与踩坑沉淀 (`guard-audit`)**
   - `guard-hygiene`：文档断链/过期/`AGENTS.md` 超限 (>120 行)/方案堆积、测试瘦身、Java+TS 重复工具索引、UI 硬编码色值/内联样式巡检，及 `init-repo` 一键生成精简 `AGENTS.md` 地图；
   - `guard-audit`：剥离 `release/` 合并带入噪声准确评估误报率，支持 `--record-lesson`（≥2 次自动提醒）与 `--promote-lesson` 一键输出规范条目与静态规则骨架。

---

## 三、 常用命令速查

| 操作 | 命令 | 说明 |
| :--- | :--- | :--- |
| **一键安装并激活全部 Agent 护栏** | `./install.sh --setup-agents --verify-gate error` | 配置 Git 垫片、Antigravity/Claude/Codex Hooks 与强验证门禁 |
| **环境健康诊断** | `java-guard doctor` | 诊断 CLI、分包、Git 垫片与三大 Agent Hook 接入状态 |
| **分层局部测试** | `agent-verify --changed-tests` | 锁定 JDK 8 并只跑关联单测，通过后签发双树哈希凭证 |
| **Diff 独立审查 / 评审包 / 特征测试包** | `guard-review diff` / `guard-review packet --mode bug-triage` / `--mode characterize` | 检查重复方法、上游调用方、文档影响与核心链路，或生成评审/特征测试包 |
| **仓库体检 / 规则文档同步 / Churn 热点** | `guard-hygiene all --dir .` / `guard-hygiene docs --sync` / `guard-hygiene churn --days 30` | 巡检文档/单测/内容重复/UI 样式、同步代码规则表或定位高频返工热点 |
| **CI / MR 流水线兜底 (SARIF)** | `java-guard ci --base origin/main --format sarif` | 在 MR/PR 流水线中对 Diff 范围执行兜底拦截并输出 SARIF 2.1.0 |
| **发版门禁与回滚预案** | `guard-release check` / `snapshot` / `rollback-plan` | 程序化拦阻未验证/未升版发布，留存配置快照 |
| **踩坑记录与规则一键固化** | `guard-audit --record-lesson TAG "摘要"` / `--promote-lesson TAG` | ≥2 次触发沉淀提醒并生成规则骨架 |
| **用户习惯归集与规则挖掘** | `guard-prompts sync` / `stats` / `packet` | 离线归集 Antigravity+Codex 用户提问(90天)并导出习惯规则分析包 |
| **本机治理驾驶舱 (Web UI)** | `guard-ui` (`--port 17890 --no-open`) | 启动零依赖原生 ESM 控制台：查看多 Agent 护栏、审计矩阵与踩坑沉淀 |
| **全量回归测试** | `./tests/run-tests.sh` | 运行完整自动化测试套件 |

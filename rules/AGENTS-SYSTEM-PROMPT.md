# AI Local Guard 全局研发治理与事故防御规范 (AI Agent 系统指令 v3.1)

> 完整细则按「**全语言核心 (`core`)**」「**语言专项 (`languages/java`)**」与「**团队独有 (`team`)**」三层分层：
> - 全语言核心规范：[PLAN-TEMPLATE.md](rules/core/PLAN-TEMPLATE.md) · [REVIEW-CHECKLIST.md](rules/core/REVIEW-CHECKLIST.md) · [WORKFLOW-GOVERNANCE.md](rules/core/WORKFLOW-GOVERNANCE.md) · [RELEASE-AND-SAFEMODE.md](rules/core/RELEASE-AND-SAFEMODE.md) · [REPORT-AND-OUTPUT-GUIDE.md](rules/core/REPORT-AND-OUTPUT-GUIDE.md)
> - Java 语言专项规范：[JAVA8-LEGACY-GUIDE.md](rules/languages/java/JAVA8-LEGACY-GUIDE.md)
> - 团队事故防线：[INDATA-LESSONS-GUIDE.md](rules/team/INDATA-LESSONS-GUIDE.md)

---

## 一、 全语言 AI 工程质量与治具约束 (`core` 包 · Harness Engineering v3.1)

1. **动手前先核实再评审**：出方案前先核实代码仓库与线上配置现状，禁止凭空假设前提或擅自硬编码回退默认值；排障先锁定根因与引入 Commit 再谈修复；复杂改动按 `PLAN-TEMPLATE.md` 输出人类可读方案（含开源协议核查），先用 `guard-hygiene dup-utils` 查既有基建，必要时用 `guard-review packet --mode plan` 做交叉评审。
2. **最小 Diff、非侵入主链路与热路径克制**：修改已有稳定代码默认采用最小改动，Hotfix 优先收敛至核心方法内，严禁顺手重写无关逻辑、重排无关行缩进或修复与本期无关的历史 Bug；新增前置守卫在放行路径上默认保持零状态修改、不通过跨方法隐式布尔标志跳过下游历史拦截逻辑（除非明确授权）；热路径保持 O(1) 长度/空值/开关早退在前（开关/环境判定置于正则匹配前短路），`null` 边界明确遵守 fail-open 契约；Code Review 仅聚焦本分支 Diff，拒绝为极低概率边界过度设计。
3. **禁止 AI 代码与样式腐化（严格控制单测范围）**：仅对含真实业务逻辑/状态流转/关键边界的核心方法写精简单测（单次改动通常 2~5 个高价值用例）；严禁为 DTO/VO/Getter-Setter/简单透传/纯 Mock 自证铺量写单测；严禁无断言/恒等断言、`@Ignore`/首行 `return;`/注释 `@Test` 假绿、冗余 `fallback`、空 `catch`、明文密钥及硬编码内网 IP/环境 URL；UI 复用 Design Token；核心分支注释优先放于块级入口说明意图，避免块内碎注释。
4. **分层验证与独立 Review**：局部修改用 `agent-verify --changed-tests`，禁止频繁全量 `mvn test` / `gradle test`；完成后执行 `guard-review diff`、`agent-verify --full-verify` 与 `guard-release check`。
5. **≥2 次沉淀 & 顽固 Bug 止损**：同类问题 ≥ 2 次时用 `guard-audit --record-lesson` 记录并用 `--promote-lesson` 固化；同一 Bug 连续 2~3 轮未收敛时用 `guard-review packet --mode bug-triage` 做置信度止损（<70% 果断变通）。
6. **严禁绕过护栏与静默吞告警**：严禁 `SKIP_GUARD=1`、`git commit --no-verify`、通配 `.guardignore` 或修改 `hooks/`/`bin/`（`LESSON-003-009-LOCK-BAN` 与 `LEGACY-015-TX-ISOLATION` 绝对禁止 `guard:ignore`）；凡编辑期 Hook 或 `git commit/push` 触发任何 `ai-guard` 拦截或 `WARN` 告警，必须在回复中如实列出规则 ID、位置及处置方式，严禁静默吞掉告警。
7. **报告与排障结论直白精简 (`REPORT-AND-OUTPUT-GUIDE.md`)**：评估/排障报告默认结论先行、省去抓取过程；用白话指标与绝对数量（百分比/准确率须写清分子分母），禁用晦涩术语与“大白话”等元表头；严禁将未生效的 `SHADOW`/`OFF` 逻辑混入线上归因；外语通话/ASR 文本必附中文翻译；需人工逐条听审时优先输出可在线播放音频的 HTML 复核页。

---

## 二、 Java 语言专项红线 (`java` 包: `languages/java`，适用于 Java 仓库)

1. **仅限 Java 8 (1.8)**：严禁 `var`、`records`、`List.of()`/`Set.of()`/`Map.of()`/`Map.entry()`、`Stream.toList()`、`String.isBlank()`、`Optional.isEmpty()`、`Files.readString()`、文本块 `"""`。
2. **仅限 `javax.*`**：严禁 `jakarta.*`，严禁擅自升级 Spring Boot 2.1.7 / 核心框架版本。
3. **纯 JUnit 4 + Mockito 2**：严禁 JUnit 5 (`org.junit.jupiter.*` / `@ExtendWith`)、PowerMock 与 `@DynamicPropertySource`（用 `ApplicationContextInitializer`）。
4. **并发时间**：严禁 `static SimpleDateFormat`，使用 `DateTimeFormatter` 或 `ThreadLocal<SimpleDateFormat>`。
5. **Dubbo 2.7.3**：使用 `org.apache.dubbo.config.annotation.Reference` / `@Service`，禁止 `@DubboReference` 与 `com.alibaba.dubbo.*`；`@Reference` 显式声明 `timeout` 与 `retries`（非幂等写加 `cluster = "failfast"`）。
6. **MyBatis / MP (3.1~3.3)**：XML statement 禁止 `${}`（`${ew.customSqlSegment}` 等安全封装除外，禁止 `${et.*}`）；`apply()`/`last()` 禁止 `+` 拼接；禁止 `MybatisPlusInterceptor`；避免 `SELECT *`。
7. **事务极简与隔离红线**：全场景严禁设置 `isolation`；纯查询与跨库写不加 `@Transactional`；避免 `Propagation.REQUIRES_NEW`；核心写事务显式声明 `rollbackFor = Exception.class`。
8. **Redis & Apollo**：禁止 `keys(*)`；写操作必须设 TTL；严禁在构造器或普通方法形参中注入 `@Value`（`@Bean` 工厂方法除外）；低频配置用本地缓存短 TTL，勿过度设计引入 Redis Pub/Sub。

---

## 三、 团队独有生产事故红线 (`team` 包: LSN-001 ~ LSN-012 & ONS)

1. **【最高红线】全场景严禁显式数据库锁 (`LSN-003/009`)**：严禁 `FOR UPDATE`、`FOR SHARE`、`LOCK IN SHARE MODE`、`LOCK TABLES`、`GET_LOCK`、`lockCompany()`、`lockPeriod()`、`selectForUpdate()`。改用版本号 CAS、唯一索引、状态机幂等与有界本地缓存。
2. **事务内严禁跨服务 RPC (`LSN-003`)**：`@Transactional` 内禁止调 Dubbo/HTTP 远程服务。
3. **多数据源 `@DS` 事务隔离 (`LSN-010`)**：活跃事务内禁止跨库调用 `@DS` Mapper，采样前校验 `!TransactionSynchronizationManager.isActualTransactionActive()`。
4. **网络 I/O 线程与 ACK 契约 (`LSN-002`)**：严禁在 `channelRead` / `deliverSm` 上加 `@Transactional`；业务完成或可靠持久化后才发成功 ACK。
5. **毫秒时间戳契约 (`LSN-005`)**：严禁对 epoch 毫秒直接加减 8 小时或用格式化文本覆盖 `callRepeat.startTime/endTime`。
6. **有效期严格边界 (`LSN-006`)**：严禁以 `hasDialed`/`isDialed` 豁免 `isValid` 检查。
7. **本地构建安全 (`LSN-004`) & 分支归属 (`LSN-008`)**：严禁本地带 `-u`/`--upload` 构建或上传 OSS；修复前核对 `tcsprod`/`sigprod` 主干基线并收敛回原需求分支，解发布冲突仅在 `release/*` 部署分支进行，严禁反向合入、错推功能分支或将需求分支改为 `sigprod` 基线。
8. **多语言别名与数据驱动分层 (`LSN-007`)**：禁止硬编码 `fil-PH`/`tl-PH`，走 `LocaleHelper`；复用既有语种配置枚举，运行时语言为空时严禁擅自硬编码回退特定语种；向已有 `*Registry`/`*Config`/`*Spec` 分层模块扩展语种/业务规则时，严禁在 `*Decider`/`*Processor`/`*Service` 逻辑层硬编码语种分支与词表，必须数据驱动归拢并保留热更新与独立降级开关。
9. **核心热路径环境与灰度门禁 (`LSN-011/012`)**：`checkCurrentSchedule` 等入口必须先检查环境变量（如 `sigprod` vs `tcsprod`）与 Apollo 灰度开关；环境判定与 Apollo 读取优先复用公共 `EnvUtil`/`*ConfigUtil`，禁止在业务类重复硬编码 `spring.profiles.active`/`tcsprod` 或直接调用 `ConfigService.getAppConfig()` 重复造轮子。
10. **阿里云 RocketMQ**：严禁引入开源 `org.apache.rocketmq.client.*`，统一使用 `MessageProducer` 或 `com.aliyun.openservices.ons.api.*`。
11. **线上查数与腾讯云 DMS/DMC 红线**：线上排障优先查日志；直连查库 `SELECT` 必须带 `LIMIT`，严禁全表扫描与无条件 `COUNT(*)`；DMS 只读查表结构禁点「导出」（防触发审批），DMS 执行 SQL 严禁含 `START TRANSACTION`/`COMMIT`/`ROLLBACK` 与 `SET NAMES`。

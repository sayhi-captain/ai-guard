# 线上事故教训与 Lint 自动化规则映射对照表 (v3.1 分包版)

> 本表按规则包严格区分 **团队独有 (`team`)**、**Java 语言专项 (`java`)** 与 **全语言核心 (`core`)**，覆盖静态阻断 (`ERROR`)、规范告警 (`WARN`) 与仓库体检巡检。

---

<!-- GENERATED:rule-table -->
### 一、 团队独有生产事故规则 (`team` 包: `guard_lib/packs/team/`)

| 事故编号 | 核心原因与历史表现 | 规则码 | 级别 | 生命周期 | 建议替换的架构与正确修复内容 |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **LSN-001** | 已发布 SOP 修改时间后，新增的 `updateDraft` 触发状态校验拒绝发布 | `LESSON-001-DRAFT-PUBLISH` | **ERROR** | `error` | 显式时间修改随原 publish 请求传入 `scheduleInput` 一次处理，禁止函数体内逆向调草稿 |
| **LSN-002** | SMPP 回执在 Netty I/O 线程同步执行事务导致阻塞死锁 | `LESSON-002-NETTY-BLOCKING` | **ERROR** | `frozen` | 交给共享有界业务执行器；处理成功或可靠持久化交接后再回成功 ACK |
| **LSN-003 / LSN-009** | 开户事务锁 company 行后同步调 Dubbo 超时雪崩；高频归账争抢数据库锁 | `LESSON-003-009-LOCK-BAN` | **ERROR** | `frozen` | 全场景禁用显式锁；读路径建有界本地缓存，写路径用版本 CAS / 唯一约束 / 异步消息 |
| **LSN-003** | 事务内同步调用 Dubbo/HTTP 远程服务导致连接池耗尽与超时雪崩 | `LESSON-003-TX-RPC` | **WARN** | `warn` | 将跨服务 RPC 移出本地事务，事务提交后再异步通知下游 |
| **LSN-004** | 本地自测误带 `-u`/`--upload` 触发远端静态资源上传 | `LESSON-004-BUILD-UPLOAD` | **ERROR** | `error` | 本地自测仅用纯本地入口，上传隔离到授权流水线 |
| **LSN-005** | 回调将日期字符串写回或加减 8 小时破坏 epoch 毫秒契约 | `LESSON-005-TIMEZONE-OVERWRITE` | **ERROR** | `error` | 保持 `callRepeat.startTime/endTime` 毫秒数字契约，文本按 `timeMeta.zoneId` 解析一次 |
| **LSN-006** | 以 `hasDialed` 豁免有效期校验导致过期实例被重拨 | `LESSON-006-STATE-GUARD` | **ERROR** | `error` | 首拨和重拨统一走严格 `isAfter` 边界校验 |
| **LSN-007** | 全局意图复用地区多语合同且 `fil-PH`/`tl-PH` 异构冲突、逻辑层硬编码语种分支与词表 | `LESSON-007-LOCALE-GUARD` | **WARN** | `warn` | 复用当前环境已启用 ASR/配置语种枚举，走 `LocaleHelper` 别名映射；语种特化词表与阈值归拢到 `*Registry`/`*Config`/`*Spec` 并接入热更新 |
| **LSN-008** | 旁路分支或错将 `release/*` 冲突反向合入/推送到功能分支导致漏发或污染 | `LESSON-008-BRANCH-GUARD` | **WARN** | `warn` | 核对 `tcsprod`/`sigprod` 基线并收敛回原需求分支；解发布冲突仅在 `release/*` 部署分支进行 |
| **LSN-010** | 事务内串行跨库调用 `@DS` Mapper 导致连接污染报表不存在 | `LESSON-010-DS-TX-POLLUTION` | **ERROR** | `error` | 采样前校验 `!TransactionSynchronizationManager.isActualTransactionActive()`，活跃事务内跳过 |
| **LSN-011** | 核心调度热路径无条件穿透执行多时区排程查询 | `LESSON-011-HOTPATH-GATE` | **ERROR** | `frozen` | 入口前置环境判定 (`sigprod` vs `tcsprod`) 与 Apollo 灰度开关 |
| **LSN-012** | 业务类重复注入 `spring.profiles.active` 硬编码环境常量或直接调用原生 Apollo `ConfigService` 而不复用公共工具类 | `LESSON-012-ENV-UTIL-REUSE` | **WARN** | `warn` | 统一复用项目公共 `EnvUtil` / Apollo 配置工具类，严禁在业务类中多处复制环境判断或原生配置读取代码 |
| **中间件** | 误引入开源版 `org.apache.rocketmq.client.*` | `LEGACY-013-ROCKETMQ-CLIENT-MIX` | **ERROR** | `error` | 统一接入阿里云商业版 `ons-client` 或 `MessageProducer` |

---

### 二、 Java 语言专项规则 (`java` 包: `guard_lib/packs/languages/java/legacy_rules.py`)

| 规则编码 | 级别 | 生命周期 | 拦截对象 | 修复建议 |
| :--- | :---: | :---: | :--- | :--- |
| `LEGACY-001-SYNTAX` | **ERROR** | `frozen` | `var`, `List/Set/Map.of`, `.toList()`, `.isBlank()`, `record`, `"""`, Java 9+ API | 降级为 Java 8 兼容语法与 `StringUtils.isBlank` |
| `LEGACY-002-JAKARTA` | **ERROR** | `frozen` | `import jakarta.*`, `<groupId>jakarta.*` | 替换为 `javax.*` |
| `LEGACY-003-JUNIT5` | **ERROR** | `error` | `org.junit.jupiter.*`, `org.powermock.*`, `junit-jupiter` | 纯 JUnit 4 + Mockito 2 |
| `LEGACY-004-DUBBO` | **ERROR** | `frozen` | `@DubboReference`, `@DubboService` | Dubbo 2.7.3 原生 `@Reference` / `@Service` |
| `LEGACY-005-SQL-INJECTION` | **ERROR** | `frozen` | MyBatis XML statement `${var}`（放行 `${ew.*}` 与 `<sql>`） | 使用 `#{var}` |
| `LEGACY-006-MP-SAFETY` | **ERROR** | `error` | MyBatis-Plus `apply()` / `last()` 字符串 `+` 拼接 | 占位符传参或标准 QueryWrapper |
| `LEGACY-007-REDIS` | **ERROR** | `error` | Redis `keys("*")` 模糊匹配 | 精确 Key 或 `SCAN` |
| `LEGACY-008-DATEFORMAT` | **ERROR** | `error` | `static SimpleDateFormat` | `DateTimeFormatter` 或 `ThreadLocal` |
| `LEGACY-009-TEST-RUNNER` | **ERROR** | `error` | `@ExtendWith(SpringExtension.class)` | `@RunWith(SpringRunner.class)` |
| `LEGACY-010-DYNAMIC-PROPERTY` | **ERROR** | `error` | `@DynamicPropertySource` | `ApplicationContextInitializer` + `TestPropertyValues` |
| `LEGACY-011-MP-INTERCEPTOR` | **ERROR** | `error` | `MybatisPlusInterceptor`, `PaginationInnerInterceptor` | `PaginationInterceptor` |
| `LEGACY-012-DUBBO-ALIBABA-MIX` | **ERROR** | `error` | `import com.alibaba.dubbo.*` | `org.apache.dubbo.*` |
| `LEGACY-014-SELECT-STAR` | **WARN** | `warn` | `SELECT * FROM` | 显式指定查询列名 |
| `LEGACY-015-TX-ISOLATION` | **ERROR** | `frozen` | `@Transactional(isolation = ...)` | 全场景严禁设置隔离级别（不可抑制） |
| `LEGACY-015-TX-ROLLBACK` | **WARN** | `warn` | 滥用 `readOnly=true`、`propagation=`、缺 `rollbackFor` | 精简事务，必须加写事务时显式 `rollbackFor = Exception.class` |
| `LEGACY-016-REDIS-TTL` | **WARN** | `warn` | `opsForValue().set(k, v)` / `jedis.set(k, v)` 缺 TTL | 显式设置过期时间 |
| `LEGACY-017-DUBBO-TIMEOUT` | **WARN** | `warn` | `@Reference` 缺少 `timeout` / `retries` | 显式声明超时与重试次数 |
| `LEGACY-018-APOLLO-CONFIG` | **ERROR** | `error` | 构造器/方法形参 `@Value` 注入（`@Bean` 除外） | 改用成员变量字段 `@Value` |
| `LEGACY-019-PUBSUB-OVERENGINEER` | **WARN** | `warn` | 低频配置引入 `RedisMessageListenerContainer` / Redis `MessageListener` | 本地缓存短 TTL (1~5 分钟) 自然失效 |

---

### 三、 全语言 AI 代码腐化与质量治具规则 (`core` 包: `guard_lib/packs/core/ai_hygiene_rules.py`)

| 规则编码 | 级别 | 生命周期 | 拦截对象 | 修复建议 |
| :--- | :---: | :---: | :--- | :--- |
| `AI-HYGIENE-001-TRIVIAL-TEST` | **WARN** | `warn` | 无断言、恒等断言、POJO Getter/Setter/DTO、纯 Mock 自证、单类超量薄弱单测 | 仅覆盖核心业务逻辑方法，清理机械铺量与无意义单测（核心算法高断言密度测试类免误报） |
| `AI-HYGIENE-002-REDUNDANT-FALLBACK` | **WARN** | `warn` | 空 `catch` 块及单文件 `>= 3` 处 `fallback` 堆积 | 清理废弃旧分支，禁止空 `catch` |
| `AI-HYGIENE-003-HARDCODE-ENV` | **WARN** | `warn` | Java/TS/JS 业务代码中硬编码内网 IP 或环境域名 URL | 收口至 Apollo 或环境配置 |
| `AI-HYGIENE-004-NEW-DEPENDENCY` | **WARN** | `warn` | `pom.xml` / `package.json` 新增依赖（不随 `--strict` 阻断） | 核查是否可复用既有基建与开源协议 |
| `AI-HYGIENE-004-COPYLEFT-LICENSE` | **WARN** | `warn` | 显式 `GPL`/`AGPL`/`LGPL` 协议标识 | 优先选用 MIT / Apache-2.0 替代库 |
| `AI-HYGIENE-005-PROTECT-TESTS` | **WARN** | `warn` | 裸 `@Ignore`/`@Disabled`、`Assume.assumeTrue(false)`、`return;`、注释 `// @Test` | 修复测试本体，严禁制造“假绿” |
| `AI-HYGIENE-006-COMMENTED-CODE` | **WARN** | `experimental` | 连续 ≥3 行疑似被注释掉的代码块（含分号/花括号/控制流语句） | 删除废弃注释代码块（依赖 Git 历史回溯而非保留大段注释代码） |
| `AI-HYGIENE-007-DUPLICATE-VARIANT` | **WARN** | `experimental` | 新增 `*V2`/`*New`/`*Copy`/`*Old`/`*Bak` 副本类或方法且原版仍存在 | 直接在原类/原方法演进或重构替换，禁止平行保留多套副本实现 |
| `AI-HYGIENE-008-STUB-PLACEHOLDER` | **WARN** | `experimental` | 非测试代码中的 `not implemented` 异常空壳或 `TODO implement` / `placeholder` 占位注释 | 补齐真实实现，分期交付范围在方案中显式列出并移除占位代码 |

---

### 四、 高置信度静态安全审查规则 (`core` + `java` 包: `security_rules.py`)

| 规则编码 | 归属包 | 级别 | 生命周期 | 拦截对象 | 修复建议 |
| :--- | :---: | :---: | :---: | :--- | :--- |
| `SECURITY-001-HARDCODED-SECRET` | `core` | **ERROR** | `error` | 业务代码/配置中硬编码云 AK/SK、API Token、私钥内容或明文密钥字面量 | 移除明文凭据并轮换，统一通过 Apollo 加密配置 / KMS / 环境变量注入 |
| `SECURITY-002-UNSAFE-DESERIALIZATION` | `java` | **WARN** | `warn` | 非测试 Java 代码使用 `ObjectInputStream` / `XMLDecoder` 或开启 Fastjson 全局 `setAutoTypeSupport(true)` | 改用显式类型 JSON 反序列化，禁止开启全局 autoType |
| `SECURITY-003-SPEL-INJECTION` | `java` | **WARN** | `warn` | `SpelExpressionParser` / `parseExpression` 搭配 `StandardEvaluationContext` 存在表达式注入风险 | 替换为 `SimpleEvaluationContext.forReadOnlyDataBinding()` 并禁止拼接不可信输入 |

---

### 五、 编辑期 & 提交前架构与热路径设计信号 (`guard_lib/hygiene/design_signals.py`)

> 仅针对 Diff 新增/修改行生效（`severity=WARN`，`strict_upgrade=False`，支持 `// guard:ignore <SIGNAL_ID> <原因>`），自动接入 `guard-agent-hook PostToolUse`、`ai-guard --staged` 与 `guard-review diff/packet`。

| 信号编码 | 级别 | 检测对象 | 修复建议 |
| :--- | :---: | :--- | :--- |
| `DESIGN-001-LAYER-LEAK` | **WARN** | 逻辑类（非 `*Registry`/`*Config`/`*Spec`/`*Helper`/`*Test`）新增 BCP-47 语种分支或硬编码多语词表/阈值常量 | 数据下沉至同包 `*Registry`/`*Config`/`*Spec` 并支持热更新与独立降级 |
| `DESIGN-002-LEGACY-BYPASS` | **WARN** | Diff 将既有方法调用包裹进新增 `if (...)` 旁路块，或在既有大型类中新增 `private boolean last*/*Authoritative/*Handled` 跨方法隐式标志 | 放行路径保持历史主链路零改动、零状态污染；决策通过显式返回值传递 |
| `DESIGN-003-HOTPATH-COST` | **WARN** | 同一文件重复 `Normalizer.normalize(...)`、将重计算提到廉价 `TOO_LONG`/长度早退之前，或将正则/Key匹配放在廉价环境/开关短路判定之前 | 保持 O(1) 长度/空值/开关早退在前（如 `isSigEnabled() && isTargetKey(k)`），命中分支后按需延迟计算并复用规范化结果 |
| `DESIGN-004-NULL-FAILOPEN` | **WARN** | `*Decider`/`*Guard`/`*Filter`/`*Processor`/`*Gate` 中新增 `if (x != null && (<范围>)) { return false; }`（`x == null` 穿透执行） | 若契约要求不确定时 fail-open 放行，改为 `if (x == null || ...)` |
| `DESIGN-005-UNUSED-PRIVATE` | **WARN** | Diff 新增的 `private` 方法在当前文件内无任何调用点（排除框架反射注解与序列化钩子） | 确认是否遗漏接入调用，或删除无引用的私有死代码 |
| `DESIGN-006-INDENT-NOISE` | **WARN** | Diff 中存在 ≥3 行无代码块层级变化的纯缩进/空白噪音改动 | 遵守最小 Diff 原则，还原无关行的缩进/格式化变更以降低人工 Review 风险 |
<!-- /GENERATED -->

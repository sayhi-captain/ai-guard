# 公共技术年代规范：Java 8 + 遗留中间件约束 (`common` 包)

> 适用范围：所有 **Java 8 + Spring Boot 2.1.x (Spring 5.1.x) + Dubbo 2.7.3 + MyBatis / MyBatis-Plus 3.1~3.3 + Redis + Apollo + JUnit 4** 仓库（对应规则包 `guard_lib/packs/languages/java/legacy_rules.py`）。

---

## 1. 语言与依赖年代红线
- **Java 8 基座 (`LEGACY-001-SYNTAX`)**：严禁 `var`、`record`、`"""` 文本块、`List.of`/`Set.of`/`Map.of`/`Map.entry`、`List.copyOf`、Stream `.toList()`、`String.isBlank()`、`String.repeat/strip`、`Optional.isEmpty()`、`Files.readString/writeString`。统一使用 Java 8 标准集合与 `StringUtils.isBlank()`。
- **包名规范 (`LEGACY-002-JAKARTA`)**：Spring Boot 2.x 必须使用 `javax.*`，严禁引入 `jakarta.*`。
- **单元测试 (`LEGACY-003-JUNIT5`, `LEGACY-009-TEST-RUNNER`, `LEGACY-010-DYNAMIC-PROPERTY`)**：纯 JUnit 4 (`@RunWith(SpringRunner.class)` + `org.junit.Test`) + Mockito 2；严禁 JUnit 5、PowerMock 与 `@DynamicPropertySource`（改用 `ApplicationContextInitializer`）。
- **并发时间 (`LEGACY-008-DATEFORMAT`)**：严禁 `static SimpleDateFormat`，统一使用 `DateTimeFormatter` 或 `ThreadLocal<SimpleDateFormat>`。

## 2. 持久层、RPC 与缓存规范
- **Dubbo (`LEGACY-004-DUBBO`, `LEGACY-012-DUBBO-ALIBABA-MIX`, `LEGACY-017-DUBBO-TIMEOUT`)**：统一 `org.apache.dubbo.config.annotation.Reference` / `@Service`（禁用 `@DubboReference` 与 `com.alibaba.dubbo.*`），显式声明 `timeout` 与 `retries`（非幂等写操作加 `cluster = "failfast"`）。
- **MyBatis / MP (`LEGACY-005`, `LEGACY-006`, `LEGACY-011`, `LEGACY-014`)**：XML statement 禁止 `${}`（放行 `${ew.customSqlSegment}` 等安全包装，严禁 `${et.*}`）；MP `apply()`/`last()` 禁止 `+` 拼接；禁止 `MybatisPlusInterceptor`；避免 `SELECT *`。
- **事务 (`LEGACY-015-TX-ISOLATION`, `LEGACY-015-TX-ROLLBACK`)**：全场景严禁设置 `isolation`；纯读查询与跨库操作不加 `@Transactional`；避免 `Propagation.REQUIRES_NEW`；必须加本地写事务时显式声明 `rollbackFor = Exception.class`。
- **Redis & Apollo (`LEGACY-007`, `LEGACY-016`, `LEGACY-018`, `LEGACY-019`)**：严禁 `keys(*)`；写操作必须带 TTL；严禁在构造器或普通方法形参中使用 `@Value`（`@Bean` 工厂方法除外）；低频配置优先本地缓存短 TTL（1~5 分钟），不滥用 Redis Pub/Sub 广播清理。

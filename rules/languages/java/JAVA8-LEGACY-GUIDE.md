# Java Language Era Specification: Java 8 + Legacy Middleware (`java` pack)

> Applies to all **Java 8 + Spring Boot 2.1.x (Spring 5.1.x) + Dubbo 2.7.3 + MyBatis / MyBatis-Plus 3.1–3.3 + Redis + Apollo + JUnit 4** repositories (`guard_lib/packs/languages/java/legacy_rules.py`).

---

## 1. Language & Dependency Era Redlines
- **Java 8 Baseline (`LEGACY-001-SYNTAX`)**: Forbid `var`, `record`, `"""` text blocks, `List.of`/`Set.of`/`Map.of`/`Map.entry`, `List.copyOf`, Stream `.toList()`, `String.isBlank()`, `String.repeat/strip`, `Optional.isEmpty()`, `Files.readString/writeString`. Use standard Java 8 collections and `StringUtils.isBlank()`.
- **Package Namespace (`LEGACY-002-JAKARTA`)**: Spring Boot 2.x requires `javax.*`; forbid `jakarta.*`.
- **Unit Testing (`LEGACY-003-JUNIT5`, `LEGACY-009-TEST-RUNNER`, `LEGACY-010-DYNAMIC-PROPERTY`)**: Pure JUnit 4 (`@RunWith(SpringRunner.class)` + `org.junit.Test`) + Mockito 2; forbid JUnit 5, PowerMock, and `@DynamicPropertySource` (use `ApplicationContextInitializer`).
- **Thread-Safe Dates (`LEGACY-008-DATEFORMAT`)**: Forbid `static SimpleDateFormat`; use `DateTimeFormatter` or `ThreadLocal<SimpleDateFormat>`.

## 2. Persistence, RPC & Caching Standards
- **Dubbo (`LEGACY-004-DUBBO`, `LEGACY-012-DUBBO-ALIBABA-MIX`, `LEGACY-017-DUBBO-TIMEOUT`)**: Use `org.apache.dubbo.config.annotation.Reference` / `@Service` (forbid `@DubboReference` and `com.alibaba.dubbo.*`); declare explicit `timeout` and `retries` (add `cluster = "failfast"` for non-idempotent writes).
- **MyBatis / MP (`LEGACY-005`, `LEGACY-006`, `LEGACY-011`, `LEGACY-014`)**: Forbid `${}` in XML statements (safe wrappers such as `${ew.customSqlSegment}` allowed; `${et.*}` forbidden); forbid `+` concatenation in MP `apply()`/`last()`; forbid `MybatisPlusInterceptor`; avoid `SELECT *`.
- **Transactions (`LEGACY-015-TX-ISOLATION`, `LEGACY-015-TX-ROLLBACK`)**: Never set `isolation` anywhere; omit `@Transactional` on pure reads and cross-DB writes; avoid `Propagation.REQUIRES_NEW`; explicitly declare `rollbackFor = Exception.class` on local write transactions.
- **Redis & Apollo (`LEGACY-007`, `LEGACY-016`, `LEGACY-018`, `LEGACY-019`)**: Forbid `keys(*)`; set TTL on writes; forbid `@Value` in constructors or regular method parameters (`@Bean` factory methods exempt); prefer short-TTL (1–5 min) local cache over Redis Pub/Sub invalidation for low-frequency config.

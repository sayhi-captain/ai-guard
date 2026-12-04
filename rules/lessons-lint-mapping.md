# Production Incident Lessons & Automated Lint Rule Mapping (v3.1 Pack Edition)

> Strictly organized by rule pack: **Team-Specific (`team`)**, **Java Language Pack (`java`)**, and **All-Language Core (`core`)**, covering static blockers (`ERROR`), advisory warnings (`WARN`), and repository hygiene checks.

---

<!-- GENERATED:rule-table -->
### 1. Team Production Incident Rules (`team` pack: `guard_lib/packs/team/`)

| Incident | Root Cause & Historical Impact | Rule ID | Severity | Stage | Recommended Architecture & Fix |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **LSN-001** | After editing schedule on a published SOP, an added `updateDraft` call triggered state validation and rejected publish | `LESSON-001-DRAFT-PUBLISH` | **ERROR** | `error` | Pass explicit schedule changes in `scheduleInput` on the publish request; never call draft endpoints from publish |
| **LSN-002** | Synchronous DB transactions on Netty I/O threads for SMPP receipts caused thread blocking and deadlocks | `LESSON-002-NETTY-BLOCKING` | **ERROR** | `frozen` | Hand off to a shared bounded worker executor; send success ACK only after processing or durable handoff |
| **LSN-003 / LSN-009** | Locking company rows before synchronous Dubbo calls caused timeout cascades; high-frequency billing contended on DB locks | `LESSON-003-009-LOCK-BAN` | **ERROR** | `frozen` | Ban explicit DB locks everywhere; use bounded local caches for reads and version CAS / unique keys / async messaging for writes |
| **LSN-003** | Synchronous Dubbo/HTTP RPC inside `@Transactional` exhausted DB connection pools and caused timeout cascades | `LESSON-003-TX-RPC` | **WARN** | `warn` | Move cross-service RPC out of local transactions and notify downstream asynchronously after commit |
| **LSN-004** | Local self-test accidentally passed `-u`/`--upload` and uploaded static assets to remote CDN/OSS | `LESSON-004-BUILD-UPLOAD` | **ERROR** | `error` | Use local-only build entrypoints for self-tests and isolate uploads in authorized release pipelines |
| **LSN-005** | Callback overwrote epoch millis with formatted date strings or added/subtracted 8 hours | `LESSON-005-TIMEZONE-OVERWRITE` | **ERROR** | `error` | Preserve numeric epoch-millis contract on `callRepeat.startTime/endTime`; parse text once via `timeMeta.zoneId` |
| **LSN-006** | Letting `hasDialed` bypass validity checks caused expired call instances to be redialed | `LESSON-006-STATE-GUARD` | **ERROR** | `error` | Enforce strict `isAfter` validity checks uniformly for both first calls and redials |
| **LSN-007** | Global intent reused regional locale contracts with `fil-PH`/`tl-PH` mismatch and hardcoded locale branches/wordlists in logic classes | `LESSON-007-LOCALE-GUARD` | **WARN** | `warn` | Reuse active ASR/config locale enums via `LocaleHelper`; move language lexicons/thresholds into `*Registry`/`*Config`/`*Spec` with hot-reload |
| **LSN-008** | Bypass branches or reverse-merging/pushing `release/*` conflicts into feature branches caused missed releases or branch pollution | `LESSON-008-BRANCH-GUARD` | **WARN** | `warn` | Verify `tcsprod`/`sigprod` baselines and converge onto the original feature branch; resolve release conflicts only on `release/*` |
| **LSN-010** | Calling cross-DB `@DS` mappers inside an active transaction pinned the initial datasource connection and failed with missing table errors | `LESSON-010-DS-TX-POLLUTION` | **ERROR** | `error` | Guard sampling/cross-DB reads with `!TransactionSynchronizationManager.isActualTransactionActive()` and skip in active transactions |
| **LSN-011** | Core scheduling hot path executed multi-timezone schedule queries unconditionally | `LESSON-011-HOTPATH-GATE` | **ERROR** | `frozen` | Gate entrypoints by deployment environment (`sigprod` vs `tcsprod`) and Apollo grayscale switch |
| **LSN-012** | Business classes duplicated `spring.profiles.active` env checks or called raw Apollo `ConfigService` instead of reusing shared utilities | `LESSON-012-ENV-UTIL-REUSE` | **WARN** | `warn` | Reuse shared `EnvUtil` / Apollo config helpers rather than duplicating env checks or raw config reads in business classes |
| **Middleware** | Imported open-source `org.apache.rocketmq.client.*` instead of Aliyun commercial ONS | `LEGACY-013-ROCKETMQ-CLIENT-MIX` | **ERROR** | `error` | Use Aliyun commercial `ons-client` or shared `MessageProducer` |

---

### 2. Java Language Stack Rules (`java` pack: `guard_lib/packs/languages/java/legacy_rules.py`)

| Rule ID | Severity | Stage | Target Pattern | Fix Guidance |
| :--- | :---: | :---: | :--- | :--- |
| `LEGACY-001-SYNTAX` | **ERROR** | `frozen` | `var`, `List/Set/Map.of`, `.toList()`, `.isBlank()`, `record`, `"""`, Java 9+ APIs | Use Java 8 compatible syntax and `StringUtils.isBlank` |
| `LEGACY-002-JAKARTA` | **ERROR** | `frozen` | `import jakarta.*`, `<groupId>jakarta.*` | Replace with `javax.*` |
| `LEGACY-003-JUNIT5` | **ERROR** | `error` | `org.junit.jupiter.*`, `org.powermock.*`, `junit-jupiter` | Use pure JUnit 4 + Mockito 2 |
| `LEGACY-004-DUBBO` | **ERROR** | `frozen` | `@DubboReference`, `@DubboService` | Use native Dubbo 2.7.3 `@Reference` / `@Service` |
| `LEGACY-005-SQL-INJECTION` | **ERROR** | `frozen` | MyBatis XML statement `${var}` (allows `${ew.*}` and `<sql>`) | Use `#{var}` |
| `LEGACY-006-MP-SAFETY` | **ERROR** | `error` | String `+` concatenation inside MyBatis-Plus `apply()` / `last()` | Use indexed placeholders or standard `QueryWrapper` |
| `LEGACY-007-REDIS` | **ERROR** | `error` | Wildcard Redis `keys("*")` calls | Use exact keys or `SCAN` |
| `LEGACY-008-DATEFORMAT` | **ERROR** | `error` | `static SimpleDateFormat` | Use `DateTimeFormatter` or `ThreadLocal` |
| `LEGACY-009-TEST-RUNNER` | **ERROR** | `error` | `@ExtendWith(SpringExtension.class)` | Use `@RunWith(SpringRunner.class)` |
| `LEGACY-010-DYNAMIC-PROPERTY` | **ERROR** | `error` | `@DynamicPropertySource` | Use `ApplicationContextInitializer` + `TestPropertyValues` |
| `LEGACY-011-MP-INTERCEPTOR` | **ERROR** | `error` | `MybatisPlusInterceptor`, `PaginationInnerInterceptor` | Use `PaginationInterceptor` |
| `LEGACY-012-DUBBO-ALIBABA-MIX` | **ERROR** | `error` | `import com.alibaba.dubbo.*` | Use `org.apache.dubbo.*` |
| `LEGACY-014-SELECT-STAR` | **WARN** | `warn` | `SELECT * FROM` | Specify query columns explicitly |
| `LEGACY-015-TX-ISOLATION` | **ERROR** | `frozen` | `@Transactional(isolation = ...)` | Never specify isolation level anywhere (unsuppressible) |
| `LEGACY-015-TX-ROLLBACK` | **WARN** | `warn` | Misused `readOnly=true`, `propagation=`, or missing `rollbackFor` | Keep transactions minimal; declare `rollbackFor = Exception.class` on required write transactions |
| `LEGACY-016-REDIS-TTL` | **WARN** | `warn` | `opsForValue().set(k, v)` / `jedis.set(k, v)` missing TTL | Always specify expiration TTL |
| `LEGACY-017-DUBBO-TIMEOUT` | **WARN** | `warn` | `@Reference` missing `timeout` / `retries` | Explicitly declare timeout and retries |
| `LEGACY-018-APOLLO-CONFIG` | **ERROR** | `error` | Constructor/method parameter `@Value` injection (excluding `@Bean`) | Use field-level `@Value` injection |
| `LEGACY-019-PUBSUB-OVERENGINEER` | **WARN** | `warn` | `RedisMessageListenerContainer` / Redis `MessageListener` for low-frequency config | Use short-TTL (1-5 min) local cache expiration |

---

### 3. All-Language AI Code Hygiene Rules (`core` pack: `guard_lib/packs/core/ai_hygiene_rules.py`)

| Rule ID | Severity | Stage | Target Pattern | Fix Guidance |
| :--- | :---: | :---: | :--- | :--- |
| `AI-HYGIENE-001-TRIVIAL-TEST` | **WARN** | `warn` | Assertion-free, tautological, POJO getter/setter/DTO, mock-self, or bloated thin unit tests | Cover only core business logic methods and remove mechanical boilerplate tests (high-assertion algorithm tests exempted) |
| `AI-HYGIENE-002-REDUNDANT-FALLBACK` | **WARN** | `warn` | Empty `catch` blocks and `>= 3` `fallback` symbols in a single file | Remove obsolete fallback branches and forbid empty `catch` |
| `AI-HYGIENE-003-HARDCODE-ENV` | **WARN** | `warn` | Hardcoded private IPs or environment URLs in Java/TS/JS business code | Move to Apollo or environment configuration |
| `AI-HYGIENE-004-NEW-DEPENDENCY` | **WARN** | `warn` | New dependency in `pom.xml` / `package.json` (does not block under `--strict`) | Verify reuse of existing libraries and check OSS license compatibility |
| `AI-HYGIENE-004-COPYLEFT-LICENSE` | **WARN** | `warn` | Explicit `GPL`/`AGPL`/`LGPL` license markers | Prefer MIT / Apache-2.0 alternatives |
| `AI-HYGIENE-005-PROTECT-TESTS` | **WARN** | `warn` | Bare `@Ignore`/`@Disabled`, `Assume.assumeTrue(false)`, leading `return;`, commented `// @Test` | Fix the underlying test; never create fake-green builds |
| `AI-HYGIENE-006-COMMENTED-CODE` | **WARN** | `experimental` | >= 3 consecutive lines of commented-out code (semicolons/braces/control flow) | Delete dead commented code blocks and rely on Git history |
| `AI-HYGIENE-007-DUPLICATE-VARIANT` | **WARN** | `experimental` | New `*V2`/`*New`/`*Copy`/`*Old`/`*Bak` variant class or method while original still exists | Evolve or refactor the original class/method in place instead of keeping parallel copies |
| `AI-HYGIENE-008-STUB-PLACEHOLDER` | **WARN** | `experimental` | `not implemented` stub throws or `TODO implement` / `placeholder` comments in non-test code | Complete real implementation or list deferred scope explicitly and remove placeholders |

---

### 4. High-Confidence Static Security Rules (`core` + `java` packs: `security_rules.py`)

| Rule ID | Pack | Severity | Stage | Target Pattern | Fix Guidance |
| :--- | :---: | :---: | :---: | :--- | :--- |
| `SECURITY-001-HARDCODED-SECRET` | `core` | **ERROR** | `error` | Hardcoded cloud AK/SK, API tokens, private keys, or plaintext secret literals in code/config | Remove and rotate leaked secrets; inject via encrypted Apollo config, KMS, or env vars |
| `SECURITY-002-UNSAFE-DESERIALIZATION` | `java` | **WARN** | `warn` | `ObjectInputStream` / `XMLDecoder` or Fastjson global `setAutoTypeSupport(true)` in non-test Java code | Use explicitly typed JSON deserialization and never enable global autoType |
| `SECURITY-003-SPEL-INJECTION` | `java` | **WARN** | `warn` | `SpelExpressionParser` / `parseExpression` paired with `StandardEvaluationContext` enables expression injection | Use `SimpleEvaluationContext.forReadOnlyDataBinding()` and never pass untrusted input |

---

### 5. Edit-Time & Pre-Commit Architecture & Hot-Path Design Signals (`guard_lib/hygiene/design_signals.py`)

> Applied only to added/modified diff lines (`severity=WARN`, `strict_upgrade=False`, suppressible via `// guard:ignore <SIGNAL_ID> <reason>`), automatically wired into `guard-agent-hook PostToolUse`, `ai-guard --staged`, and `guard-review diff/packet`.

| Signal ID | Severity | Target Pattern | Fix Guidance |
| :--- | :---: | :--- | :--- |
| `DESIGN-001-LAYER-LEAK` | **WARN** | Logic class (non-`*Registry`/`*Config`/`*Spec`/`*Helper`/`*Test`) adds BCP-47 locale branches or hardcoded multilingual wordlists/thresholds | Move data into same-package `*Registry`/`*Config`/`*Spec` with hot-reload and independent fallback |
| `DESIGN-002-LEGACY-BYPASS` | **WARN** | Diff wraps an existing call inside a new `if (...)` bypass block or adds `private boolean last*/*Authoritative/*Handled` cross-method state flags | Keep pass-through paths state-free with zero legacy main-path changes; pass decisions via explicit return values |
| `DESIGN-003-HOTPATH-COST` | **WARN** | Duplicate `Normalizer.normalize(...)`, heavy work hoisted before cheap `TOO_LONG`/length early-exits, or regex/key checks placed before cheap env/switch gates | Keep O(1) length/null/switch early-exits first (e.g. `isSigEnabled() && isTargetKey(k)`), compute lazily, and reuse normalized results |
| `DESIGN-004-NULL-FAILOPEN` | **WARN** | `*Decider`/`*Guard`/`*Filter`/`*Processor`/`*Gate` adds `if (x != null && (<range>)) { return false; }` (letting `x == null` fall through) | When the contract requires fail-open on uncertain values, write `if (x == null || ...)` |
| `DESIGN-005-UNUSED-PRIVATE` | **WARN** | Newly added `private` method has zero call sites in the file (excluding reflection annotations and serialization hooks) | Wire up the missing call site or delete the dead private method |
| `DESIGN-006-INDENT-NOISE` | **WARN** | Diff contains >= 3 lines of pure indentation/whitespace churn without structural nesting changes | Follow minimal-diff discipline and revert unrelated formatting churn to reduce review noise |
<!-- /GENERATED -->

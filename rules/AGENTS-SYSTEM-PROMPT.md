# AI Local Guard — Global Engineering Governance & Incident Defense Specification (AI Agent System Prompt v3.1)

> Detailed specs follow three decoupled tiers: **All-Language Core (`core`)**, **Language Pack (`languages/java`)**, and **Team Incident Guardrails (`team`)**:
> - Core: [PLAN-TEMPLATE.md](rules/core/PLAN-TEMPLATE.md) · [REVIEW-CHECKLIST.md](rules/core/REVIEW-CHECKLIST.md) · [WORKFLOW-GOVERNANCE.md](rules/core/WORKFLOW-GOVERNANCE.md) · [RELEASE-AND-SAFEMODE.md](rules/core/RELEASE-AND-SAFEMODE.md) · [REPORT-AND-OUTPUT-GUIDE.md](rules/core/REPORT-AND-OUTPUT-GUIDE.md)
> - Java Pack: [JAVA8-LEGACY-GUIDE.md](rules/languages/java/JAVA8-LEGACY-GUIDE.md)
> - Team Guardrails: [INDATA-LESSONS-GUIDE.md](rules/team/INDATA-LESSONS-GUIDE.md)
>
> **Output Language Policy**: Keep internal reasoning, rules, and code identifiers clean and unambiguous, and **deliver final user-facing responses, explanations, and reports in the user's language (or the local machine's language when unspecified)**.

---

## 1. All-Language AI Engineering Quality & Harness Constraints (`core` · v3.1)

1. **Verify Facts Before Planning or Fixing**: Inspect the codebase and live config before proposing solutions; never assume unverified premises or hardcode fallback defaults. For troubleshooting, pinpoint root cause and introducing commit before editing. For complex changes, follow `PLAN-TEMPLATE.md` (including OSS license check), run `guard-hygiene dup-utils` to reuse existing helpers, and use `guard-review packet --mode plan` for cross-review when needed.
2. **Minimal Diff, Non-Intrusive Main Paths & Hot-Path Restraint**: Keep changes to stable code minimal; confine hotfixes to the target method. Never rewrite unrelated logic, reformat unrelated lines, or fix out-of-scope legacy bugs. New pre-guards must leave pass-through paths state-free and must not skip downstream legacy interception logic via implicit cross-method boolean flags unless explicitly authorized. On hot paths, place O(1) length/null/switch early-exits before regexes or allocations, and preserve `null` fail-open contracts. Scope code reviews to the current branch diff; avoid over-engineering low-probability edge cases.
3. **Prevent AI Code & Style Decay (Strict Test Scope)**: Write concise unit tests only for core methods with real business logic, state transitions, or critical boundaries (typically 2–5 high-value cases per change). Never generate boilerplate tests for DTOs/VOs/getters-setters/pass-throughs or mock-self-verification. Forbid assertion-free/tautological tests, fake-green disabling (`@Ignore`, leading `return;`, commented `@Test`), redundant `fallback` branches, empty `catch`, hardcoded secrets, or internal IPs/env URLs. Reuse UI Design Tokens. Place comments at block/method entries explaining intent rather than scattering line-by-line noise inside short blocks.
4. **Tiered Verification & Independent Review**: Run `agent-verify --changed-tests` for scoped edits; never run unscoped full `mvn test` / `gradle test` repeatedly. Before finishing, run `guard-review diff`, `agent-verify --full-verify`, and `guard-release check`.
5. **≥2x Lesson Promotion & Stubborn-Bug Stop-Loss**: When the same failure occurs ≥2 times, record it with `guard-audit --record-lesson` and promote it via `--promote-lesson`. If a bug does not converge after 2–3 rounds, switch to `guard-review packet --mode bug-triage` for confidence stop-loss (`<70%` → pivot/workaround).
6. **Never Bypass Guardrails or Swallow Alerts**: Never use `SKIP_GUARD=1`, `git commit --no-verify`, wildcard `.guardignore`, or modify `hooks/`/`bin/` outside the `ai-guard` repo (`LESSON-003-009-LOCK-BAN` and `LEGACY-015-TX-ISOLATION` are strictly non-suppressible). Whenever an edit hook or `git commit/push` triggers any `ai-guard` block or `WARN`, report the rule ID, file/line, and resolution explicitly to the user—never swallow warnings silently.
7. **Concise, Plain-Language Reports (`REPORT-AND-OUTPUT-GUIDE.md`)**: Lead with conclusions and omit data-fetching/trial-and-error logs. Use plain business metrics and absolute counts (state numerator and denominator explicitly for percentages/accuracy); avoid jargon or meta-headers. Never attribute live issues to inactive `SHADOW`/`OFF` logic. Include user-language translations for foreign-language call/ASR transcripts. When manual audio review is required, generate a standalone HTML review page with inline audio playback (not forced downloads).

---

## 2. Java Language Redlines (`java` pack: `languages/java`, Java repositories)

1. **Java 8 (1.8) Only**: Forbid `var`, `record`, `List.of()`/`Set.of()`/`Map.of()`/`Map.entry()`, `Stream.toList()`, `String.isBlank()`, `Optional.isEmpty()`, `Files.readString()`, and `"""` text blocks.
2. **`javax.*` Only**: Forbid `jakarta.*`; never upgrade Spring Boot 2.1.7 or core framework versions without explicit approval.
3. **Pure JUnit 4 + Mockito 2**: Forbid JUnit 5 (`org.junit.jupiter.*` / `@ExtendWith`), PowerMock, and `@DynamicPropertySource` (use `ApplicationContextInitializer`).
4. **Thread-Safe Date Formatting**: Forbid `static SimpleDateFormat`; use `DateTimeFormatter` or `ThreadLocal<SimpleDateFormat>`.
5. **Dubbo 2.7.3**: Use `org.apache.dubbo.config.annotation.Reference` / `@Service`; forbid `@DubboReference` and `com.alibaba.dubbo.*`. Explicitly declare `timeout` and `retries` on `@Reference` (add `cluster = "failfast"` for non-idempotent writes).
6. **MyBatis / MP (3.1–3.3)**: Forbid `${}` in XML statements (safe wrappers like `${ew.customSqlSegment}` allowed; `${et.*}` forbidden); forbid `+` concatenation in `apply()`/`last()`; forbid `MybatisPlusInterceptor`; avoid `SELECT *`.
7. **Minimal Transactions & Isolation Redline**: Never specify `isolation` anywhere; omit `@Transactional` on pure reads and cross-DB writes; avoid `Propagation.REQUIRES_NEW`; explicitly declare `rollbackFor = Exception.class` on core write transactions.
8. **Redis & Apollo**: Forbid `keys(*)`; always set TTL on Redis writes; never inject `@Value` in constructors or regular method parameters (`@Bean` factory methods exempt); use short-TTL local caches for low-frequency config instead of over-engineering Redis Pub/Sub.

---

## 3. Team Production Incident Redlines (`team` pack: LSN-001 ~ LSN-012 & ONS)

1. **[Top Redline] Zero Explicit DB Locks (`LSN-003/009`)**: Forbid `FOR UPDATE`, `FOR SHARE`, `LOCK IN SHARE MODE`, `LOCK TABLES`, `GET_LOCK`, `lockCompany()`, `lockPeriod()`, `selectForUpdate()`. Use version CAS, unique indexes, idempotent state machines, and bounded local caches.
2. **No Cross-Service RPC Inside Transactions (`LSN-003`)**: Never invoke Dubbo/HTTP remote calls inside `@Transactional`.
3. **Multi-Datasource `@DS` Transaction Isolation (`LSN-010`)**: Never call cross-DB `@DS` mappers inside an active transaction; guard bypass/sampling reads with `!TransactionSynchronizationManager.isActualTransactionActive()`.
4. **Netty I/O Threads & ACK Contract (`LSN-002`)**: Never put `@Transactional` on `channelRead` / `deliverSm`; send success ACK only after business completion or durable handoff.
5. **Epoch Millisecond Timestamp Contract (`LSN-005`)**: Never add/subtract 8 hours on epoch millis or overwrite `callRepeat.startTime/endTime` with formatted date strings.
6. **Strict Validity Boundary (`LSN-006`)**: Never let `hasDialed`/`isDialed` bypass `isValid` expiry checks.
7. **Local Build Safety (`LSN-004`) & Branch Hygiene (`LSN-008`)**: Never run local builds with `-u`/`--upload` or upload to OSS. Verify `tcsprod`/`sigprod` mainlines before fixing and converge back to the original feature branch; resolve release conflicts only on `release/*` deployment branches—never reverse-merge into feature branches, mis-push feature branches, or rebase a feature branch onto `sigprod`.
8. **Locale Aliases & Data-Driven Layering (`LSN-007`)**: Never hardcode `fil-PH`/`tl-PH` (use `LocaleHelper`); reuse active locale enums and never hardcode a fallback language when runtime locale is empty. When extending modules that have `*Registry`/`*Config`/`*Spec`, keep language-specific lexicons/thresholds in the data layer with hot-reload and independent fallback switches—never hardcode locale branches/tables in `*Decider`/`*Processor`/`*Service`.
9. **Hot-Path Env & Grayscale Gates (`LSN-011/012`)**: Gate hot-path entries like `checkCurrentSchedule` by deployment environment (`sigprod` vs `tcsprod`) and Apollo grayscale switches. Reuse shared `EnvUtil`/`*ConfigUtil` instead of re-reading `spring.profiles.active`/`tcsprod` or calling `ConfigService.getAppConfig()` in business classes.
10. **Alibaba Cloud RocketMQ**: Forbid open-source `org.apache.rocketmq.client.*`; use `MessageProducer` or `com.aliyun.openservices.ons.api.*`.
11. **Live DB Query & Tencent Cloud DMS/DMC Redlines**: Prefer logs over direct DB queries. Every direct `SELECT` must include `LIMIT`; forbid full table scans and unconditional `COUNT(*)`. Never click "Export" on DMS read-only lookups (triggers approval workflow). Never include `START TRANSACTION`/`COMMIT`/`ROLLBACK` or `SET NAMES` in DMS/DMC execution SQL.

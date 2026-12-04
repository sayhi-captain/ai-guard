# Team Production Incident Guardrails & Middleware Rules (`team` pack)

> Applies to internal Java business repositories (`guard_lib/packs/team/`).
> Public or generic Java 8 repos can bypass this pack via `--packs common`.

---

## 1. Team Middleware Standards
- **Alibaba Cloud Commercial RocketMQ (`LEGACY-013-ROCKETMQ-CLIENT-MIX`)**: Never import open-source `org.apache.rocketmq.client.*` in business code; use the team's `MessageProducer` wrapper or `com.aliyun.openservices.ons.api.*`.

## 2. Historical Production Incident Redlines (LSN-001 ~ LSN-012)
1. **[Top Redline] Zero Explicit DB Locks (`LESSON-003-009-LOCK-BAN`)**: Forbid `FOR UPDATE`, `FOR SHARE`, `LOCK IN SHARE MODE`, `LOCK TABLES`, `GET_LOCK`, `lockCompany()`, `lockPeriod()`, `selectForUpdate()` (strictly non-suppressible). Use bounded local caches for hot read-only config and version CAS / unique constraints / idempotent state machines for concurrent writes.
2. **No Reverse Draft Calls During Publish (`LESSON-001-DRAFT-PUBLISH`)**: Never invoke `updateDraft` / `saveDraft` inside `publishWorkflow` / `publishSop` / `releaseSop`.
3. **Netty I/O Thread Blocking & ACK Ordering (`LESSON-002-NETTY-BLOCKING`)**: Never annotate `channelRead` / `firePduRequestReceived` / `deliverSm` with `@Transactional`; send success ACK only after business completion or durable persistence handoff.
4. **No Cross-Service RPC Inside Transactions (`LESSON-003-TX-RPC`)**: Decouple `@Reference` remote calls from `@Transactional`; commit the local transaction first, then notify downstream asynchronously.
5. **No Accidental Local Upload (`LESSON-004-BUILD-UPLOAD`)**: Never run `nano build -u` / `--upload` or `ossutil cp ... oss://` locally.
6. **Epoch Millisecond Timestamp Contract (`LESSON-005-TIMEZONE-OVERWRITE`)**: Never add/subtract 8 hours on epoch millis or overwrite `callRepeat.startTime/endTime` with formatted date strings.
7. **Strict Validity Boundary (`LESSON-006-STATE-GUARD`)**: Never let `hasDialed` / `isDialed` bypass `isValid` expiry checks.
8. **Locale Aliases & Data-Driven Layering (`LESSON-007-LOCALE-GUARD`)**: Never hardcode `fil-PH` / `tl-PH` (use `LocaleHelper`); reuse active environment ASR/config locale enums and never hardcode a fallback language when runtime locale is empty. Keep language-specific lexicons, prefixes, and thresholds in `*Registry` / `*Config` / `*Spec` with hot-reload—never hardcode locale branches or word lists in `*Decider` / `*Processor` / `*Service`.
9. **Branch Ownership & Anti-Leakage (`LESSON-008-BRANCH-GUARD`)**: Verify `tcsprod` / `sigprod` mainlines before fixing and converge to the original feature branch; beware commits on `temp-*` / `tmp-*` detour branches. Resolve release conflicts only on `release/*` branches—never reverse-merge into feature branches, mis-push feature branches, or rebase `feature/*` / `fix/*` onto `sigprod`.
10. **Multi-Datasource Transaction Pollution (`LESSON-010-DS-TX-POLLUTION`)**: Never chain cross-DB `@DS` mappers inside `@Transactional`; guard sampling/bypass queries with `!TransactionSynchronizationManager.isActualTransactionActive()`.
11. **Hot-Path Environment & Apollo Grayscale Gate (`LESSON-011-HOTPATH-GATE`)**: Gate hot-path calls such as `scheduleGuard` inside `checkCurrentSchedule` by deployment environment (`sigprod` vs `tcsprod`) and Apollo grayscale switch.
12. **Reuse Shared Env & Apollo Utilities (`LESSON-012-ENV-UTIL-REUSE`)**: Reuse shared `EnvUtil` / `*ConfigUtil` for `tcsprod`/`sigprod` checks and Apollo config reads; never duplicate `@Value("${spring.profiles.active:}")` profile checks or direct `ConfigService.getAppConfig()` calls in business classes.
13. **Live DB Query & Tencent Cloud DMS/DMC SQL Redlines**:
    - Prefer logs over direct DB queries. Every direct `SELECT` must specify `LIMIT`; forbid full table scans and unconditional `COUNT(*)`.
    - On Tencent Cloud DMS read-only lookups, **never click "Export"** (triggers approval workflow); query schema/data directly in the read-only SQL console (e.g., `SHOW CREATE TABLE`).
    - Migration/change SQL executed via Tencent Cloud DMS/DMC **must not contain `START TRANSACTION;`, `COMMIT;`, `ROLLBACK;` (unsupported transaction error) or `SET NAMES ...;` (blocked by risk policy)**.
    - Before cross-environment config migrations (e.g., Shanghai prod → Singapore prod), verify all runtime-required tables across both `master` and `drds` datasources (including guard tables) and target API key placeholders.

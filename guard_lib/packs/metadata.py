# -*- coding: utf-8 -*-
"""
Single Source of Truth for Rule Metadata, Lifecycle Stages, and Doc Table Generation (A1 + E6).
-----------------------------------------------------------------------------------------------
Eliminates runtime Markdown parsing and keeps `rules/lessons-lint-mapping.md` deterministically
synchronized from Python code via `guard-hygiene docs --sync` / `--check`.
"""

import os
import re
from typing import Any, Dict, List, Tuple

from guard_lib import BASE_DIR

GENERATED_START = "<!-- GENERATED:rule-table -->"
GENERATED_END = "<!-- /GENERATED -->"

# Structured metadata indexed by rule_id (incident_code, target/background summary, concise doc fix, owner, created_at)
RULE_METADATA: Dict[str, Dict[str, str]] = {
    # Team production lessons
    "LESSON-001-DRAFT-PUBLISH": {
        "incident_code": "LSN-001",
        "summary": "After editing schedule on a published SOP, an added `updateDraft` call triggered state validation and rejected publish",
        "doc_fix": "Pass explicit schedule changes in `scheduleInput` on the publish request; never call draft endpoints from publish",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-002-NETTY-BLOCKING": {
        "incident_code": "LSN-002",
        "summary": "Synchronous DB transactions on Netty I/O threads for SMPP receipts caused thread blocking and deadlocks",
        "doc_fix": "Hand off to a shared bounded worker executor; send success ACK only after processing or durable handoff",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-003-009-LOCK-BAN": {
        "incident_code": "LSN-003 / LSN-009",
        "summary": "Locking company rows before synchronous Dubbo calls caused timeout cascades; high-frequency billing contended on DB locks",
        "doc_fix": "Ban explicit DB locks everywhere; use bounded local caches for reads and version CAS / unique keys / async messaging for writes",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-003-TX-RPC": {
        "incident_code": "LSN-003",
        "summary": "Synchronous Dubbo/HTTP RPC inside `@Transactional` exhausted DB connection pools and caused timeout cascades",
        "doc_fix": "Move cross-service RPC out of local transactions and notify downstream asynchronously after commit",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-004-BUILD-UPLOAD": {
        "incident_code": "LSN-004",
        "summary": "Local self-test accidentally passed `-u`/`--upload` and uploaded static assets to remote CDN/OSS",
        "doc_fix": "Use local-only build entrypoints for self-tests and isolate uploads in authorized release pipelines",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-005-TIMEZONE-OVERWRITE": {
        "incident_code": "LSN-005",
        "summary": "Callback overwrote epoch millis with formatted date strings or added/subtracted 8 hours",
        "doc_fix": "Preserve numeric epoch-millis contract on `callRepeat.startTime/endTime`; parse text once via `timeMeta.zoneId`",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-006-STATE-GUARD": {
        "incident_code": "LSN-006",
        "summary": "Letting `hasDialed` bypass validity checks caused expired call instances to be redialed",
        "doc_fix": "Enforce strict `isAfter` validity checks uniformly for both first calls and redials",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-007-LOCALE-GUARD": {
        "incident_code": "LSN-007",
        "summary": "Global intent reused regional locale contracts with `fil-PH`/`tl-PH` mismatch and hardcoded locale branches/wordlists in logic classes",
        "doc_fix": "Reuse active ASR/config locale enums via `LocaleHelper`; move language lexicons/thresholds into `*Registry`/`*Config`/`*Spec` with hot-reload",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-008-BRANCH-GUARD": {
        "incident_code": "LSN-008",
        "summary": "Bypass branches or reverse-merging/pushing `release/*` conflicts into feature branches caused missed releases or branch pollution",
        "doc_fix": "Verify `tcsprod`/`sigprod` baselines and converge onto the original feature branch; resolve release conflicts only on `release/*`",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-010-DS-TX-POLLUTION": {
        "incident_code": "LSN-010",
        "summary": "Calling cross-DB `@DS` mappers inside an active transaction pinned the initial datasource connection and failed with missing table errors",
        "doc_fix": "Guard sampling/cross-DB reads with `!TransactionSynchronizationManager.isActualTransactionActive()` and skip in active transactions",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-011-HOTPATH-GATE": {
        "incident_code": "LSN-011",
        "summary": "Core scheduling hot path executed multi-timezone schedule queries unconditionally",
        "doc_fix": "Gate entrypoints by deployment environment (`sigprod` vs `tcsprod`) and Apollo grayscale switch",
        "owner": "team-core",
        "created_at": "2025-11-01",
    },
    "LESSON-012-ENV-UTIL-REUSE": {
        "incident_code": "LSN-012",
        "summary": "Business classes duplicated `spring.profiles.active` env checks or called raw Apollo `ConfigService` instead of reusing shared utilities",
        "doc_fix": "Reuse shared `EnvUtil` / Apollo config helpers rather than duplicating env checks or raw config reads in business classes",
        "owner": "team-core",
        "created_at": "2025-11-15",
    },
    "LEGACY-013-ROCKETMQ-CLIENT-MIX": {
        "incident_code": "Middleware",
        "summary": "Imported open-source `org.apache.rocketmq.client.*` instead of Aliyun commercial ONS",
        "doc_fix": "Use Aliyun commercial `ons-client` or shared `MessageProducer`",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    # Java language stack rules
    "LEGACY-001-SYNTAX": {
        "incident_code": "",
        "summary": "`var`, `List/Set/Map.of`, `.toList()`, `.isBlank()`, `record`, `\"\"\"`, Java 9+ APIs",
        "doc_fix": "Use Java 8 compatible syntax and `StringUtils.isBlank`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-002-JAKARTA": {
        "incident_code": "",
        "summary": "`import jakarta.*`, `<groupId>jakarta.*`",
        "doc_fix": "Replace with `javax.*`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-003-JUNIT5": {
        "incident_code": "",
        "summary": "`org.junit.jupiter.*`, `org.powermock.*`, `junit-jupiter`",
        "doc_fix": "Use pure JUnit 4 + Mockito 2",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-004-DUBBO": {
        "incident_code": "",
        "summary": "`@DubboReference`, `@DubboService`",
        "doc_fix": "Use native Dubbo 2.7.3 `@Reference` / `@Service`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-005-SQL-INJECTION": {
        "incident_code": "",
        "summary": "MyBatis XML statement `${var}` (allows `${ew.*}` and `<sql>`)",
        "doc_fix": "Use `#{var}`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-006-MP-SAFETY": {
        "incident_code": "",
        "summary": "String `+` concatenation inside MyBatis-Plus `apply()` / `last()`",
        "doc_fix": "Use indexed placeholders or standard `QueryWrapper`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-007-REDIS": {
        "incident_code": "",
        "summary": "Wildcard Redis `keys(\"*\")` calls",
        "doc_fix": "Use exact keys or `SCAN`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-008-DATEFORMAT": {
        "incident_code": "",
        "summary": "`static SimpleDateFormat`",
        "doc_fix": "Use `DateTimeFormatter` or `ThreadLocal`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-009-TEST-RUNNER": {
        "incident_code": "",
        "summary": "`@ExtendWith(SpringExtension.class)`",
        "doc_fix": "Use `@RunWith(SpringRunner.class)`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-010-DYNAMIC-PROPERTY": {
        "incident_code": "",
        "summary": "`@DynamicPropertySource`",
        "doc_fix": "Use `ApplicationContextInitializer` + `TestPropertyValues`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-011-MP-INTERCEPTOR": {
        "incident_code": "",
        "summary": "`MybatisPlusInterceptor`, `PaginationInnerInterceptor`",
        "doc_fix": "Use `PaginationInterceptor`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-012-DUBBO-ALIBABA-MIX": {
        "incident_code": "",
        "summary": "`import com.alibaba.dubbo.*`",
        "doc_fix": "Use `org.apache.dubbo.*`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-014-SELECT-STAR": {
        "incident_code": "",
        "summary": "`SELECT * FROM`",
        "doc_fix": "Specify query columns explicitly",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-015-TX-ISOLATION": {
        "incident_code": "",
        "summary": "`@Transactional(isolation = ...)`",
        "doc_fix": "Never specify isolation level anywhere (unsuppressible)",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-015-TX-ROLLBACK": {
        "incident_code": "",
        "summary": "Misused `readOnly=true`, `propagation=`, or missing `rollbackFor`",
        "doc_fix": "Keep transactions minimal; declare `rollbackFor = Exception.class` on required write transactions",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-016-REDIS-TTL": {
        "incident_code": "",
        "summary": "`opsForValue().set(k, v)` / `jedis.set(k, v)` missing TTL",
        "doc_fix": "Always specify expiration TTL",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-017-DUBBO-TIMEOUT": {
        "incident_code": "",
        "summary": "`@Reference` missing `timeout` / `retries`",
        "doc_fix": "Explicitly declare timeout and retries",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-018-APOLLO-CONFIG": {
        "incident_code": "",
        "summary": "Constructor/method parameter `@Value` injection (excluding `@Bean`)",
        "doc_fix": "Use field-level `@Value` injection",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-019-PUBSUB-OVERENGINEER": {
        "incident_code": "",
        "summary": "`RedisMessageListenerContainer` / Redis `MessageListener` for low-frequency config",
        "doc_fix": "Use short-TTL (1-5 min) local cache expiration",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    # Core AI hygiene rules
    "AI-HYGIENE-001-TRIVIAL-TEST": {
        "incident_code": "",
        "summary": "Assertion-free, tautological, POJO getter/setter/DTO, mock-self, or bloated thin unit tests",
        "doc_fix": "Cover only core business logic methods and remove mechanical boilerplate tests (high-assertion algorithm tests exempted)",
        "owner": "core",
        "created_at": "2025-11-01",
    },
    "AI-HYGIENE-002-REDUNDANT-FALLBACK": {
        "incident_code": "",
        "summary": "Empty `catch` blocks and `>= 3` `fallback` symbols in a single file",
        "doc_fix": "Remove obsolete fallback branches and forbid empty `catch`",
        "owner": "core",
        "created_at": "2025-11-01",
    },
    "AI-HYGIENE-003-HARDCODE-ENV": {
        "incident_code": "",
        "summary": "Hardcoded private IPs or environment URLs in Java/TS/JS business code",
        "doc_fix": "Move to Apollo or environment configuration",
        "owner": "core",
        "created_at": "2025-11-01",
    },
    "AI-HYGIENE-004-NEW-DEPENDENCY": {
        "incident_code": "",
        "summary": "New dependency in `pom.xml` / `package.json` (does not block under `--strict`)",
        "doc_fix": "Verify reuse of existing libraries and check OSS license compatibility",
        "owner": "core",
        "created_at": "2025-11-01",
    },
    "AI-HYGIENE-004-COPYLEFT-LICENSE": {
        "incident_code": "",
        "summary": "Explicit `GPL`/`AGPL`/`LGPL` license markers",
        "doc_fix": "Prefer MIT / Apache-2.0 alternatives",
        "owner": "core",
        "created_at": "2025-11-01",
    },
    "AI-HYGIENE-005-PROTECT-TESTS": {
        "incident_code": "",
        "summary": "Bare `@Ignore`/`@Disabled`, `Assume.assumeTrue(false)`, leading `return;`, commented `// @Test`",
        "doc_fix": "Fix the underlying test; never create fake-green builds",
        "owner": "core",
        "created_at": "2025-11-01",
    },
    "AI-HYGIENE-006-COMMENTED-CODE": {
        "incident_code": "",
        "summary": ">= 3 consecutive lines of commented-out code (semicolons/braces/control flow)",
        "doc_fix": "Delete dead commented code blocks and rely on Git history",
        "owner": "core",
        "created_at": "2026-11-30",
        "stage": "experimental",
    },
    "AI-HYGIENE-007-DUPLICATE-VARIANT": {
        "incident_code": "",
        "summary": "New `*V2`/`*New`/`*Copy`/`*Old`/`*Bak` variant class or method while original still exists",
        "doc_fix": "Evolve or refactor the original class/method in place instead of keeping parallel copies",
        "owner": "core",
        "created_at": "2026-11-30",
        "stage": "experimental",
    },
    "AI-HYGIENE-008-STUB-PLACEHOLDER": {
        "incident_code": "",
        "summary": "`not implemented` stub throws or `TODO implement` / `placeholder` comments in non-test code",
        "doc_fix": "Complete real implementation or list deferred scope explicitly and remove placeholders",
        "owner": "core",
        "created_at": "2026-12-01",
        "stage": "experimental",
    },
    # Core & Java high-confidence static security rules
    "SECURITY-001-HARDCODED-SECRET": {
        "incident_code": "Security Redline",
        "summary": "Hardcoded cloud AK/SK, API tokens, private keys, or plaintext secret literals in code/config",
        "doc_fix": "Remove and rotate leaked secrets; inject via encrypted Apollo config, KMS, or env vars",
        "owner": "core",
        "created_at": "2026-12-02",
    },
    "SECURITY-002-UNSAFE-DESERIALIZATION": {
        "incident_code": "Security Review",
        "summary": "`ObjectInputStream` / `XMLDecoder` or Fastjson global `setAutoTypeSupport(true)` in non-test Java code",
        "doc_fix": "Use explicitly typed JSON deserialization and never enable global autoType",
        "owner": "java",
        "created_at": "2026-12-02",
    },
    "SECURITY-003-SPEL-INJECTION": {
        "incident_code": "Security Review",
        "summary": "`SpelExpressionParser` / `parseExpression` paired with `StandardEvaluationContext` enables expression injection",
        "doc_fix": "Use `SimpleEvaluationContext.forReadOnlyDataBinding()` and never pass untrusted input",
        "owner": "java",
        "created_at": "2026-12-02",
    },
}

DESIGN_SIGNAL_METADATA: List[Dict[str, str]] = [
    {
        "id": "DESIGN-001-LAYER-LEAK",
        "severity": "WARN",
        "summary": "Logic class (non-`*Registry`/`*Config`/`*Spec`/`*Helper`/`*Test`) adds BCP-47 locale branches or hardcoded multilingual wordlists/thresholds",
        "doc_fix": "Move data into same-package `*Registry`/`*Config`/`*Spec` with hot-reload and independent fallback",
    },
    {
        "id": "DESIGN-002-LEGACY-BYPASS",
        "severity": "WARN",
        "summary": "Diff wraps an existing call inside a new `if (...)` bypass block or adds `private boolean last*/*Authoritative/*Handled` cross-method state flags",
        "doc_fix": "Keep pass-through paths state-free with zero legacy main-path changes; pass decisions via explicit return values",
    },
    {
        "id": "DESIGN-003-HOTPATH-COST",
        "severity": "WARN",
        "summary": "Duplicate `Normalizer.normalize(...)`, heavy work hoisted before cheap `TOO_LONG`/length early-exits, or regex/key checks placed before cheap env/switch gates",
        "doc_fix": "Keep O(1) length/null/switch early-exits first (e.g. `isSigEnabled() && isTargetKey(k)`), compute lazily, and reuse normalized results",
    },
    {
        "id": "DESIGN-004-NULL-FAILOPEN",
        "severity": "WARN",
        "summary": "`*Decider`/`*Guard`/`*Filter`/`*Processor`/`*Gate` adds `if (x != null && (<range>)) { return false; }` (letting `x == null` fall through)",
        "doc_fix": "When the contract requires fail-open on uncertain values, write `if (x == null || ...)`",
    },
    {
        "id": "DESIGN-005-UNUSED-PRIVATE",
        "severity": "WARN",
        "summary": "Newly added `private` method has zero call sites in the file (excluding reflection annotations and serialization hooks)",
        "doc_fix": "Wire up the missing call site or delete the dead private method",
    },
    {
        "id": "DESIGN-006-INDENT-NOISE",
        "severity": "WARN",
        "summary": "Diff contains >= 3 lines of pure indentation/whitespace churn without structural nesting changes",
        "doc_fix": "Follow minimal-diff discipline and revert unrelated formatting churn to reduce review noise",
    },
]


def resolve_rule_stage(rule_id: str, severity: str, is_frozen: bool, explicit_stage: str = "") -> str:
    """Resolve lifecycle stage: frozen | error | warn | experimental."""
    if is_frozen:
        return "frozen"
    if explicit_stage:
        return explicit_stage
    meta = RULE_METADATA.get(rule_id, {})
    if meta.get("stage"):
        return meta["stage"]
    return "error" if severity == "ERROR" else "warn"


def get_max_lsn_number(catalog: List[Dict[str, Any]]) -> int:
    """Return the highest LSN-NNN incident number registered across active rules."""
    max_num = 0
    for item in catalog:
        for field in (item.get("incident_code", ""), item.get("id", "")):
            for m in re.finditer(r"(?:LSN|LESSON)-(\d{3})", str(field)):
                max_num = max(max_num, int(m.group(1)))
    return max_num


def render_lessons_mapping_tables(catalog: List[Dict[str, Any]]) -> str:
    """Render Markdown mapping tables from the live rule catalog (Single Source of Truth)."""
    team_rules = [r for r in catalog if r["pack"] == "team"]
    legacy_rules = [
        r for r in catalog
        if r["pack"] == "java" and not r["id"].startswith("SECURITY-")
    ]
    hygiene_rules = [r for r in catalog if r["pack"] == "core" and r["id"].startswith("AI-HYGIENE-")]
    security_rules = [r for r in catalog if r["id"].startswith("SECURITY-")]

    def _team_sort_key(r: Dict[str, Any]) -> Tuple[int, str]:
        m = re.search(r"LSN-(\d+)", r.get("incident_code", ""))
        if m:
            return (int(m.group(1)), r["id"])
        return (999, r["id"])

    lines: List[str] = [
        "### 1. Team Production Incident Rules (`team` pack: `guard_lib/packs/team/`)",
        "",
        "| Incident | Root Cause & Historical Impact | Rule ID | Severity | Stage | Recommended Architecture & Fix |",
        "| :--- | :--- | :--- | :---: | :---: | :--- |",
    ]
    for r in sorted(team_rules, key=_team_sort_key):
        meta = RULE_METADATA.get(r["id"], {})
        inc = meta.get("incident_code") or r.get("incident_code") or "-"
        summary = meta.get("summary") or r.get("incident_summary") or r.get("name", "")
        fix = meta.get("doc_fix") or r.get("fix", "")
        lines.append(
            f"| **{inc}** | {summary} | `{r['id']}` | **{r['severity']}** | `{r['stage']}` | {fix} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "### 2. Java Language Stack Rules (`java` pack: `guard_lib/packs/languages/java/legacy_rules.py`)",
            "",
            "| Rule ID | Severity | Stage | Target Pattern | Fix Guidance |",
            "| :--- | :---: | :---: | :--- | :--- |",
        ]
    )
    for r in legacy_rules:
        meta = RULE_METADATA.get(r["id"], {})
        summary = meta.get("summary") or r.get("name", "")
        fix = meta.get("doc_fix") or r.get("fix", "")
        lines.append(
            f"| `{r['id']}` | **{r['severity']}** | `{r['stage']}` | {summary} | {fix} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "### 3. All-Language AI Code Hygiene Rules (`core` pack: `guard_lib/packs/core/ai_hygiene_rules.py`)",
            "",
            "| Rule ID | Severity | Stage | Target Pattern | Fix Guidance |",
            "| :--- | :---: | :---: | :--- | :--- |",
        ]
    )
    for r in hygiene_rules:
        meta = RULE_METADATA.get(r["id"], {})
        summary = meta.get("summary") or r.get("name", "")
        fix = meta.get("doc_fix") or r.get("fix", "")
        lines.append(
            f"| `{r['id']}` | **{r['severity']}** | `{r['stage']}` | {summary} | {fix} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "### 4. High-Confidence Static Security Rules (`core` + `java` packs: `security_rules.py`)",
            "",
            "| Rule ID | Pack | Severity | Stage | Target Pattern | Fix Guidance |",
            "| :--- | :---: | :---: | :---: | :--- | :--- |",
        ]
    )
    for r in security_rules:
        meta = RULE_METADATA.get(r["id"], {})
        summary = meta.get("summary") or r.get("name", "")
        fix = meta.get("doc_fix") or r.get("fix", "")
        lines.append(
            f"| `{r['id']}` | `{r['pack']}` | **{r['severity']}** | `{r['stage']}` | {summary} | {fix} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "### 5. Edit-Time & Pre-Commit Architecture & Hot-Path Design Signals (`guard_lib/hygiene/design_signals.py`)",
            "",
            "> Applied only to added/modified diff lines (`severity=WARN`, `strict_upgrade=False`, suppressible via `// guard:ignore <SIGNAL_ID> <reason>`), automatically wired into `guard-agent-hook PostToolUse`, `ai-guard --staged`, and `guard-review diff/packet`.",
            "",
            "| Signal ID | Severity | Target Pattern | Fix Guidance |",
            "| :--- | :---: | :--- | :--- |",
        ]
    )
    for sig in DESIGN_SIGNAL_METADATA:
        lines.append(
            f"| `{sig['id']}` | **{sig['severity']}** | {sig['summary']} | {sig['doc_fix']} |"
        )

    return "\n".join(lines)


def sync_rule_docs(
    repo_path: str = "",
    check_only: bool = False,
) -> Dict[str, Any]:
    """
    Sync or check `<!-- GENERATED:rule-table -->...<!-- /GENERATED -->` blocks
    in `rules/lessons-lint-mapping.md`.
    """
    from guard_lib.packs import get_rule_catalog

    root = os.path.abspath(repo_path or BASE_DIR)
    mapping_path = os.path.join(root, "rules", "lessons-lint-mapping.md")
    if not os.path.isfile(mapping_path):
        return {
            "ok": True,
            "checked_files": [],
            "out_of_sync": [],
            "updated": [],
        }

    with open(mapping_path, "r", encoding="utf-8") as fp:
        original = fp.read()

    catalog = get_rule_catalog()
    generated_body = render_lessons_mapping_tables(catalog)
    block = f"{GENERATED_START}\n{generated_body}\n{GENERATED_END}"

    pattern = re.compile(
        re.escape(GENERATED_START) + r"[\s\S]*?" + re.escape(GENERATED_END)
    )
    if pattern.search(original):
        updated_content = pattern.sub(lambda _m: block, original, count=1)
    else:
        # Preserve top header up to first '---' separator
        header_end = original.find("---")
        if header_end != -1:
            header = original[: header_end + 3].rstrip()
            updated_content = f"{header}\n\n{block}\n"
        else:
            updated_content = f"{block}\n"

    in_sync = updated_content == original
    rel = os.path.relpath(mapping_path, root).replace("\\", "/")
    if in_sync:
        return {
            "ok": True,
            "checked_files": [rel],
            "out_of_sync": [],
            "updated": [],
        }

    if check_only:
        return {
            "ok": False,
            "checked_files": [rel],
            "out_of_sync": [rel],
            "updated": [],
        }

    with open(mapping_path, "w", encoding="utf-8") as fp:
        fp.write(updated_content)

    return {
        "ok": True,
        "checked_files": [rel],
        "out_of_sync": [],
        "updated": [rel],
    }

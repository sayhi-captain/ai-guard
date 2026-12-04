# -*- coding: utf-8 -*-
"""
Team-Specific Production Incident Rules (Scope: team)
-----------------------------------------------------
Derived from internal production lessons LSN-001 ~ LSN-012.
"""

import os
import re
from typing import Any, Dict, List, Set, Tuple

from guard_lib.core.models import Violation, compile_rules
from guard_lib.core.tokenizer import is_logger_or_exception_context


def check_draft_publish_in_body(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """
    LESSON-001 checker: Detect reverse calls to draft-save APIs strictly within
    the same publish function body (no cross-function false positives).
    """
    if not any(file_path.endswith(ext) for ext in [".java", ".ts", ".tsx", ".js"]):
        return []

    violations = []
    pattern = re.compile(r"\b(publishWorkflow|publishSop|releaseSop)\b")

    for m in pattern.finditer(content):
        start_idx = m.start()
        brace_start = content.find("{", start_idx)
        if brace_start == -1 or brace_start - start_idx > 250:
            continue
        depth = 0
        end_idx = -1
        for i in range(brace_start, len(content)):
            if content[i] == "{":
                depth += 1
            elif content[i] == "}":
                depth -= 1
                if depth == 0:
                    end_idx = i
                    break
        if end_idx != -1:
            body = content[brace_start:end_idx]
            draft_m = re.search(r"\b(updateDraft|saveDraft)\b", body)
            if draft_m:
                call_pos = brace_start + draft_m.start()
                line_no = content[:call_pos].count("\n") + 1
                snippet = (
                    content[call_pos : call_pos + 60].splitlines()[0]
                    if content[call_pos : call_pos + 60]
                    else draft_m.group(0)
                )
                violations.append(
                    (
                        line_no,
                        snippet,
                        f"[LSN-001 incident] `{m.group(1)}` must not reverse-call draft API `{draft_m.group(1)}` inside its body.",
                    )
                )

    return violations


def check_duplicate_env_profile(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """
    LESSON-012 checker:
    1) Business class duplicates spring.profiles.active injection or hardcodes tcsprod|sigprod checks instead of reusing EnvUtil.
    2) Business class calls raw Apollo ConfigService.getAppConfig()/getConfig() directly instead of reusing shared config utilities.
    """
    if not file_path.endswith(".java"):
        return []
    base = os.path.basename(file_path)
    if re.search(r"(?:EnvUtil|ProfileUtil|EnvironmentUtil|Config\.java|Properties\.java|Test\.java)$", base):
        return []

    violations: List[Tuple[int, str, str]] = []
    lines = content.splitlines()

    ind1_re = re.compile(
        r'@Value\s*\(\s*"\$\{spring\.profiles\.active\b'
        r'|\b(?:TCS_PROD|SIG_PROD|PROD)_PROFILE\s*=\s*"(?:tcsprod|sigprod)"'
    )
    ind2_re = re.compile(
        r'"(?:tcsprod|sigprod)"\s*\.equals(?:IgnoreCase)?\s*\('
        r'|\.equals(?:IgnoreCase)?\s*\(\s*"(?:tcsprod|sigprod)"\s*\)'
        r'|\b(?:TCS_PROD|SIG_PROD)_PROFILE\s*\.equals(?:IgnoreCase)?\s*\('
    )
    m1 = ind1_re.search(content)
    if m1 and ind2_re.search(content):
        line_no = content[: m1.start()].count("\n") + 1
        line_text = lines[line_no - 1].strip() if line_no <= len(lines) else m1.group(0)
        violations.append(
            (
                line_no,
                line_text,
                "[LSN-012 advisory] Business code duplicates spring.profiles.active injection or hardcodes tcsprod/sigprod checks; reuse shared EnvUtil.",
            )
        )

    # Flag non-Util/Helper/Apollo/Test business classes calling raw Apollo ConfigService directly
    if not re.search(r"(?:Util|Utils|Helper|Apollo|Tests|IT)\.java$", base):
        apollo_raw_re = re.compile(r"\bConfigService\.(?:getAppConfig|getConfig)\s*\(")
        m_apollo = apollo_raw_re.search(content)
        if m_apollo:
            line_no = content[: m_apollo.start()].count("\n") + 1
            line_text = lines[line_no - 1].strip() if line_no <= len(lines) else m_apollo.group(0)
            if not is_logger_or_exception_context(line_text):
                violations.append(
                    (
                        line_no,
                        line_text,
                        "[LSN-012 advisory] Business class calls raw Apollo `ConfigService.getAppConfig/getConfig`; reuse existing shared Apollo/config utility instead.",
                    )
                )

    return violations


_LOCALE_DATA_FILE_RE = re.compile(
    r"(?:Registry|Config|Properties|Spec|Lexicon|Normalizer|Helper|Util|Utils|Mapping|Mapper|Catalog|Constant|Constants|Enum|Enums|Test|Tests|IT)\.java$"
)
_SIBLING_DATA_FILE_RE = re.compile(r"(?:Registry|Config|Properties|Spec|Lexicon)\.java$")
_FIL_TL_HARDCODE_RE = re.compile(r"\b(?:Locale|LanguageCode)\s*=\s*[\"'](?:tl[-_]PH|fil[-_]PH)[\"']")
_BCP47_TAG = r"(?:zh|en|ja|ko|th|vi|id|ms|tl|fil|es|pt|ar|hi|fr|de|ru|it|tr|bn|ur)[-_][A-Z]{2}"
_LOCALE_COND_RE = re.compile(
    rf'(?:"({_BCP47_TAG})"\s*\.equals(?:IgnoreCase)?\s*\('
    rf'|\.equals(?:IgnoreCase)?\s*\(\s*"({_BCP47_TAG})"\s*\)'
    rf'|\bcase\s+"({_BCP47_TAG})"\s*:)'
)
_LOCALE_WORDLIST_CONST_RE = re.compile(
    r"\b((?:JA|ZH|EN|TH|VI|ID|MS|KO|ES|PT|AR|HI|FIL|TL)_[A-Z0-9_]*"
    r"(?:UNITS|WORDS|TOKENS|LIST|SET|AIZUCHI|FILLER|BACKCHANNEL|PROGRESS|CODEPOINTS|PHRASES))\b\s*="
)
_STATIC_COLLECTION_RE = re.compile(
    r"(?:\bArrays\.asList\s*\(([^)]{1,450})\)|\bnew\s+String\s*\[\s*\]\s*\{([^}]{1,450})\})"
)
_NON_ASCII_LITERAL_RE = re.compile(r'"([^"\n]*[^\x00-\x7F][^"\n]*)"')


def _find_sibling_data_classes(file_path: str) -> List[str]:
    """Discover sibling *Registry/*Config/*Properties/*Spec/*Lexicon Java files in the same package."""
    parent = os.path.dirname(file_path)
    if not parent or not os.path.isdir(parent):
        return []
    base = os.path.basename(file_path)
    found: List[str] = []
    try:
        for fn in sorted(os.listdir(parent)):
            if fn != base and _SIBLING_DATA_FILE_RE.search(fn):
                found.append(fn)
    except OSError:
        return []
    return found[:4]


def check_locale_hardcode(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """
    LESSON-007 checker:
    1) Hardcoded Filipino locale assignment (fil-PH / tl-PH);
    2) Logic-layer (non-Registry/Config/Helper/Enum/Test) hardcoded BCP-47 locale branches
       or wordlist/threshold constants, suggesting sibling data/config classes when present.
    """
    if not file_path.endswith(".java"):
        return []

    violations: List[Tuple[int, str, str]] = []
    lines = content.splitlines()
    reported_lines: Set[int] = set()

    # 1. Original fil-PH / tl-PH check (applies to all Java files)
    for idx, line in enumerate(lines, 1):
        if _FIL_TL_HARDCODE_RE.search(line):
            violations.append(
                (
                    idx,
                    line.strip()[:90],
                    "[LSN-007 advisory] Hardcoded Filipino locale (fil-PH / tl-PH) detected; normalize via LocaleHelper alias mapping.",
                )
            )
            reported_lines.add(idx)

    # 2. Logic-layer locale branching & hardcoded wordlist check
    norm = file_path.replace("\\", "/")
    base = os.path.basename(norm)
    if "/src/test/" in norm or norm.startswith("src/test/") or _LOCALE_DATA_FILE_RE.search(base):
        return violations

    siblings = _find_sibling_data_classes(file_path)
    sibling_hint = (
        f" (sibling data/config classes found: {', '.join(siblings)}; consolidate data/thresholds with hot-reload)"
        if siblings
        else " (move locale lexicons/rules into *Registry / *Config data models with hot-reload)"
    )

    const_flagged_lines: Set[int] = set()
    for idx, line in enumerate(lines, 1):
        if idx in reported_lines or not line.strip():
            continue
        if is_logger_or_exception_context(line):
            continue

        m_cond = _LOCALE_COND_RE.search(line)
        if m_cond:
            loc = m_cond.group(1) or m_cond.group(2) or m_cond.group(3)
            violations.append(
                (
                    idx,
                    line.strip()[:90],
                    f"[LSN-007 architecture] Logic layer hardcodes locale branch ({loc}), causing multi-locale if-else decay and bypassing hot-reload{sibling_hint}",
                )
            )
            reported_lines.add(idx)
            continue

        m_const = _LOCALE_WORDLIST_CONST_RE.search(line)
        if m_const:
            const_name = m_const.group(1)
            violations.append(
                (
                    idx,
                    line.strip()[:90],
                    f"[LSN-007 architecture] Logic layer hardcodes locale wordlist/threshold constant ({const_name}), breaking data-driven layering{sibling_hint}",
                )
            )
            reported_lines.add(idx)
            const_flagged_lines.add(idx)

    # 3. Hardcoded non-ASCII wordlist collection literal in logic classes (>= 3 distinct entries)
    for m_col in _STATIC_COLLECTION_RE.finditer(content):
        inner = m_col.group(1) or m_col.group(2) or ""
        non_ascii_items = {
            tok.strip() for tok in _NON_ASCII_LITERAL_RE.findall(inner) if len(tok.strip()) <= 16
        }
        if len(non_ascii_items) < 3:
            continue
        line_no = content[: m_col.start()].count("\n") + 1
        same_stmt_const = any(
            line_no == fl or (line_no == fl + 1 and not lines[fl - 1].rstrip().endswith(";"))
            for fl in const_flagged_lines
        )
        if same_stmt_const or line_no in reported_lines:
            continue
        raw_line = lines[line_no - 1].strip() if line_no <= len(lines) else m_col.group(0)[:90]
        if is_logger_or_exception_context(raw_line):
            continue
        violations.append(
            (
                line_no,
                raw_line[:90],
                f"[LSN-007 architecture] Logic layer hardcodes multi-locale wordlist collection ({len(non_ascii_items)} items), bypassing hot-reload{sibling_hint}",
            )
        )
        reported_lines.add(line_no)

    return violations


def check_branch_guard(git_ctx: Dict[str, str]) -> List[Violation]:
    """LSN-008 guard against committing on temporary detour branches (WARN)."""
    violations: List[Violation] = []
    branch = git_ctx.get("branch", "unknown")
    if branch and branch != "unknown" and branch != "HEAD":
        if re.match(r"^(temp|tmp|test)[-_/]|.*-(temp|tmp)$", branch, re.IGNORECASE):
            violations.append(
                Violation(
                    rule_id="LESSON-008-BRANCH-GUARD",
                    file_path=f"git branch [{branch}]",
                    line_no=1,
                    line_content=f"Current Git Branch: {branch}",
                    message=f"[LSN-008 incident guard] Committing on temporary detour branch '{branch}'; fixes must converge on the original feature branch to prevent release omissions.",
                    fix_suggestion="Verify 'fix -> original feature branch -> final release SHA -> artifact digest' and converge changes onto the owning feature branch.",
                    severity="WARN",
                    pack="team",
                    strict_upgrade=True,
                )
            )
    return violations


_RAW_RULES: List[Dict[str, Any]] = [
    {
        "id": "LESSON-003-009-LOCK-BAN",
        "name": "Global ban on explicit database locks (FOR UPDATE / FOR SHARE / explicit row locks)",
        "severity": "ERROR",
        "file_types": [".xml", ".java", ".sql"],
        "ignore_logger_context": True,
        "patterns": [
            (r"(?i)\bFOR\s+UPDATE\b", "[LSN-003/LSN-009 redline] Explicit database lock FOR UPDATE is strictly forbidden in all scenarios."),
            (r"(?i)\bFOR\s+SHARE\b", "[LSN-003/LSN-009 redline] Explicit database lock FOR SHARE is strictly forbidden."),
            (r"(?i)\bLOCK\s+IN\s+SHARE\s+MODE\b", "[LSN-003/LSN-009 redline] Explicit shared lock LOCK IN SHARE MODE is strictly forbidden."),
            (r"(?i)\bLOCK\s+TABLES?\b", "[LSN-003/LSN-009 redline] Locking database tables from application code is strictly forbidden."),
            (r"(?i)\bGET_LOCK\s*\(", "[LSN-003/LSN-009 redline] MySQL named lock GET_LOCK() is strictly forbidden."),
            (r"\blockCompany\s*\(", "[LSN-003 redline] Calling lockCompany() is forbidden (causes circular waits and onboarding timeouts)."),
            (r"\blockPeriod\s*\(", "[LSN-009 redline] Calling lockPeriod() is forbidden (causes hot-row lock contention and pool exhaustion)."),
            (r"\.selectForUpdate\s*\(", "[LSN-003/LSN-009 redline] Calling ORM pessimistic lock method selectForUpdate() is forbidden."),
        ],
        "fix": "Never use explicit DB locks: use optimistic version CAS (UPDATE ... SET ver=ver+1 WHERE ver=#{ver}), unique constraints, or single-flight request coalescing. Cache hot config reads in a bounded local cache.",
    },
    {
        "id": "LESSON-003-TX-RPC",
        "name": "Nested Dubbo RPC inside database transaction",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [
            (r"@Transactional[\s\S]{1,800}@Reference", "[LSN-003 incident] @Reference remote RPC found near @Transactional; risks connection-pool exhaustion and timeout cascades."),
            (r"@Reference[\s\S]{1,800}@Transactional", "[LSN-003 incident] Class combines @Reference and @Transactional; ensure remote RPC is never invoked inside a DB transaction."),
        ],
        "fix": "Move remote RPC calls outside @Transactional. Commit the local transaction first, then notify downstream via Transactional Outbox or async messaging.",
    },
    {
        "id": "LESSON-001-DRAFT-PUBLISH",
        "name": "Reverse draft API call inside publish flow",
        "severity": "ERROR",
        "file_types": [".java", ".ts", ".tsx", ".js"],
        "patterns": [],
        "checker": check_draft_publish_in_body,
        "fix": "Pass explicit schedule changes directly in `scheduleInput` of the publish request and handle them in-place; never invoke updateDraft/saveDraft inside publish.",
    },
    {
        "id": "LESSON-002-NETTY-BLOCKING",
        "name": "Blocking write transaction on Netty/network I/O thread",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"@Transactional[\s\S]{1,800}public\s+[^\(\)]*\b(channelRead|firePduRequestReceived|deliverSm)\b", "[LSN-002 incident] Never annotate Netty I/O handlers with @Transactional; blocking I/O threads causes deadlocks and write amplification."),
            (r"public\s+[^\(\)]*\b(channelRead|firePduRequestReceived|deliverSm)\b[\s\S]{1,800}@Transactional", "[LSN-002 incident] Never annotate Netty I/O handlers with @Transactional."),
        ],
        "fix": "Hand off delivery receipts to a shared bounded business executor preserving per-connection order, and send success ACK only after processing or durable persistence handoff.",
    },
    {
        "id": "LESSON-004-BUILD-UPLOAD",
        "name": "Unauthorized remote upload in build/test script",
        "severity": "ERROR",
        "file_types": ["package.json", ".sh", ".bash", ".yml", ".yaml"],
        "patterns": [
            (r"\bnano\s+build\b.*(\s-u\b|\s--upload\b)", "[LSN-004 incident] `nano build -u/--upload` uploads to remote CDN/OSS during build; forbidden in local dev/test."),
            (r"\b(build|compile|test)\b[^\n]*\s--upload\b", "[LSN-004 incident] Build/test command carries --upload flag; remote upload is forbidden in local dev/test."),
            (r"\b(ossutil|aliyun\s+oss|coscmd)\s+cp\s+.*oss://", "[LSN-004 incident] Remote OSS upload command detected; forbidden in local dev/test tasks."),
        ],
        "fix": "Use strictly local build entrypoints for dev/test; isolate artifact uploads to authorized release pipelines.",
    },
    {
        "id": "LESSON-005-TIMEZONE-OVERWRITE",
        "name": "Epoch millisecond timestamp overwritten with timezone offset or formatted string",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"System\.currentTimeMillis\(\)\s*\+\s*(?:[0-9]+\s*\*\s*)?3600", "[LSN-005 incident] Never add timezone hour offsets to epoch millisecond timestamps; breaks epoch contract and double-shifts time."),
            (r"Instant\.now\(\)\.toEpochMilli\(\)\s*\+\s*(?:28800000|43200000|\d+\s*\*\s*3600)", "[LSN-005 incident] Never add timezone hour offsets directly to epoch millisecond timestamps."),
            (r"(?:currentTimeMillis(?:\(\))?|toEpochMilli\(\))\s*\+\s*TimeUnit\.HOURS\.toMillis\s*\(\s*(?:8|12|[0-9]+)\s*\)", "[LSN-005 incident] Never add TimeUnit.HOURS offsets directly to epoch millisecond timestamps."),
            (r"\bcallRepeat\.(?:startTime|endTime)\s*=\s*.*DateTimeFormatter", "[LSN-005 incident] Never assign formatted date text to callRepeat epoch millisecond timestamp fields."),
            (r"\bcallRepeat\.set(?:StartTime|EndTime)\s*\(\s*.*DateTimeFormatter", "[LSN-005 incident] Never pass formatted date text into callRepeat epoch millisecond setters."),
        ],
        "fix": "Preserve numeric epoch milliseconds on callRepeat.startTime/endTime; parse local text once with timeMeta.zoneId without overwriting the timestamp contract.",
    },
    {
        "id": "LESSON-006-STATE-GUARD",
        "name": "Expired instance redialed due to hasDialed bypassing validity check",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"(hasDialed|isDialed|dialed)\s*\|\|\s*isValid", "[LSN-006 incident] Never let hasDialed/isDialed bypass validity-window checks; expired instances must not be redialed."),
        ],
        "fix": "Enforce strict validity boundaries (isAfter) uniformly for both initial dials and redials; remove the hasDialed bypass.",
    },
    {
        "id": "LESSON-007-LOCALE-GUARD",
        "name": "Locale alias mismatch and logic-layer hardcoded locale/lexicon guard",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [],
        "checker": check_locale_hardcode,
        "fix": "Route locale aliases through LocaleHelper/LanguageCodeMapping; consolidate language-specific lexicons and thresholds into *Registry / *Config / *Spec data models with hot-reload.",
    },
    {
        "id": "LESSON-010-DS-TX-POLLUTION",
        "name": "Multi-datasource @DS and Spring transaction connection pollution",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"@DS\s*\([^)]+\)[\s\S]{1,800}@Transactional", "[LSN-010 incident] Combining @DS and @Transactional pins the physical connection to the initial datasource, routing cross-DB queries to the wrong DB."),
            (r"@Transactional[\s\S]{1,800}@DS\s*\(", "[LSN-010 incident] Combining @DS and @Transactional pins the physical connection to the initial datasource."),
        ],
        "fix": "Guard cross-DB sampling/monitoring queries with `!TransactionSynchronizationManager.isActualTransactionActive()` and skip or run asynchronously inside active transactions.",
    },
    {
        "id": "LESSON-011-HOTPATH-GATE",
        "name": "Unconditional hot-path schedule check missing env & grayscale gate",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (
                r"(?s)\bcheckCurrentSchedule\s*\([^)]*\)\s*\{(?:(?!(?:\b(?:Apollo|apollo|ConfigRepository|Gray|gray|ENV|System\.getenv|isSingapore|isSingaporeEnv|sigprod|enabled|graySwitch|switchConfig)\b))[\s\S]){1,500}?\b(scheduleGuard|CallJobScheduleGuard|CallJobScheduleLoader)\b",
                "[LSN-011 redline] Hot-path call scheduling must not unconditionally invoke schedule/timezone guards without an environment check (e.g. sigprod vs tcsprod) or Apollo grayscale switch.",
            ),
        ],
        "fix": "Gate checkCurrentSchedule and similar hot-path entries by deployment environment (e.g. Singapore only) or Apollo grayscale switch; short-circuit cleanly when disabled.",
    },
    {
        "id": "LESSON-012-ENV-UTIL-REUSE",
        "name": "Duplicated env detection or raw Apollo reads in business class",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [],
        "checker": check_duplicate_env_profile,
        "fix": "Reuse shared EnvUtil / Apollo config utilities for environment checks and switch reads instead of duplicating profile constants, @Value injections, or raw ConfigService calls.",
    },
]

TEAM_LESSON_RULES = compile_rules(_RAW_RULES, pack_name="team")

TEAM_UNSUPPRESSIBLE_RULES: Set[str] = {
    "LESSON-003-009-LOCK-BAN",
}

TEAM_FROZEN_RULES: Set[str] = {
    "LESSON-003-009-LOCK-BAN",
    "LESSON-002-NETTY-BLOCKING",
    "LESSON-011-HOTPATH-GATE",
}

TEAM_BRANCH_CHECKERS = [check_branch_guard]

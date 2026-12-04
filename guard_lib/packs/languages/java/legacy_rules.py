# -*- coding: utf-8 -*-
"""
Common Java 8 Legacy Stack Rules (Scope: public)
------------------------------------------------
Applicable to any Java 8 + Spring Boot 2.1.x + Dubbo 2.7.3 + MyBatis/MyBatis-Plus + Redis + Apollo project.
"""

import re
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from guard_lib.core.models import compile_rules


def _java_below(min_feature_major: int) -> Callable[[Dict[str, Any]], bool]:
    """
    Predicate: return True when a feature introduced in `min_feature_major` is disallowed.
    - Outside a Java repo (e.g. standalone file / fixture scan): default True (strict baseline).
    - Inside a Java repo with unknown JDK version (`java_major is None`): fail-open False to avoid false positives.
    - Inside a Java repo with known `java_major`: True iff `java_major < min_feature_major`.
    """
    def _pred(stack: Dict[str, Any]) -> bool:
        if not stack.get("is_java_project"):
            return True
        if "java_major" not in stack:
            return True
        major = stack["java_major"]
        if major is None:
            return False
        return int(major) < min_feature_major

    return _pred


def _boot_below(max_major: int, max_minor: Optional[int] = None) -> Callable[[Dict[str, Any]], bool]:
    """Predicate: return True when Spring Boot is below the given version threshold."""
    def _pred(stack: Dict[str, Any]) -> bool:
        if not stack.get("is_java_project"):
            return True
        boot_major = stack.get("boot_major")
        boot_minor = stack.get("boot_minor")
        if boot_major is not None:
            if max_minor is None:
                return int(boot_major) < max_major
            return (int(boot_major), int(boot_minor or 0)) < (max_major, max_minor)
        java_major = stack.get("java_major")
        if java_major is not None and int(java_major) >= 17:
            return False
        return True

    return _pred


def _dubbo_below(target: Tuple[int, ...]) -> Callable[[Dict[str, Any]], bool]:
    """Predicate: return True when Dubbo version is below `target`."""
    def _pred(stack: Dict[str, Any]) -> bool:
        if not stack.get("is_java_project"):
            return True
        dt = stack.get("dubbo_tuple")
        if dt is not None:
            return tuple(dt) < target
        java_major = stack.get("java_major")
        if java_major is not None and int(java_major) >= 17:
            return False
        return True

    return _pred


def _mp_below(target: Tuple[int, ...]) -> Callable[[Dict[str, Any]], bool]:
    """Predicate: return True when MyBatis-Plus version is below `target`."""
    def _pred(stack: Dict[str, Any]) -> bool:
        if not stack.get("is_java_project"):
            return True
        mt = stack.get("mp_tuple")
        if mt is not None:
            return tuple(mt) < target
        java_major = stack.get("java_major")
        if java_major is not None and int(java_major) >= 17:
            return False
        return True

    return _pred


def _find_matching_paren(content: str, start_idx: int) -> int:
    """Find matching ')' starting just after '(' with string/escape awareness."""
    depth = 1
    in_str = False
    escape = False
    for i in range(start_idx, len(content)):
        c = content[i]
        if escape:
            escape = False
            continue
        if c == "\\":
            escape = True
            continue
        if c == '"':
            in_str = not in_str
            continue
        if not in_str:
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    return i
    return -1


def check_mybatis_statement_injection(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """
    LEGACY-005 checker: inspect ${} only inside executable MyBatis XML statement tags,
    allowing safe ${ew.customSqlSegment}, skipping static <sql> fragments, and blocking unescaped ${et.name}.
    """
    if not file_path.endswith(".xml"):
        return []
    if "<mapper" not in content and "mybatis-3-mapper" not in content:
        return []

    violations = []
    pattern = re.compile(r"<(select|insert|update|delete)\b[^>]*>([\s\S]*?)</\1>")
    var_pattern = re.compile(
        r"\$\{(?!(?:ew\.(?:customSqlSegment|sqlSegment|sqlSelect))\b)\s*([a-zA-Z0-9_\.]+)\s*\}"
    )

    for m in pattern.finditer(content):
        stmt_body = m.group(2)
        body_start = m.start(2)
        for vm in var_pattern.finditer(stmt_body):
            abs_pos = body_start + vm.start()
            line_no = content[:abs_pos].count("\n") + 1
            snippet = (
                content[abs_pos : abs_pos + 50].splitlines()[0]
                if content[abs_pos : abs_pos + 50]
                else vm.group(0)
            )
            violations.append(
                (
                    line_no,
                    snippet,
                    f"Do not interpolate ${{{vm.group(1)}}} inside MyBatis XML statements; use #{{}} to prevent SQL injection",
                )
            )

    return violations


def check_mybatis_plus_safety(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """
    LEGACY-006 checker: precisely match string concatenation in MyBatis-Plus .apply(...) or .last(...).
    """
    if not file_path.endswith(".java"):
        return []

    violations = []
    for m in re.finditer(r"\b([a-zA-Z0-9_]+)?\.(apply|last)\s*\(", content):
        receiver = m.group(1) or ""
        method_name = m.group(2)

        if receiver in {
            "fn", "func", "function", "action", "consumer",
            "supplier", "operator", "bifunc", "bifunction",
        }:
            continue

        start = m.end()
        end = _find_matching_paren(content, start)
        if end != -1:
            arg = content[start:end]
            if '"' not in arg:
                continue
            stripped = re.sub(r'"(\\.|[^"\\])*"', '""', arg)
            if "+" in stripped:
                line_no = content[: m.start()].count("\n") + 1
                snippet = content[m.start() : end + 1].replace("\n", " ")[:90].strip()
                violations.append(
                    (
                        line_no,
                        snippet,
                        f"Do not concatenate variables with '+' inside MyBatis-Plus {method_name}()",
                    )
                )

    return violations


def check_tx_isolation(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """
    LEGACY-015-TX-ISOLATION checker: extract full @Transactional(...) arguments with balanced parentheses.
    """
    if not file_path.endswith(".java"):
        return []

    violations = []
    for m in re.finditer(r"@Transactional\s*\(", content):
        start = m.end()
        end = _find_matching_paren(content, start)
        if end != -1:
            params = content[start:end]
            if re.search(r"\bisolation\s*=", params):
                line_no = content[: m.start()].count("\n") + 1
                snippet = content[m.start() : end + 1].replace("\n", " ")[:90].strip()
                violations.append(
                    (line_no, snippet, "[Transaction Redline] Never set the isolation level on @Transactional")
                )

    return violations


def check_apollo_value_param(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """
    LEGACY-018 checker: detect @Value injection on constructor or regular method parameters via balanced delimiter parsing.
    """
    if not file_path.endswith(".java"):
        return []

    violations = []
    for m in re.finditer(r"@Value\s*\(", content):
        start = m.end()
        val_end = _find_matching_paren(content, start)
        if val_end == -1:
            continue

        ahead = content[val_end + 1 : val_end + 250]
        ahead_no_str = re.sub(r'"(\\.|[^"\\])*"', '""', ahead)

        delims = []
        for d in [";", "{", ",", ")"]:
            pos = ahead_no_str.find(d)
            if pos != -1:
                delims.append((pos, d))
        if not delims:
            continue
        delims.sort()
        first_delim_pos, first_delim = delims[0]

        if first_delim in (",", ")"):
            segment = ahead_no_str[:first_delim_pos].strip()
            tokens = [t for t in re.split(r"\s+", segment) if t and not t.startswith("@")]
            if len(tokens) >= 2:
                lookback = content[max(0, m.start() - 300) : m.start()]
                if re.search(r"@Bean\b", lookback):
                    continue

                line_no = content[: m.start()].count("\n") + 1
                snippet = (
                    content[m.start() : val_end + 1 + first_delim_pos + 1]
                    .replace("\n", " ")[:90]
                    .strip()
                )
                violations.append(
                    (
                        line_no,
                        snippet,
                        "[Apollo Redline] Do not inject @Value in constructors or regular method parameters; Apollo cannot hot-refresh parameter bindings",
                    )
                )

    return violations


def check_redis_ttl(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """
    LEGACY-016-REDIS-TTL checker: detect 2-argument opsForValue().set(k, v) or jedis.set(k, v) without TTL.
    """
    if not file_path.endswith(".java"):
        return []

    violations = []
    for m in re.finditer(r"(\.opsForValue\(\)\.set|\bjedis\.set)\s*\(", content):
        start = m.end()
        method_call = m.group(1)
        depth = 1
        end = -1
        in_str = False
        escape = False
        top_args = []
        current_arg = []
        for i in range(start, len(content)):
            c = content[i]
            if escape:
                escape = False
                current_arg.append(c)
                continue
            if c == "\\":
                escape = True
                current_arg.append(c)
                continue
            if c == '"':
                in_str = not in_str
                current_arg.append(c)
                continue
            if not in_str:
                if c == "(":
                    depth += 1
                    current_arg.append(c)
                elif c == ")":
                    depth -= 1
                    if depth == 0:
                        end = i
                        top_args.append("".join(current_arg).strip())
                        break
                    else:
                        current_arg.append(c)
                elif c == "," and depth == 1:
                    top_args.append("".join(current_arg).strip())
                    current_arg = []
                else:
                    current_arg.append(c)
            else:
                current_arg.append(c)

        if end != -1 and len(top_args) == 2:
            line_no = content[: m.start()].count("\n") + 1
            snippet = content[m.start() : end + 1].replace("\n", " ")[:90].strip()
            violations.append(
                (
                    line_no,
                    snippet,
                    f"[Redis Policy] {method_call}(k, v) has no expiration TTL; never write permanent keys without TTL in production",
                )
            )

    return violations


_RAW_RULES: List[Dict[str, Any]] = [
    {
        "id": "LEGACY-001-SYNTAX",
        "name": "Java 9+ syntax and API leak",
        "severity": "ERROR",
        "file_types": [".java"],
        "applies_when": _java_below(16),
        "patterns": [
            (r"\bvar\s+[a-zA-Z0-9_<>]+\s*=", "Java 10+ local variable type inference 'var' is forbidden", _java_below(10)),
            (r"\bvar\s+[a-zA-Z0-9_<>]+\s*:", "Java 10+ 'var' in enhanced for-loop is forbidden", _java_below(10)),
            (r"\(\s*var\b[^)]*\)\s*->", "Java 11+ 'var' lambda parameters are forbidden", _java_below(11)),
            (r"\b(List|Set|Map)\.of\(", "Java 9+ immutable collection factories List.of / Set.of / Map.of are forbidden", _java_below(9)),
            (r"\b(List|Set|Map)\.copyOf\(", "Java 10+ List.copyOf / Set.copyOf / Map.copyOf are forbidden", _java_below(10)),
            (r"(?<!Collectors)\.toList\(", "Java 16+ Stream.toList() is forbidden; use .collect(Collectors.toList())", _java_below(16)),
            (r"\.isBlank\(\s*\)", "Java 11+ String.isBlank() is forbidden; use StringUtils.isBlank()", _java_below(11)),
            (r"\brecord\s+[A-Z][a-zA-Z0-9_]*\s*\(", "Java 14+ record syntax is forbidden; use a standard POJO with Lombok or getters/setters", _java_below(14)),
            (r'"""', "Java 15+ text blocks (\"\"\") are forbidden", _java_below(15)),
            (r"\bFiles\.(?:readString|writeString)\(", "Java 11+ Files.readString / Files.writeString are forbidden; use IOUtils or Files.readAllBytes", _java_below(11)),
            (r"\bMap\.entry\(", "Java 9+ Map.entry() factory method is forbidden", _java_below(9)),
            (r"\.(?:repeat|strip|stripLeading|stripTrailing)\s*\(", "Java 11+ String methods repeat/strip are forbidden; use trim() or StringUtils", _java_below(11)),
            (r"\bOptional\s*<[^>]+>\s+\w+\s*=[\s\S]{0,100}?\b\w+\.isEmpty\(\)", "Java 11+ Optional.isEmpty() is forbidden; use !opt.isPresent()", _java_below(11)),
        ],
        "fix": "Use syntax and APIs compatible with the project's target JDK version (configure toolchain.java.version in .ai-guard/config.json if targeting a newer JDK).",
    },
    {
        "id": "LEGACY-002-JAKARTA",
        "name": "jakarta.* namespace leak",
        "severity": "ERROR",
        "file_types": [".java", ".xml"],
        "applies_when": _boot_below(3),
        "patterns": [
            (r"import\s+jakarta\.", "jakarta.* namespace is forbidden; Spring Boot 2.x requires javax.*"),
            (r"<groupId>jakarta\.", "Do not add jakarta.* dependencies in pom.xml; use the corresponding javax.* artifacts"),
        ],
        "fix": "Replace all jakarta.* imports and dependencies with the matching javax.* packages and versions.",
    },
    {
        "id": "LEGACY-003-JUNIT5",
        "name": "JUnit 5 / PowerMock usage",
        "severity": "ERROR",
        "file_types": [".java", ".xml"],
        "applies_when": _boot_below(2, 4),
        "patterns": [
            (r"import\s+org\.junit\.jupiter\.", "JUnit 5 (org.junit.jupiter.*) is forbidden; this project uses JUnit 4"),
            (r"import\s+org\.powermock\.", "PowerMock is forbidden (breaks JaCoCo coverage and pollutes classloaders)"),
            (r"<artifactId>junit-jupiter", "Do not add junit-jupiter dependencies in pom.xml"),
        ],
        "fix": "Use org.junit.Test (JUnit 4) + SpringRunner + Mockito 2.x; wrap hard-to-test static calls behind an injected adapter.",
    },
    {
        "id": "LEGACY-004-DUBBO",
        "name": "Dubbo 2.7.3 annotation incompatibility",
        "severity": "ERROR",
        "file_types": [".java"],
        "applies_when": _dubbo_below((2, 7, 7)),
        "patterns": [
            (r"@DubboReference\b", "Dubbo 2.7.3 does not support @DubboReference (added in 2.7.7+); use org.apache.dubbo.config.annotation.Reference"),
            (r"@DubboService\b", "Dubbo 2.7.3 does not support @DubboService (added in 2.7.7+); use org.apache.dubbo.config.annotation.Service"),
        ],
        "fix": "Use native Dubbo 2.7.3 @Reference and @Service, and declare explicit timeout and retries on @Reference.",
    },
    {
        "id": "LEGACY-005-SQL-INJECTION",
        "name": "MyBatis ${} dynamic SQL interpolation",
        "severity": "ERROR",
        "file_types": [".xml"],
        "exclude_files": ["pom.xml"],
        "patterns": [],
        "checker": check_mybatis_statement_injection,
        "fix": "Use #{} bound parameters; for dynamic ORDER BY columns or table names, validate against a strict allowlist enum. Safe MyBatis-Plus wrappers like ${ew.customSqlSegment} are allowed.",
    },
    {
        "id": "LEGACY-006-MP-SAFETY",
        "name": "MyBatis-Plus unsafe string concatenation",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [],
        "checker": check_mybatis_plus_safety,
        "fix": "Use indexed placeholders such as apply(\"date_format(date,'%Y-%m-%d') = {0}\", dateVal) or standard QueryWrapper methods.",
    },
    {
        "id": "LEGACY-007-REDIS",
        "name": "High-risk Redis keys() command",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"\.keys\s*\([^)]*\*", "Never call wildcard Redis keys() in business code; it blocks the single-threaded Redis server"),
        ],
        "fix": "Use SCAN iteration or exact key lookup; construct keys via the shared RedisKeys helper.",
    },
    {
        "id": "LEGACY-008-DATEFORMAT",
        "name": "Static SimpleDateFormat thread-safety hazard",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"\bstatic\s+(final\s+)?SimpleDateFormat\b", "[P0 Concurrency Hazard] SimpleDateFormat shares a mutable Calendar; never declare it static (causes corrupted dates or 100% CPU)"),
        ],
        "fix": "Use immutable thread-safe java.time.format.DateTimeFormatter, or wrap SimpleDateFormat in a ThreadLocal.",
    },
    {
        "id": "LEGACY-009-TEST-RUNNER",
        "name": "JUnit 5 SpringExtension runner misuse",
        "severity": "ERROR",
        "file_types": [".java"],
        "applies_when": _boot_below(2, 4),
        "patterns": [
            (r"@ExtendWith\s*\(\s*SpringExtension", "JUnit 5 @ExtendWith(SpringExtension.class) is forbidden; Spring Boot 2.1.7 uses JUnit 4"),
        ],
        "fix": "Annotate test classes with @RunWith(SpringRunner.class) and org.junit.Test so @SpringBootTest boots the context.",
    },
    {
        "id": "LEGACY-010-DYNAMIC-PROPERTY",
        "name": "Spring 5.2+ @DynamicPropertySource leak",
        "severity": "ERROR",
        "file_types": [".java"],
        "applies_when": _boot_below(2, 3),
        "patterns": [
            (r"(?<![a-zA-Z0-9_])@DynamicPropertySource\b", "Spring 5.1.9 (Boot 2.1.7) does not include @DynamicPropertySource (added in 5.2.5+); fails to compile"),
            (r"import\s+org\.springframework\.test\.context\.DynamicPropertySource", "DynamicPropertySource does not exist in Spring 5.1.9"),
        ],
        "fix": "Use ApplicationContextInitializer with TestPropertyValues.of(...).applyTo(context) in integration tests.",
    },
    {
        "id": "LEGACY-011-MP-INTERCEPTOR",
        "name": "MyBatis-Plus 3.4+ interceptor class leak",
        "severity": "ERROR",
        "file_types": [".java"],
        "applies_when": _mp_below((3, 4, 0)),
        "patterns": [
            (r"\b(MybatisPlusInterceptor|PaginationInnerInterceptor)\b", "MyBatis-Plus 3.1~3.3 does not include MybatisPlusInterceptor (added in 3.4.0+); throws ClassNotFoundException"),
        ],
        "fix": "Configure com.baomidou.mybatisplus.extension.plugins.PaginationInterceptor; use IdType.ID_WORKER below 3.3 or IdType.ASSIGN_ID on 3.3.0+.",
    },
    {
        "id": "LEGACY-012-DUBBO-ALIBABA-MIX",
        "name": "Legacy Dubbo 2.6 com.alibaba.dubbo.* import",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"import\s+com\.alibaba\.dubbo\.", "Do not mix legacy com.alibaba.dubbo.* packages with Dubbo 2.7.3; causes Spring scanning misses and class conflicts"),
        ],
        "fix": "Migrate all imports, annotations, and interfaces to org.apache.dubbo.*.",
    },
    {
        "id": "LEGACY-014-SELECT-STAR",
        "name": "Explicit SELECT * query",
        "severity": "WARN",
        "file_types": [".xml", ".java", ".sql"],
        "exclude_files": ["pom.xml"],
        "patterns": [
            (r"(?i)\bSELECT\s+\*\s+FROM\b", "Avoid SELECT *; it defeats covering indexes and wastes bandwidth—specify columns explicitly"),
        ],
        "fix": "List required columns explicitly instead of SELECT *. For log or error text literals, suppress with // guard:ignore LEGACY-014-SELECT-STAR.",
    },
    {
        "id": "LEGACY-015-TX-ISOLATION",
        "name": "Forbidden isolation attribute on @Transactional",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [],
        "checker": check_tx_isolation,
        "fix": "Remove the isolation parameter completely and rely on the database/datasource global default isolation level.",
    },
    {
        "id": "LEGACY-015-TX-ROLLBACK",
        "name": "@Transactional hygiene (readOnly / propagation / rollbackFor)",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [
            (r"(?s)@Transactional\s*\([^)]*?\breadOnly\s*=\s*(?:true|Boolean\.TRUE)\b", "[Transaction Policy] Avoid @Transactional on read-only queries; @Transactional(readOnly = true) unnecessarily holds DB connections"),
            (r"(?s)@Transactional\s*\([^)]*?\bpropagation\s*=", "[Transaction Policy] Avoid overriding propagation (Propagation.REQUIRES_NEW suspends the outer transaction and acquires a second connection, risking pool deadlock)"),
            (r"@Transactional(?:\s*\((?:(?!rollbackFor|\))[\s\S]){0,400}\)|(?!\s*\())", "[Transaction Policy] Declare rollbackFor = Exception.class explicitly on required write transactions so checked exceptions roll back"),
        ],
        "fix": "Keep @Transactional minimal: omit on pure reads and cross-DB writes; avoid overriding propagation; never set isolation; declare rollbackFor = Exception.class on core write transactions.",
    },
    {
        "id": "LEGACY-016-REDIS-TTL",
        "name": "Redis write missing expiration TTL",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [],
        "checker": check_redis_ttl,
        "fix": "Set an explicit TTL on all Redis writes, e.g. opsForValue().set(k, v, timeout, TimeUnit.SECONDS) or setex.",
    },
    {
        "id": "LEGACY-017-DUBBO-TIMEOUT",
        "name": "Dubbo @Reference missing timeout or retries",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [
            (r"@Reference(?:\s*\((?:(?!timeout|\))[\s\S]){0,400}\)|(?!\s*\())", "Declare explicit timeout on Dubbo @Reference to prevent default timeouts from exhausting thread pools"),
            (r"@Reference(?:\s*\((?:(?!retries|\))[\s\S]){0,400}\)|(?!\s*\())", "Declare explicit retries on Dubbo @Reference (use retries = 0, cluster = \"failfast\" for non-idempotent writes)"),
        ],
        "fix": "Use @Reference(timeout = 5000, retries = 0) and tune timeout/retries for the operation.",
    },
    {
        "id": "LEGACY-018-APOLLO-CONFIG",
        "name": "Apollo @Value injected on constructor/method parameter",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [],
        "checker": check_apollo_value_param,
        "fix": "Inject @Value on instance fields instead of constructor/method parameters so Apollo can hot-refresh values; pair @ConfigurationProperties with @ApolloConfigChangeListener when needed.",
    },
    {
        "id": "LEGACY-019-PUBSUB-OVERENGINEER",
        "name": "Redis Pub/Sub cache invalidation over-engineering",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [
            (r"\bRedisMessageListenerContainer\b", "[Over-Engineering] RedisMessageListenerContainer holds dedicated Redis connections for unreliable broadcast invalidation; check whether a short-TTL local cache suffices for low-frequency config"),
            (r"(?:import\s+org\.springframework\.data\.redis\.connection\.MessageListener\b|implements\s+(?:[a-zA-Z0-9_\.]+\.)?MessageListener[\s\S]{1,1200}?\bonMessage\s*\(\s*(?:org\.springframework\.data\.redis\.connection\.)?Message\b)[\s\S]{1,1200}?\b(invalidate|evict|clear|cache)\w*", "[Over-Engineering] Implementing Redis MessageListener for cross-node cache invalidation is unnecessary for low-frequency config; prefer short-TTL (1-5 min) local cache expiration"),
        ],
        "fix": "For low-frequency config (tenant metadata, timezones), use a bounded LoadingCache with expireAfterWrite(1~5, TimeUnit.MINUTES) and remove RedisMessageListenerContainer.",
    },
]

JAVA_LEGACY_RULES = compile_rules(_RAW_RULES, pack_name="java")

JAVA_LEGACY_UNSUPPRESSIBLE_RULES: Set[str] = {
    "LEGACY-015-TX-ISOLATION",
}

JAVA_LEGACY_FROZEN_RULES: Set[str] = {
    "LEGACY-001-SYNTAX",
    "LEGACY-002-JAKARTA",
    "LEGACY-004-DUBBO",
    "LEGACY-005-SQL-INJECTION",
    "LEGACY-015-TX-ISOLATION",
}

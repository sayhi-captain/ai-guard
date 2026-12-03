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
    LEGACY-005 专检: 仅在 MyBatis XML 的实际运行 statement 标签内部检查 ${}，
    放行安全的 ${ew.customSqlSegment} 等，跳过静态宏模板 <sql> 标签，并拦截未转义的 ${et.name}。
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
                    f"严禁在 MyBatis XML statement 中使用 ${{{vm.group(1)}}} 拼接参数，存在 SQL 注入风险",
                )
            )

    return violations


def check_mybatis_plus_safety(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """
    LEGACY-006 专检: 精准匹配 MyBatis-Plus 的 .apply(...) 或 .last(...)。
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
                        f"严禁在 MyBatis-Plus 的 {method_name}() 中直接用加号拼接外部变量",
                    )
                )

    return violations


def check_tx_isolation(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """
    LEGACY-015-TX-ISOLATION 专检: 采用括号平衡匹配提取 @Transactional(...) 全量参数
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
                    (line_no, snippet, "【事务规范红线】严禁在 @Transactional 中设置 isolation 隔离级别！")
                )

    return violations


def check_apollo_value_param(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """
    LEGACY-018 专检: 采用平衡括号与界定符解析检测构造方法或普通方法形参中的 @Value 注入。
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
                        "【Apollo 规范红线】严禁在构造方法或普通方法形参中使用 @Value 注入配置项！Apollo 无法对方法参数进行动态热更新刷新",
                    )
                )

    return violations


def check_redis_ttl(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """
    LEGACY-016-REDIS-TTL 专检: 采用平衡括号解析检测 opsForValue().set(k, v) 或 jedis.set(k, v)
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
                    f"【Redis 规范】检测到 {method_call}(k, v) 未设置过期时间 TTL，生产环境严禁产生永久无过期 Key",
                )
            )

    return violations


_RAW_RULES: List[Dict[str, Any]] = [
    {
        "id": "LEGACY-001-SYNTAX",
        "name": "Java 高版本语法与 API 越界泄漏",
        "severity": "ERROR",
        "file_types": [".java"],
        "applies_when": _java_below(16),
        "patterns": [
            (r"\bvar\s+[a-zA-Z0-9_<>]+\s*=", "禁止使用 Java 10+ 的 'var' 局部变量类型推断", _java_below(10)),
            (r"\bvar\s+[a-zA-Z0-9_<>]+\s*:", "禁止使用 Java 10+ 的 'var' 增强 for 循环类型推断", _java_below(10)),
            (r"\(\s*var\b[^)]*\)\s*->", "禁止使用 Java 11+ Lambda 表达式中的 'var' 形参语法", _java_below(11)),
            (r"\b(List|Set|Map)\.of\(", "禁止使用 Java 9+ 的不可变集合工厂 List.of / Set.of / Map.of", _java_below(9)),
            (r"\b(List|Set|Map)\.copyOf\(", "禁止使用 Java 10+ 的不可变集合拷贝 List.copyOf / Set.copyOf / Map.copyOf", _java_below(10)),
            (r"(?<!Collectors)\.toList\(", "禁止使用 Java 16+ Stream.toList()，必须使用 .collect(Collectors.toList())", _java_below(16)),
            (r"\.isBlank\(\s*\)", "禁止使用 Java 11+ String.isBlank()，请使用 StringUtils.isBlank()", _java_below(11)),
            (r"\brecord\s+[A-Z][a-zA-Z0-9_]*\s*\(", "禁止使用 Java 14+ Record 语法，请使用标准 POJO + Lombok/Getter/Setter", _java_below(14)),
            (r'"""', "禁止使用 Java 15+ 文本块语法 (\"\"\")", _java_below(15)),
            (r"\bFiles\.(?:readString|writeString)\(", "禁止使用 Java 11+ Files.readString / Files.writeString，请使用 IOUtils 或 Files.readAllBytes", _java_below(11)),
            (r"\bMap\.entry\(", "禁止使用 Java 9+ Map.entry() 静态工厂方法", _java_below(9)),
            (r"\.(?:repeat|strip|stripLeading|stripTrailing)\s*\(", "禁止使用 Java 11+ String 拓展方法 repeat/strip，请使用 trim() 或 StringUtils", _java_below(11)),
            (r"\bOptional\s*<[^>]+>\s+\w+\s*=[\s\S]{0,100}?\b\w+\.isEmpty\(\)", "禁止使用 Java 11+ Optional.isEmpty()，请使用 !opt.isPresent()", _java_below(11)),
        ],
        "fix": "请改用与当前项目目标 JDK 版本兼容的语法和 API（如需调整目标版本，可在 .ai-guard/config.json 配置 toolchain.java.version）。",
    },
    {
        "id": "LEGACY-002-JAKARTA",
        "name": "现代 jakarta.* 包名泄漏",
        "severity": "ERROR",
        "file_types": [".java", ".xml"],
        "applies_when": _boot_below(3),
        "patterns": [
            (r"import\s+jakarta\.", "禁止使用 jakarta.* 命名空间，Spring Boot 2.x 必须使用 javax.*"),
            (r"<groupId>jakarta\.", "pom.xml 中严禁引入 jakarta.* 依赖，必须使用 javax.* 对应依赖"),
        ],
        "fix": "将所有 jakarta.* 替换为对应的 javax.* 包名及依赖版本。",
    },
    {
        "id": "LEGACY-003-JUNIT5",
        "name": "JUnit 5 / PowerMock 混入",
        "severity": "ERROR",
        "file_types": [".java", ".xml"],
        "applies_when": _boot_below(2, 4),
        "patterns": [
            (r"import\s+org\.junit\.jupiter\.", "禁止使用 JUnit 5 (org.junit.jupiter.*)，项目基座为 JUnit 4"),
            (r"import\s+org\.powermock\.", "禁止新增 PowerMock (会导致 JaCoCo 覆盖率清零与类加载污染)"),
            (r"<artifactId>junit-jupiter", "pom.xml 中严禁添加 junit-jupiter 依赖"),
        ],
        "fix": "统一使用 org.junit.Test (JUnit 4) + SpringRunner + Mockito 2.x；难测静态方法改用适配器注入。",
    },
    {
        "id": "LEGACY-004-DUBBO",
        "name": "Dubbo 2.7.3 注解与配置偏差",
        "severity": "ERROR",
        "file_types": [".java"],
        "applies_when": _dubbo_below((2, 7, 7)),
        "patterns": [
            (r"@DubboReference\b", "Dubbo 2.7.3 不支持 @DubboReference (2.7.7+才引入)，请用 org.apache.dubbo.config.annotation.Reference"),
            (r"@DubboService\b", "Dubbo 2.7.3 不支持 @DubboService (2.7.7+才引入)，请用 org.apache.dubbo.config.annotation.Service"),
        ],
        "fix": "使用 Dubbo 2.7.3 原生 @Reference 与 @Service，并在 @Reference 显式声明 timeout 和 retries 参数。",
    },
    {
        "id": "LEGACY-005-SQL-INJECTION",
        "name": "MyBatis ${} 动态 SQL 拼接",
        "severity": "ERROR",
        "file_types": [".xml"],
        "exclude_files": ["pom.xml"],
        "patterns": [],
        "checker": check_mybatis_statement_injection,
        "fix": "必须使用 #{} 占位符传参；若是排序字段或表名，必须走严格的白名单校验枚举。MyBatis-Plus 自带的 ${ew.customSqlSegment} 等安全封装已默认放行。",
    },
    {
        "id": "LEGACY-006-MP-SAFETY",
        "name": "MyBatis-Plus 安全拼接红线",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [],
        "checker": check_mybatis_plus_safety,
        "fix": "使用占位符传参：apply(\"date_format(date,'%Y-%m-%d') = {0}\", dateVal) 或改用标准 QueryWrapper 条件构造器。",
    },
    {
        "id": "LEGACY-007-REDIS",
        "name": "Redis 高危命令",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"\.keys\s*\([^)]*\*", "严禁在生产/业务代码中调用 Redis keys() 模糊匹配命令，会阻塞单线程"),
        ],
        "fix": "改用 SCAN 迭代或通过业务逻辑设计直接定位具体的精确 Key；Key 必须经由 RedisKeys 工具类生成。",
    },
    {
        "id": "LEGACY-008-DATEFORMAT",
        "name": "SimpleDateFormat 静态多线程安全事故隐患",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"\bstatic\s+(final\s+)?SimpleDateFormat\b", "【P0 级并发隐患】SimpleDateFormat 内部持有的 Calendar 存在多线程竞争，严禁定义为 static 静态变量！会导致日期错乱或 CPU 100%"),
        ],
        "fix": "Java 8 环境请统一使用不可变、线程安全的 java.time.format.DateTimeFormatter，或使用 ThreadLocal<SimpleDateFormat> 包装。",
    },
    {
        "id": "LEGACY-009-TEST-RUNNER",
        "name": "JUnit 5 运行器与注解误用",
        "severity": "ERROR",
        "file_types": [".java"],
        "applies_when": _boot_below(2, 4),
        "patterns": [
            (r"@ExtendWith\s*\(\s*SpringExtension", "禁止使用 JUnit 5 的 @ExtendWith(SpringExtension.class)，Spring Boot 2.1.7 纯支持 JUnit 4"),
        ],
        "fix": "单元测试类必须使用 @RunWith(SpringRunner.class) 与 org.junit.Test；若漏写 @RunWith 会导致 @SpringBootTest 无法启动上下文。",
    },
    {
        "id": "LEGACY-010-DYNAMIC-PROPERTY",
        "name": "Spring 5.2+ 动态属性注入泄漏",
        "severity": "ERROR",
        "file_types": [".java"],
        "applies_when": _boot_below(2, 3),
        "patterns": [
            (r"(?<![a-zA-Z0-9_])@DynamicPropertySource\b", "Spring 5.1.9 (Boot 2.1.7) 尚未引入 @DynamicPropertySource (Spring 5.2.5+引入)，直接使用会导致编译失败！"),
            (r"import\s+org\.springframework\.test\.context\.DynamicPropertySource", "Spring 5.1.9 尚未引入 DynamicPropertySource 类"),
        ],
        "fix": "在集成测试中使用 ApplicationContextInitializer 配合 TestPropertyValues.of(...).applyTo(context) 注入容器动态端口。",
    },
    {
        "id": "LEGACY-011-MP-INTERCEPTOR",
        "name": "MyBatis-Plus 3.4+ 高版本类与主键枚举泄漏",
        "severity": "ERROR",
        "file_types": [".java"],
        "applies_when": _mp_below((3, 4, 0)),
        "patterns": [
            (r"\b(MybatisPlusInterceptor|PaginationInnerInterceptor)\b", "MyBatis-Plus 3.1~3.3 尚未引入 MybatisPlusInterceptor 体系 (3.4.0+引入)，直接使用报 ClassNotFoundException！"),
        ],
        "fix": "请配置原生的 PaginationInterceptor (com.baomidou.mybatisplus.extension.plugins.PaginationInterceptor)；主键策略在 3.3 以下使用 IdType.ID_WORKER，3.3.0+ 可按文档使用 IdType.ASSIGN_ID。",
    },
    {
        "id": "LEGACY-012-DUBBO-ALIBABA-MIX",
        "name": "Dubbo 2.6 旧版包名混用",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"import\s+com\.alibaba\.dubbo\.", "禁止混用 Dubbo 2.6 的旧包名 com.alibaba.dubbo.*！项目基座已锁定 Dubbo 2.7.3，混用会导致注解无法被 Spring 扫描或类加载冲突"),
        ],
        "fix": "统一替换为 org.apache.dubbo.* 包名及其注解/接口。",
    },
    {
        "id": "LEGACY-014-SELECT-STAR",
        "name": "MyBatis / SQL 手写 SELECT * 检测",
        "severity": "WARN",
        "file_types": [".xml", ".java", ".sql"],
        "exclude_files": ["pom.xml"],
        "patterns": [
            (r"(?i)\bSELECT\s+\*\s+FROM\b", "严禁手写 SELECT *，会导致索引覆盖失效与网络带宽浪费，请明确指定列名"),
        ],
        "fix": "明确指定需要查询的列名，避免使用 SELECT *。若为日志/异常提示中引用的文字说明，可使用单行抑制 // guard:ignore LEGACY-014-SELECT-STAR 放行。",
    },
    {
        "id": "LEGACY-015-TX-ISOLATION",
        "name": "@Transactional 严禁设置 isolation 隔离级别",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [],
        "checker": check_tx_isolation,
        "fix": "严禁设置 isolation 参数，直接移除 isolation 配置，统一遵循底层数据库/数据源全局默认隔离级别。",
    },
    {
        "id": "LEGACY-015-TX-ROLLBACK",
        "name": "@Transactional 事务规范综合校验 (防滥用/propagation/rollbackFor)",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [
            (r"(?s)@Transactional\s*\([^)]*?\breadOnly\s*=\s*(?:true|Boolean\.TRUE)\b", "【事务规范建议】代码中尽可能不添加 @Transactional 注解！单条查询或只读逻辑严禁滥用 @Transactional(readOnly = true)，避免无谓占用数据库连接"),
            (r"(?s)@Transactional\s*\([^)]*?\bpropagation\s*=", "【事务规范建议】尽可能不修改或不新增 propagation 参数（特别是 Propagation.REQUIRES_NEW 会挂起外部事务并占用第二条物理连接，易引发连接池死锁）"),
            (r"@Transactional(?:\s*\((?:(?!rollbackFor|\))[\s\S]){0,400}\)|(?!\s*\())", "【事务规范建议】若业务确实需要本地写事务，建议显式声明 rollbackFor = Exception.class，避免受检异常未回滚"),
        ],
        "fix": "代码中尽可能不添加 @Transactional 注解：1. 方法内全是查询的直接依靠底层 autocommit，严禁加事务；2. 涉及不同数据库的操作当前默认不保护分布式事务，严禁加本地事务；3. 单库多个增删改在不影响主链路时也尽量不加事务；4. 若核心写链路必须加事务，全场景禁止设置 isolation，尽可能不配置 propagation，且显式声明 rollbackFor = Exception.class。",
    },
    {
        "id": "LEGACY-016-REDIS-TTL",
        "name": "Redis 写操作未设置过期时间 TTL",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [],
        "checker": check_redis_ttl,
        "fix": "所有 Redis 写操作必须设置过期时间 (TTL)，例如 opsForValue().set(k, v, timeout, TimeUnit.SECONDS) 或使用 setex。",
    },
    {
        "id": "LEGACY-017-DUBBO-TIMEOUT",
        "name": "Dubbo @Reference 缺少超时或重试配置",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [
            (r"@Reference(?:\s*\((?:(?!timeout|\))[\s\S]){0,400}\)|(?!\s*\())", "Dubbo @Reference 建议显式声明 timeout 参数，防范默认超时导致线程池打满与雪崩"),
            (r"@Reference(?:\s*\((?:(?!retries|\))[\s\S]){0,400}\)|(?!\s*\())", "Dubbo @Reference 建议显式声明 retries 参数 (非幂等写操作建议 retries = 0, cluster = \"failfast\")"),
        ],
        "fix": "改为 @Reference(timeout = 5000, retries = 0) 并根据业务场景调整超时时间与重试次数。",
    },
    {
        "id": "LEGACY-018-APOLLO-CONFIG",
        "name": "Apollo 配置 @Value 作为方法/构造器参数注入 (无法实时刷新)",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [],
        "checker": check_apollo_value_param,
        "fix": "严禁在构造函数或方法形参中使用 @Value（因 Spring 实例化后无法动态刷新参数）。正确方案：在消费类中使用 @Value 声明成员变量字段（如 @Value(\"${...}\") boolean enabled;），Apollo 会原生提供字段级动态反射热更新；若使用 @ConfigurationProperties，需显式结合 @ApolloConfigChangeListener。",
    },
    {
        "id": "LEGACY-019-PUBSUB-OVERENGINEER",
        "name": "低频配置引入 Redis Pub/Sub 缓存清理过度保护告警",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [
            (r"\bRedisMessageListenerContainer\b", "【过度保护/架构设计反思】检测到引入 RedisMessageListenerContainer 跨应用广播清理缓存！若业务属于企业配置/时区等低频变动，该方案性价比极低，常驻独占 Redis 连接且广播不可靠。请反思是否属于过度设计？"),
            (r"(?:import\s+org\.springframework\.data\.redis\.connection\.MessageListener\b|implements\s+(?:[a-zA-Z0-9_\.]+\.)?MessageListener[\s\S]{1,1200}?\bonMessage\s*\(\s*(?:org\.springframework\.data\.redis\.connection\.)?Message\b)[\s\S]{1,1200}?\b(invalidate|evict|clear|cache)\w*", "【过度保护/架构设计反思】检测到实现 Redis MessageListener 进行跨应用本地缓存清理。低频数据建议直接依赖本地缓存短 TTL (如 1~5 分钟) 自然失效，无需引入复杂的广播机制。"),
        ],
        "fix": "评估业务变更频率：若属于低频变动配置（如企业时区、租户基础信息），建议在调用侧直接使用 LoadingCache 配置 expireAfterWrite(1~5, TimeUnit.MINUTES) 自然失效，彻底移除全套 RedisMessageListenerContainer 与常驻长连接。",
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

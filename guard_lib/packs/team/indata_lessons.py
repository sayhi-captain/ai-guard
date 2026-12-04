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
    LESSON-001 专检: 严格限定在同一个函数体作用域内判定是否逆向调用草稿接口，
    绝不跨函数误报。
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
                        f"【LSN-001 生产事故】{m.group(1)} 函数体内严禁逆向调用草稿保存接口 ({draft_m.group(1)})！",
                    )
                )

    return violations


def check_duplicate_env_profile(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """
    LESSON-012 专检:
    1) 业务类重复注入 spring.profiles.active / 硬编码 tcsprod|sigprod 判断环境，未复用公共 EnvUtil；
    2) 业务类直接调用原生 Apollo ConfigService.getAppConfig()/getConfig() 重复造轮子，未复用公共配置工具类。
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
                "【LSN-012 规范建议】业务代码中重复注入 spring.profiles.active 或硬编码 tcsprod/sigprod 进行环境判断，存在多处复制粘贴风险",
            )
        )

    # 非 Util/Helper/Apollo/Test 业务类直接调原生 Apollo ConfigService，提示优先复用公共配置工具类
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
                        "【LSN-012 规范建议】业务类直接调用原生 Apollo `ConfigService.getAppConfig/getConfig`，请先核查并复用项目既有公共 Apollo/配置工具类，避免重复造轮子",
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
    LESSON-007 专检:
    1) 菲律宾语 fil-PH / tl-PH 硬编码赋值；
    2) 逻辑层（非 Registry/Config/Helper/Enum/Test）硬编码 BCP-47 语种分支或语种词表/阈值常量，
       若同包已存在数据/配置类则自动提示归拢路径。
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
                    "【LSN-007 规范建议】检测到硬编码菲律宾语 Locale (fil-PH / tl-PH)，两者业务含义在特定平台存在异构映射，请确认已配置语言别名适配与归一化逻辑",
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
        f"（同包已存在数据/配置类: {', '.join(siblings)}，请优先将数据与阈值归拢并接入热更新）"
        if siblings
        else "（请优先将语种词表与规则下沉至 *Registry / *Config 数据模型并接入热更新）"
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
                    f"【LSN-007 架构规范】逻辑层硬编码语种分支 ({loc})，易导致多语种 if-else 腐化并绕过词典/配置热更新{sibling_hint}",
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
                    f"【LSN-007 架构规范】逻辑层硬编码语种词表/阈值常量 ({const_name})，破坏数据驱动分层{sibling_hint}",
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
                f"【LSN-007 架构规范】逻辑层硬编码多语词表集合（{len(non_ascii_items)} 项），绕过词典热更新且不利于多语扩展{sibling_hint}",
            )
        )
        reported_lines.add(line_no)

    return violations


def check_branch_guard(git_ctx: Dict[str, str]) -> List[Violation]:
    """LSN-008 分支流转与临时分支提交防漏发检查 (WARN)"""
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
                    message=f"【LSN-008 生产事故防范】检测到正在临时旁路分支 '{branch}' 上提交代码！修复改动必须在原需求分支推进，严禁临时旁路修补导致发版漏发",
                    fix_suggestion="核对“修复 → 原需求分支 → 最终 release SHA → 制品 digest”，确保改动收敛到正确的业务需求分支。",
                    severity="WARN",
                    pack="team",
                    strict_upgrade=True,
                )
            )
    return violations


_RAW_RULES: List[Dict[str, Any]] = [
    {
        "id": "LESSON-003-009-LOCK-BAN",
        "name": "全局无例外禁止显式数据库锁 (FOR UPDATE / FOR SHARE / 显式行锁)",
        "severity": "ERROR",
        "file_types": [".xml", ".java", ".sql"],
        "ignore_logger_context": True,
        "patterns": [
            (r"(?i)\bFOR\s+UPDATE\b", "【LSN-003/LSN-009 生产事故红线】用户于2026-11-13明确要求：任何情况下严禁使用 FOR UPDATE 显式数据库锁！"),
            (r"(?i)\bFOR\s+SHARE\b", "【LSN-003/LSN-009 生产事故红线】严禁使用 FOR SHARE 显式数据库锁"),
            (r"(?i)\bLOCK\s+IN\s+SHARE\s+MODE\b", "【LSN-003/LSN-009 生产事故红线】严禁使用 LOCK IN SHARE MODE 共享锁"),
            (r"(?i)\bLOCK\s+TABLES?\b", "【LSN-003/LSN-009 生产事故红线】严禁在应用中锁定数据库表"),
            (r"(?i)\bGET_LOCK\s*\(", "【LSN-003/LSN-009 生产事故红线】严禁使用 MySQL GET_LOCK 命名锁"),
            (r"\blockCompany\s*\(", "【LSN-003 生产事故红线】严禁调用对公司加锁的方法 (导致循环等待与开户超时)"),
            (r"\blockPeriod\s*\(", "【LSN-009 生产事故红线】严禁调用 lockPeriod 对账期加锁 (导致热点行锁与连接池耗尽)"),
            (r"\.selectForUpdate\s*\(", "【LSN-003/LSN-009 生产事故红线】严禁调用 selectForUpdate 等 ORM 悲观锁方法"),
        ],
        "fix": "执行全场景禁用显式数据库锁约束：改为 CAS 条件版本更新 (UPDATE ... SET ver=ver+1 WHERE ver=#{ver})、唯一约束幂等、或同键在途请求合并。高频配置回源必须建立本地有界缓存！",
    },
    {
        "id": "LESSON-003-TX-RPC",
        "name": "事务内嵌套 Dubbo RPC 调用",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [
            (r"@Transactional[\s\S]{1,800}@Reference", "【LSN-003 生产事故】事务内存在 @Reference 注入的远程服务调用风险，易引发连接池耗尽与 Dubbo 超时雪崩"),
            (r"@Reference[\s\S]{1,800}@Transactional", "【LSN-003 生产事故】@Reference 注入的远程服务所在类存在 @Transactional 事务方法，请确认 RPC 未在事务内执行"),
        ],
        "fix": "将 RPC 调用移到事务外部。先提交本地事务，再通过 Transactional Outbox 或异步消息通知下游。",
    },
    {
        "id": "LESSON-001-DRAFT-PUBLISH",
        "name": "发布链路逆向调用草稿接口",
        "severity": "ERROR",
        "file_types": [".java", ".ts", ".tsx", ".js"],
        "patterns": [],
        "checker": check_draft_publish_in_body,
        "fix": "发布入参有显式时间修改时，直接随原 publish 请求传入 scheduleInput 并在原入口处理；严禁为了统一字段处理前置触发草稿保存！",
    },
    {
        "id": "LESSON-002-NETTY-BLOCKING",
        "name": "Netty/网络 I/O 线程同步执行阻塞写事务",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"@Transactional[\s\S]{1,800}public\s+[^\(\)]*\b(channelRead|firePduRequestReceived|deliverSm)\b", "【LSN-002 生产事故】严禁在 Netty I/O 处理方法上添加 @Transactional，网络线程阻塞将导致严重死锁与写放大"),
            (r"public\s+[^\(\)]*\b(channelRead|firePduRequestReceived|deliverSm)\b[\s\S]{1,800}@Transactional", "【LSN-002 生产事故】严禁在 Netty I/O 处理方法上添加 @Transactional"),
        ],
        "fix": "将状态回执交给共享的有界业务执行器，保留同连接顺序。业务处理成功或完成可靠持久化交接后才返回成功 ACK，严禁内存入队即盲目发 ACK！",
    },
    {
        "id": "LESSON-004-BUILD-UPLOAD",
        "name": "构建/测试脚本附带未授权远程上传",
        "severity": "ERROR",
        "file_types": ["package.json", ".sh", ".bash", ".yml", ".yaml"],
        "patterns": [
            (r"\bnano\s+build\b.*(\s-u\b|\s--upload\b)", "【LSN-004 生产事故】nano build -u 会在构建阶段上传远端 CDN/OSS！本地开发自测严禁带 -u / --upload 参数"),
            (r"\b(build|compile|test)\b[^\n]*\s--upload\b", "【LSN-004 生产事故】检测到构建/测试脚本携带 --upload 参数，本地开发自测严禁触发远端上传"),
            (r"\b(ossutil|aliyun\s+oss|coscmd)\s+cp\s+.*oss://", "【LSN-004 生产事故】检测到向远程 OSS 上传命令，本地开发及自测任务严禁误触发上传"),
        ],
        "fix": "本地自测使用实际核实过的纯本地入口；上传动作必须隔离在独立且明确授权的发布流水线步骤中。",
    },
    {
        "id": "LESSON-005-TIMEZONE-OVERWRITE",
        "name": "毫秒时间戳契约被时区偏移覆盖",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"System\.currentTimeMillis\(\)\s*\+\s*(?:[0-9]+\s*\*\s*)?3600", "【LSN-005 生产事故】严禁直接对 epoch 毫秒时间戳加时区小时偏移！这会导致毫秒契约失效与重复时差叠加"),
            (r"Instant\.now\(\)\.toEpochMilli\(\)\s*\+\s*(?:28800000|43200000|\d+\s*\*\s*3600)", "【LSN-005 生产事故】严禁直接对 epoch 毫秒时间戳加时区偏移！"),
            (r"(?:currentTimeMillis(?:\(\))?|toEpochMilli\(\))\s*\+\s*TimeUnit\.HOURS\.toMillis\s*\(\s*(?:8|12|[0-9]+)\s*\)", "【LSN-005 生产事故】严禁直接将时区小时偏移加到毫秒时间戳！"),
            (r"\bcallRepeat\.(?:startTime|endTime)\s*=\s*.*DateTimeFormatter", "【LSN-005 生产事故】严禁将格式化后的日期文本直接赋值给 callRepeat 毫秒时间戳字段！"),
            (r"\bcallRepeat\.set(?:StartTime|EndTime)\s*\(\s*.*DateTimeFormatter", "【LSN-005 生产事故】严禁将格式化后的日期文本直接赋值给 callRepeat 毫秒时间戳字段！"),
        ],
        "fix": "callRepeat.startTime/endTime 必须继续保持 JSON epoch 毫秒数值契约；本地文本仅在展示或按 timeMeta.zoneId 解析一次，不得覆盖原有时间戳字段类型。",
    },
    {
        "id": "LESSON-006-STATE-GUARD",
        "name": "已拨实例豁免有效期导致过期重拨",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"(hasDialed|isDialed|dialed)\s*\|\|\s*isValid", "【LSN-006 生产事故】严禁以‘曾经拨打过’豁免有效时间窗口检查！已过期的实例恢复后不得被重新拨打"),
        ],
        "fix": "首拨和重拨必须统一走严格的有效期判断 (isAfter 边界)，移除‘曾拨打即豁免’的错误短路逻辑。",
    },
    {
        "id": "LESSON-007-LOCALE-GUARD",
        "name": "多语言别名冲突与逻辑层硬编码语种/词表防范",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [],
        "checker": check_locale_hardcode,
        "fix": "多语别名走 LocaleHelper/LanguageCodeMapping；语种特化词表与规则阈值应归拢到 *Registry / *Config / *Spec 数据模型并接入热更新，严禁在逻辑编排或文本处理类中硬编码语种分支与词表。",
    },
    {
        "id": "LESSON-010-DS-TX-POLLUTION",
        "name": "动态数据源与 Spring 事务连接污染",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (r"@DS\s*\([^)]+\)[\s\S]{1,800}@Transactional", "【LSN-010 生产事故】@DS 与 @Transactional 同时存在时，物理连接会被初始数据源绑定，导致跨库查询发送到错误数据源！"),
            (r"@Transactional[\s\S]{1,800}@DS\s*\(", "【LSN-010 生产事故】@DS 与 @Transactional 同时存在时，物理连接会被初始数据源绑定！"),
        ],
        "fix": "非核心监控/采样等跨库查询在执行前必须检查 !TransactionSynchronizationManager.isActualTransactionActive()，在活跃事务内直接跳过或异步执行。",
    },
    {
        "id": "LESSON-011-HOTPATH-GATE",
        "name": "核心主链路高频校验缺乏灰度与环境门禁",
        "severity": "ERROR",
        "file_types": [".java"],
        "patterns": [
            (
                r"(?s)\bcheckCurrentSchedule\s*\([^)]*\)\s*\{(?:(?!(?:\b(?:Apollo|apollo|ConfigRepository|Gray|gray|ENV|System\.getenv|isSingapore|isSingaporeEnv|sigprod|enabled|graySwitch|switchConfig)\b))[\s\S]){1,500}?\b(scheduleGuard|CallJobScheduleGuard|CallJobScheduleLoader)\b",
                "【LSN-011 生产事故红线】核心呼叫调度主链路严禁无条件穿透执行高频排程/时区查询！必须先进行环境判定（如仅新加坡海外环境生效，tcsprod 上海环境跳过）或配置动态灰度开关",
            ),
        ],
        "fix": "在 checkCurrentSchedule 等核心主链路调度入口，前置校验当前部署环境 (如仅新加坡海外环境生效) 或 Apollo 灰度开关；未命中时直接短路返回成功/沿用上海本地规则，杜绝未经灰度的穿透查询拖垮主站。",
    },
    {
        "id": "LESSON-012-ENV-UTIL-REUSE",
        "name": "业务代码重复实现环境判断或原生 Apollo 读取（未复用公共 Util）",
        "severity": "WARN",
        "file_types": [".java"],
        "patterns": [],
        "checker": check_duplicate_env_profile,
        "fix": "优先复用项目公共 EnvUtil / Apollo 配置工具类统一判定环境与读取开关，严禁在业务类中重复声明 profile 常量、@Value 注入或直接调原生 ConfigService。",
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

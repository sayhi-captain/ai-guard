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
        "summary": "已发布 SOP 修改时间后，新增的 `updateDraft` 触发状态校验拒绝发布",
        "doc_fix": "显式时间修改随原 publish 请求传入 `scheduleInput` 一次处理，禁止函数体内逆向调草稿",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-002-NETTY-BLOCKING": {
        "incident_code": "LSN-002",
        "summary": "SMPP 回执在 Netty I/O 线程同步执行事务导致阻塞死锁",
        "doc_fix": "交给共享有界业务执行器；处理成功或可靠持久化交接后再回成功 ACK",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-003-009-LOCK-BAN": {
        "incident_code": "LSN-003 / LSN-009",
        "summary": "开户事务锁 company 行后同步调 Dubbo 超时雪崩；高频归账争抢数据库锁",
        "doc_fix": "全场景禁用显式锁；读路径建有界本地缓存，写路径用版本 CAS / 唯一约束 / 异步消息",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-003-TX-RPC": {
        "incident_code": "LSN-003",
        "summary": "事务内同步调用 Dubbo/HTTP 远程服务导致连接池耗尽与超时雪崩",
        "doc_fix": "将跨服务 RPC 移出本地事务，事务提交后再异步通知下游",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-004-BUILD-UPLOAD": {
        "incident_code": "LSN-004",
        "summary": "本地自测误带 `-u`/`--upload` 触发远端静态资源上传",
        "doc_fix": "本地自测仅用纯本地入口，上传隔离到授权流水线",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-005-TIMEZONE-OVERWRITE": {
        "incident_code": "LSN-005",
        "summary": "回调将日期字符串写回或加减 8 小时破坏 epoch 毫秒契约",
        "doc_fix": "保持 `callRepeat.startTime/endTime` 毫秒数字契约，文本按 `timeMeta.zoneId` 解析一次",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-006-STATE-GUARD": {
        "incident_code": "LSN-006",
        "summary": "以 `hasDialed` 豁免有效期校验导致过期实例被重拨",
        "doc_fix": "首拨和重拨统一走严格 `isAfter` 边界校验",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-007-LOCALE-GUARD": {
        "incident_code": "LSN-007",
        "summary": "全局意图复用地区多语合同且 `fil-PH`/`tl-PH` 异构冲突、逻辑层硬编码语种分支与词表",
        "doc_fix": "复用当前环境已启用 ASR/配置语种枚举，走 `LocaleHelper` 别名映射；语种特化词表与阈值归拢到 `*Registry`/`*Config`/`*Spec` 并接入热更新",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-008-BRANCH-GUARD": {
        "incident_code": "LSN-008",
        "summary": "旁路分支或错将 `release/*` 冲突反向合入/推送到功能分支导致漏发或污染",
        "doc_fix": "核对 `tcsprod`/`sigprod` 基线并收敛回原需求分支；解发布冲突仅在 `release/*` 部署分支进行",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-010-DS-TX-POLLUTION": {
        "incident_code": "LSN-010",
        "summary": "事务内串行跨库调用 `@DS` Mapper 导致连接污染报表不存在",
        "doc_fix": "采样前校验 `!TransactionSynchronizationManager.isActualTransactionActive()`，活跃事务内跳过",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    "LESSON-011-HOTPATH-GATE": {
        "incident_code": "LSN-011",
        "summary": "核心调度热路径无条件穿透执行多时区排程查询",
        "doc_fix": "入口前置环境判定 (`sigprod` vs `tcsprod`) 与 Apollo 灰度开关",
        "owner": "team-core",
        "created_at": "2025-11-01",
    },
    "LESSON-012-ENV-UTIL-REUSE": {
        "incident_code": "LSN-012",
        "summary": "业务类重复注入 `spring.profiles.active` 硬编码环境常量或直接调用原生 Apollo `ConfigService` 而不复用公共工具类",
        "doc_fix": "统一复用项目公共 `EnvUtil` / Apollo 配置工具类，严禁在业务类中多处复制环境判断或原生配置读取代码",
        "owner": "team-core",
        "created_at": "2025-11-15",
    },
    "LEGACY-013-ROCKETMQ-CLIENT-MIX": {
        "incident_code": "中间件",
        "summary": "误引入开源版 `org.apache.rocketmq.client.*`",
        "doc_fix": "统一接入阿里云商业版 `ons-client` 或 `MessageProducer`",
        "owner": "team-core",
        "created_at": "2025-10-01",
    },
    # Java language stack rules
    "LEGACY-001-SYNTAX": {
        "incident_code": "",
        "summary": "`var`, `List/Set/Map.of`, `.toList()`, `.isBlank()`, `record`, `\"\"\"`, Java 9+ API",
        "doc_fix": "降级为 Java 8 兼容语法与 `StringUtils.isBlank`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-002-JAKARTA": {
        "incident_code": "",
        "summary": "`import jakarta.*`, `<groupId>jakarta.*`",
        "doc_fix": "替换为 `javax.*`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-003-JUNIT5": {
        "incident_code": "",
        "summary": "`org.junit.jupiter.*`, `org.powermock.*`, `junit-jupiter`",
        "doc_fix": "纯 JUnit 4 + Mockito 2",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-004-DUBBO": {
        "incident_code": "",
        "summary": "`@DubboReference`, `@DubboService`",
        "doc_fix": "Dubbo 2.7.3 原生 `@Reference` / `@Service`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-005-SQL-INJECTION": {
        "incident_code": "",
        "summary": "MyBatis XML statement `${var}`（放行 `${ew.*}` 与 `<sql>`）",
        "doc_fix": "使用 `#{var}`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-006-MP-SAFETY": {
        "incident_code": "",
        "summary": "MyBatis-Plus `apply()` / `last()` 字符串 `+` 拼接",
        "doc_fix": "占位符传参或标准 QueryWrapper",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-007-REDIS": {
        "incident_code": "",
        "summary": "Redis `keys(\"*\")` 模糊匹配",
        "doc_fix": "精确 Key 或 `SCAN`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-008-DATEFORMAT": {
        "incident_code": "",
        "summary": "`static SimpleDateFormat`",
        "doc_fix": "`DateTimeFormatter` 或 `ThreadLocal`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-009-TEST-RUNNER": {
        "incident_code": "",
        "summary": "`@ExtendWith(SpringExtension.class)`",
        "doc_fix": "`@RunWith(SpringRunner.class)`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-010-DYNAMIC-PROPERTY": {
        "incident_code": "",
        "summary": "`@DynamicPropertySource`",
        "doc_fix": "`ApplicationContextInitializer` + `TestPropertyValues`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-011-MP-INTERCEPTOR": {
        "incident_code": "",
        "summary": "`MybatisPlusInterceptor`, `PaginationInnerInterceptor`",
        "doc_fix": "`PaginationInterceptor`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-012-DUBBO-ALIBABA-MIX": {
        "incident_code": "",
        "summary": "`import com.alibaba.dubbo.*`",
        "doc_fix": "`org.apache.dubbo.*`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-014-SELECT-STAR": {
        "incident_code": "",
        "summary": "`SELECT * FROM`",
        "doc_fix": "显式指定查询列名",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-015-TX-ISOLATION": {
        "incident_code": "",
        "summary": "`@Transactional(isolation = ...)`",
        "doc_fix": "全场景严禁设置隔离级别（不可抑制）",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-015-TX-ROLLBACK": {
        "incident_code": "",
        "summary": "滥用 `readOnly=true`、`propagation=`、缺 `rollbackFor`",
        "doc_fix": "精简事务，必须加写事务时显式 `rollbackFor = Exception.class`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-016-REDIS-TTL": {
        "incident_code": "",
        "summary": "`opsForValue().set(k, v)` / `jedis.set(k, v)` 缺 TTL",
        "doc_fix": "显式设置过期时间",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-017-DUBBO-TIMEOUT": {
        "incident_code": "",
        "summary": "`@Reference` 缺少 `timeout` / `retries`",
        "doc_fix": "显式声明超时与重试次数",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-018-APOLLO-CONFIG": {
        "incident_code": "",
        "summary": "构造器/方法形参 `@Value` 注入（`@Bean` 除外）",
        "doc_fix": "改用成员变量字段 `@Value`",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    "LEGACY-019-PUBSUB-OVERENGINEER": {
        "incident_code": "",
        "summary": "低频配置引入 `RedisMessageListenerContainer` / Redis `MessageListener`",
        "doc_fix": "本地缓存短 TTL (1~5 分钟) 自然失效",
        "owner": "java",
        "created_at": "2025-10-01",
    },
    # Core AI hygiene rules
    "AI-HYGIENE-001-TRIVIAL-TEST": {
        "incident_code": "",
        "summary": "无断言、恒等断言、POJO Getter/Setter/DTO、纯 Mock 自证、单类超量薄弱单测",
        "doc_fix": "仅覆盖核心业务逻辑方法，清理机械铺量与无意义单测（核心算法高断言密度测试类免误报）",
        "owner": "core",
        "created_at": "2025-11-01",
    },
    "AI-HYGIENE-002-REDUNDANT-FALLBACK": {
        "incident_code": "",
        "summary": "空 `catch` 块及单文件 `>= 3` 处 `fallback` 堆积",
        "doc_fix": "清理废弃旧分支，禁止空 `catch`",
        "owner": "core",
        "created_at": "2025-11-01",
    },
    "AI-HYGIENE-003-HARDCODE-ENV": {
        "incident_code": "",
        "summary": "Java/TS/JS 业务代码中硬编码内网 IP 或环境域名 URL",
        "doc_fix": "收口至 Apollo 或环境配置",
        "owner": "core",
        "created_at": "2025-11-01",
    },
    "AI-HYGIENE-004-NEW-DEPENDENCY": {
        "incident_code": "",
        "summary": "`pom.xml` / `package.json` 新增依赖（不随 `--strict` 阻断）",
        "doc_fix": "核查是否可复用既有基建与开源协议",
        "owner": "core",
        "created_at": "2025-11-01",
    },
    "AI-HYGIENE-004-COPYLEFT-LICENSE": {
        "incident_code": "",
        "summary": "显式 `GPL`/`AGPL`/`LGPL` 协议标识",
        "doc_fix": "优先选用 MIT / Apache-2.0 替代库",
        "owner": "core",
        "created_at": "2025-11-01",
    },
    "AI-HYGIENE-005-PROTECT-TESTS": {
        "incident_code": "",
        "summary": "裸 `@Ignore`/`@Disabled`、`Assume.assumeTrue(false)`、`return;`、注释 `// @Test`",
        "doc_fix": "修复测试本体，严禁制造“假绿”",
        "owner": "core",
        "created_at": "2025-11-01",
    },
    "AI-HYGIENE-006-COMMENTED-CODE": {
        "incident_code": "",
        "summary": "连续 ≥3 行疑似被注释掉的代码块（含分号/花括号/控制流语句）",
        "doc_fix": "删除废弃注释代码块（依赖 Git 历史回溯而非保留大段注释代码）",
        "owner": "core",
        "created_at": "2026-11-30",
        "stage": "experimental",
    },
    "AI-HYGIENE-007-DUPLICATE-VARIANT": {
        "incident_code": "",
        "summary": "新增 `*V2`/`*New`/`*Copy`/`*Old`/`*Bak` 副本类或方法且原版仍存在",
        "doc_fix": "直接在原类/原方法演进或重构替换，禁止平行保留多套副本实现",
        "owner": "core",
        "created_at": "2026-11-30",
        "stage": "experimental",
    },
    "AI-HYGIENE-008-STUB-PLACEHOLDER": {
        "incident_code": "",
        "summary": "非测试代码中的 `not implemented` 异常空壳或 `TODO implement` / `placeholder` 占位注释",
        "doc_fix": "补齐真实实现，分期交付范围在方案中显式列出并移除占位代码",
        "owner": "core",
        "created_at": "2026-12-01",
        "stage": "experimental",
    },
    # Core & Java high-confidence static security rules
    "SECURITY-001-HARDCODED-SECRET": {
        "incident_code": "安全红线",
        "summary": "业务代码/配置中硬编码云 AK/SK、API Token、私钥内容或明文密钥字面量",
        "doc_fix": "移除明文凭据并轮换，统一通过 Apollo 加密配置 / KMS / 环境变量注入",
        "owner": "core",
        "created_at": "2026-12-02",
    },
    "SECURITY-002-UNSAFE-DESERIALIZATION": {
        "incident_code": "安全审查",
        "summary": "非测试 Java 代码使用 `ObjectInputStream` / `XMLDecoder` 或开启 Fastjson 全局 `setAutoTypeSupport(true)`",
        "doc_fix": "改用显式类型 JSON 反序列化，禁止开启全局 autoType",
        "owner": "java",
        "created_at": "2026-12-02",
    },
    "SECURITY-003-SPEL-INJECTION": {
        "incident_code": "安全审查",
        "summary": "`SpelExpressionParser` / `parseExpression` 搭配 `StandardEvaluationContext` 存在表达式注入风险",
        "doc_fix": "替换为 `SimpleEvaluationContext.forReadOnlyDataBinding()` 并禁止拼接不可信输入",
        "owner": "java",
        "created_at": "2026-12-02",
    },
}

DESIGN_SIGNAL_METADATA: List[Dict[str, str]] = [
    {
        "id": "DESIGN-001-LAYER-LEAK",
        "severity": "WARN",
        "summary": "逻辑类（非 `*Registry`/`*Config`/`*Spec`/`*Helper`/`*Test`）新增 BCP-47 语种分支或硬编码多语词表/阈值常量",
        "doc_fix": "数据下沉至同包 `*Registry`/`*Config`/`*Spec` 并支持热更新与独立降级",
    },
    {
        "id": "DESIGN-002-LEGACY-BYPASS",
        "severity": "WARN",
        "summary": "Diff 将既有方法调用包裹进新增 `if (...)` 旁路块，或在既有大型类中新增 `private boolean last*/*Authoritative/*Handled` 跨方法隐式标志",
        "doc_fix": "放行路径保持历史主链路零改动、零状态污染；决策通过显式返回值传递",
    },
    {
        "id": "DESIGN-003-HOTPATH-COST",
        "severity": "WARN",
        "summary": "同一文件重复 `Normalizer.normalize(...)`、将重计算提到廉价 `TOO_LONG`/长度早退之前，或将正则/Key匹配放在廉价环境/开关短路判定之前",
        "doc_fix": "保持 O(1) 长度/空值/开关早退在前（如 `isSigEnabled() && isTargetKey(k)`），命中分支后按需延迟计算并复用规范化结果",
    },
    {
        "id": "DESIGN-004-NULL-FAILOPEN",
        "severity": "WARN",
        "summary": "`*Decider`/`*Guard`/`*Filter`/`*Processor`/`*Gate` 中新增 `if (x != null && (<范围>)) { return false; }`（`x == null` 穿透执行）",
        "doc_fix": "若契约要求不确定时 fail-open 放行，改为 `if (x == null || ...)`",
    },
    {
        "id": "DESIGN-005-UNUSED-PRIVATE",
        "severity": "WARN",
        "summary": "Diff 新增的 `private` 方法在当前文件内无任何调用点（排除框架反射注解与序列化钩子）",
        "doc_fix": "确认是否遗漏接入调用，或删除无引用的私有死代码",
    },
    {
        "id": "DESIGN-006-INDENT-NOISE",
        "severity": "WARN",
        "summary": "Diff 中存在 ≥3 行无代码块层级变化的纯缩进/空白噪音改动",
        "doc_fix": "遵守最小 Diff 原则，还原无关行的缩进/格式化变更以降低人工 Review 风险",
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
        "### 一、 团队独有生产事故规则 (`team` 包: `guard_lib/packs/team/`)",
        "",
        "| 事故编号 | 核心原因与历史表现 | 规则码 | 级别 | 生命周期 | 建议替换的架构与正确修复内容 |",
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
            "### 二、 Java 语言专项规则 (`java` 包: `guard_lib/packs/languages/java/legacy_rules.py`)",
            "",
            "| 规则编码 | 级别 | 生命周期 | 拦截对象 | 修复建议 |",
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
            "### 三、 全语言 AI 代码腐化与质量治具规则 (`core` 包: `guard_lib/packs/core/ai_hygiene_rules.py`)",
            "",
            "| 规则编码 | 级别 | 生命周期 | 拦截对象 | 修复建议 |",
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
            "### 四、 高置信度静态安全审查规则 (`core` + `java` 包: `security_rules.py`)",
            "",
            "| 规则编码 | 归属包 | 级别 | 生命周期 | 拦截对象 | 修复建议 |",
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
            "### 五、 编辑期 & 提交前架构与热路径设计信号 (`guard_lib/hygiene/design_signals.py`)",
            "",
            "> 仅针对 Diff 新增/修改行生效（`severity=WARN`，`strict_upgrade=False`，支持 `// guard:ignore <SIGNAL_ID> <原因>`），自动接入 `guard-agent-hook PostToolUse`、`ai-guard --staged` 与 `guard-review diff/packet`。",
            "",
            "| 信号编码 | 级别 | 检测对象 | 修复建议 |",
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

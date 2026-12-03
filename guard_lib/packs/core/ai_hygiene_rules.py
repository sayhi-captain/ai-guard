# -*- coding: utf-8 -*-
"""
Common AI Code Quality & Hygiene Rules (Scope: public)
------------------------------------------------------
Addresses long-running AI coding failure modes:
- AI-HYGIENE-001: Trivial / assertion-free / tautological unit tests
- AI-HYGIENE-002: Redundant fallback accumulation & empty exception swallowing
- AI-HYGIENE-003: Hardcoded environment URLs / private IPs in business Java code
- AI-HYGIENE-004: New dependency / copyleft license check (pom.xml / package.json)
- AI-HYGIENE-005: Protect tests from silent disabling (@Ignore, Assume.assumeTrue(false), commented @Test)
- AI-HYGIENE-006: Commented-out code blocks (>=3 consecutive code-like // lines)
- AI-HYGIENE-007: Duplicate variant classes/methods (*V2/*New/*Copy/*Old/*Bak when original still exists)
- AI-HYGIENE-008: Stub placeholder implementations ("not implemented" throws / "TODO implement" comments)
"""

import os
import re
from typing import Any, Dict, List, Set, Tuple

from guard_lib.core.models import compile_rules
from guard_lib.core.tokenizer import mask_comments


def is_java_test_file(file_path: str) -> bool:
    """Return True if file_path looks like a Java test source file."""
    norm = file_path.replace("\\", "/")
    base = os.path.basename(norm)
    if not base.endswith(".java"):
        return False
    if "/src/test/" in norm or norm.startswith("src/test/"):
        return True
    stem = base[:-5]
    return stem.endswith("Test") or stem.endswith("Tests") or stem.endswith("IT")


def is_java_main_file(file_path: str) -> bool:
    """Return True if file_path is a non-test Java file."""
    return file_path.endswith(".java") and not is_java_test_file(file_path)


def is_non_test_source_file(file_path: str) -> bool:
    """Return True for non-test Java / TS / JS source files."""
    norm = file_path.replace("\\", "/")
    base = os.path.basename(norm).lower()
    if norm.endswith(".java"):
        return not is_java_test_file(norm)
    if any(norm.endswith(ext) for ext in (".ts", ".tsx", ".js")):
        if "/__tests__/" in norm or norm.startswith("__tests__/"):
            return False
        if ".test." in base or ".spec." in base:
            return False
        return True
    return False


def _find_matching_brace(content: str, brace_start: int) -> int:
    """Find matching '}' starting at brace_start '{' with string/char awareness."""
    depth = 0
    in_str = False
    in_char = False
    escape = False
    for i in range(brace_start, len(content)):
        c = content[i]
        if escape:
            escape = False
            continue
        if c == "\\":
            escape = True
            continue
        if not in_char and c == '"':
            in_str = not in_str
            continue
        if not in_str and c == "'":
            in_char = not in_char
            continue
        if not in_str and not in_char:
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return i
    return -1


def extract_junit_test_methods(content: str) -> List[Tuple[int, str, str, str]]:
    """
    Extract (line_no, anno_args, method_header, method_body) for each @Test method
    in masked Java source content.
    """
    results: List[Tuple[int, str, str, str]] = []
    for m in re.finditer(r"@Test\b(?:\s*\(([^)]*)\))?", content):
        anno_args = m.group(1) or ""
        search_start = m.end()
        brace_start = content.find("{", search_start)
        if brace_start == -1 or brace_start - search_start > 300:
            continue
        header = content[search_start:brace_start]
        # Skip if another annotation/class declaration sits abnormally across brace
        if ";" in header:
            continue
        brace_end = _find_matching_brace(content, brace_start)
        if brace_end == -1:
            continue
        line_no = content[: m.start()].count("\n") + 1
        body = content[brace_start + 1 : brace_end]
        results.append((line_no, anno_args, header.strip(), body))
    return results


_ASSERTION_RE = re.compile(
    r"(?:\b(?:assert\w*|verify|fail|andExpect|expect|should\w*)\s*\(|\b(?:Assert|Assertions|MatcherAssert)\.)"
)
_TAUTOLOGY_RE = re.compile(
    r"(?:"
    r"\bassertTrue\s*\(\s*true\s*\)"
    r"|\bassertFalse\s*\(\s*false\s*\)"
    r"|\bassertEquals\s*\(\s*(true|false|\d+|\"[^\"]*\"|'[^']*')\s*,\s*\1\s*\)"
    r"|\bassert(?:Equals|Same)\s*\(\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*,\s*\2\s*\)"
    r"|\bassertEquals\s*\(\s*\d+\s*,\s*\d+\s*[\+\-\*]\s*\d+\s*\)"
    r"|\bassertNotNull\s*\(\s*(?:\"[^\"]*\"|'[^']*'|\d+|true|false)\s*\)"
    r")"
)

_FRAMEWORK_RECEIVERS: Set[str] = {
    "Assert", "Assertions", "MatcherAssert", "Mockito", "ArgumentMatchers", "Matchers",
    "Collections", "Arrays", "Objects", "Lists", "Maps", "Sets", "Optional",
    "String", "Integer", "Long", "BigDecimal", "System", "Math",
}
_FRAMEWORK_METHODS: Set[str] = {
    "fail", "andExpect", "expect", "isEqualTo", "contains", "asList", "singletonList",
    "emptyList", "of", "add", "put", "size", "isEmpty", "valueOf", "values", "name", "ordinal",
}
_POJO_METHOD_RE = re.compile(
    r"^(?:(?:set|get|is|with)[A-Z]\w*|builder|build|toString|equals|hashCode)$"
)
_SETTER_OR_BUILDER_RE = re.compile(r"^(?:(?:set|with)[A-Z]\w*|builder)$")
_GETTER_OR_META_RE = re.compile(r"^(?:(?:get|is)[A-Z]\w*|toString|equals|hashCode)$")
_DATA_TEST_FILE_RE = re.compile(
    r"(?:DTO|VO|Entity|Req|Request|Resp|Response|Constant|Constants|Enum)Tests?\.java$"
)
_DOT_CALL_RE = re.compile(r"\b([a-zA-Z_]\w*)\s*\.\s*([a-zA-Z_]\w*)\s*\(")
_MOCK_WHEN_RE = re.compile(
    r"\bwhen\s*\(\s*([a-zA-Z_]\w*)\s*\."
    r"|\bdo(?:Return|Answer|Throw)\s*\([^)]*\)\s*\.\s*when\s*\(\s*([a-zA-Z_]\w*)\s*\)"
)


def _split_calls_in_body(body: str) -> Tuple[List[str], List[str]]:
    """Return (pojo_calls, business_calls) excluding assertions and JDK/Mockito helpers."""
    pojo_calls: List[str] = []
    business_calls: List[str] = []
    for m in _DOT_CALL_RE.finditer(body):
        recv, mname = m.group(1), m.group(2)
        if recv in _FRAMEWORK_RECEIVERS:
            continue
        if mname in _FRAMEWORK_METHODS or mname.startswith(("assert", "should")) or mname == "verify":
            continue
        if _POJO_METHOD_RE.match(mname):
            pojo_calls.append(mname)
        else:
            business_calls.append(f"{recv}.{mname}")
    return pojo_calls, business_calls


def _is_pojo_only_test_body(body: str) -> bool:
    """Detect tests that only construct POJOs/DTOs and assert getters/setters/toString."""
    if re.search(r"\b(?:if|for|while|switch)\b", body):
        return False
    pojo_calls, business_calls = _split_calls_in_body(body)
    if business_calls or not pojo_calls:
        return False
    has_setter_or_builder = any(_SETTER_OR_BUILDER_RE.match(c) for c in pojo_calls)
    has_object_meta = any(c in ("toString", "equals", "hashCode") for c in pojo_calls)
    has_getter_or_meta = any(_GETTER_OR_META_RE.match(c) for c in pojo_calls)
    if not (has_setter_or_builder or has_object_meta):
        return False
    return has_getter_or_meta or bool(re.search(r"\bnew\s+[A-Z]\w*\s*\(", body))


def _is_mock_self_test_body(body: str) -> bool:
    """Detect tests that stub a mock and only invoke/assert that mock itself without calling real SUT."""
    mocked_receivers: Set[str] = set()
    for m in _MOCK_WHEN_RE.finditer(body):
        recv = m.group(1) or m.group(2)
        if recv and recv not in _FRAMEWORK_RECEIVERS:
            mocked_receivers.add(recv)
    if not mocked_receivers:
        return False

    if re.search(r"\bnew\s+[A-Z]\w*\s*\([^)]*\)\s*\.", body):
        return False

    seen_non_framework: Set[str] = set()
    for m in _DOT_CALL_RE.finditer(body):
        recv, mname = m.group(1), m.group(2)
        if recv in _FRAMEWORK_RECEIVERS:
            continue
        if mname in _FRAMEWORK_METHODS or mname.startswith(("assert", "should")) or mname == "verify":
            continue
        seen_non_framework.add(recv)
    return bool(seen_non_framework) and seen_non_framework <= mocked_receivers


def check_trivial_tests(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """AI-HYGIENE-001 专检: 识别无断言、恒等断言、POJO Getter/Setter、纯 Mock 自证与爆量低价值单测"""
    if not is_java_test_file(file_path):
        return []

    violations: List[Tuple[int, str, str]] = []
    methods = extract_junit_test_methods(content)
    all_zero_business = bool(methods)

    for line_no, anno_args, header, body in methods:
        if re.search(r"\bexpected\s*=", anno_args):
            all_zero_business = False
            continue

        _pojo, biz = _split_calls_in_body(body)
        if biz:
            all_zero_business = False

        snippet = header.splitlines()[0][:80] if header else "@Test"
        if not _ASSERTION_RE.search(body):
            violations.append(
                (
                    line_no,
                    snippet,
                    "【测试瘦身告警】检测到 @Test 方法体缺少任何断言 (assert*/verify/fail)，属于无校验机械测试",
                )
            )
            continue

        tm = _TAUTOLOGY_RE.search(body)
        if tm:
            taut_line = line_no + body[: tm.start()].count("\n")
            violations.append(
                (
                    taut_line,
                    tm.group(0),
                    "【测试瘦身告警】检测到常量恒等断言 (如 assertTrue(true) / assertEquals(1, 1))，不验证任何真实业务逻辑",
                )
            )
            continue

        if _is_pojo_only_test_body(body):
            violations.append(
                (
                    line_no,
                    snippet,
                    "【测试瘦身告警】检测到仅验证 Getter/Setter/Builder/toString 等 POJO 属性存取的无意义单测，请仅覆盖含真实业务逻辑的核心方法",
                )
            )
            continue

        if _is_mock_self_test_body(body):
            violations.append(
                (
                    line_no,
                    snippet,
                    "【测试瘦身告警】检测到仅对 Mock 对象自身打桩并断言返回值的自证单测（未调用真实被测业务对象），请删除或改为验证核心业务方法",
                )
            )

    if methods and all_zero_business and _DATA_TEST_FILE_RE.search(os.path.basename(file_path)) and not violations:
        first_ln, _a, first_hdr, _b = methods[0]
        violations.append(
            (
                first_ln,
                first_hdr.splitlines()[0][:80] if first_hdr else "@Test",
                "【测试瘦身告警】检测到纯 DTO/VO/Entity/常量枚举测试类未调用任何真实业务逻辑，请清理此类无意义单测",
            )
        )

    total_lines = len(content.splitlines())
    if len(methods) > 15:
        anchor_ln, _a, anchor_hdr, _b = methods[15]
        violations.append(
            (
                anchor_ln,
                anchor_hdr.splitlines()[0][:80] if anchor_hdr else "@Test",
                f"【测试瘦身告警】单测试类包含 {len(methods)} 个 @Test（{total_lines} 行），疑似铺量写无意义单测；请仅保留核心业务逻辑与关键边界用例，清理机械排列组合测试",
            )
        )
    elif total_lines > 400 and len(methods) >= 10:
        assertion_counts = [len(_ASSERTION_RE.findall(body)) for _ln, _a, _hdr, body in methods]
        avg_assertions = sum(assertion_counts) / float(len(methods))
        numbered_methods = sum(
            1 for _ln, _a, hdr, _b in methods if re.search(r"\btest\w*\d+\s*\(", hdr)
        )
        if avg_assertions < 2.0 or numbered_methods >= 6:
            anchor_ln, _a, anchor_hdr, _b = methods[-1]
            violations.append(
                (
                    anchor_ln,
                    anchor_hdr.splitlines()[0][:80] if anchor_hdr else "@Test",
                    f"【测试瘦身告警】单测试类包含 {len(methods)} 个 @Test（{total_lines} 行，均值断言 {avg_assertions:.1f}），疑似机械铺量单测；请仅保留核心业务逻辑与关键边界用例",
                )
            )

    return violations


def check_redundant_fallback(file_path: str, content: str) -> List[Tuple[int, str, str]]:
    """AI-HYGIENE-002 专检: 空 catch 吞异常与单文件内过度堆叠 fallback 逻辑"""
    if not any(file_path.endswith(ext) for ext in [".java", ".ts", ".tsx", ".js"]):
        return []

    violations: List[Tuple[int, str, str]] = []

    # 1. Empty catch block
    for m in re.finditer(r"\bcatch\s*\([^)]+\)\s*\{\s*\}", content):
        line_no = content[: m.start()].count("\n") + 1
        snippet = m.group(0).replace("\n", " ")[:80]
        violations.append(
            (
                line_no,
                snippet,
                "【冗余兜底告警】检测到空 catch 块吞掉异常，应明确记录日志、上抛或说明补偿策略",
            )
        )

    # 2. Excessive fallback symbols in a single file (>= 3 distinct occurrences)
    fallback_matches = list(
        re.finditer(
            r"\b([a-zA-Z0-9_]*(?:fallback|Fallback|legacyFallback|compatFallback)[a-zA-Z0-9_]*)\s*(?:\(|=|:)",
            content,
        )
    )
    if len(fallback_matches) >= 3:
        m = fallback_matches[2]
        line_no = content[: m.start()].count("\n") + 1
        violations.append(
            (
                line_no,
                m.group(1),
                f"【冗余兜底告警】单文件内出现 {len(fallback_matches)} 处 fallback 相关逻辑，请检查是否存在 AI 迭代残留的废弃旧实现",
            )
        )

    return violations


def check_disabled_tests(file_path: str, raw_content: str) -> List[Tuple[int, str, str]]:
    """AI-HYGIENE-005 专检: 防止 AI 通过禁用/注释单测实现“假绿”"""
    if not is_java_test_file(file_path):
        return []

    violations: List[Tuple[int, str, str]] = []
    masked = mask_comments(file_path, raw_content)

    # 1. Bare @Ignore / @Disabled without non-empty explanation string
    for m in re.finditer(r"@(?:Ignore|Disabled)\b(?!\s*\(\s*\"[^\"]+\"\s*\))", masked):
        line_no = masked[: m.start()].count("\n") + 1
        snippet = raw_content.splitlines()[line_no - 1].strip()[:80]
        violations.append(
            (
                line_no,
                snippet,
                "【防假绿告警】严禁无原因禁用单元测试 (@Ignore/@Disabled 必须附带工单或原因说明)",
            )
        )

    # 2. Always-false Assume
    for m in re.finditer(r"\bAssume\.assume(?:True\s*\(\s*false|False\s*\(\s*true)\s*\)", masked):
        line_no = masked[: m.start()].count("\n") + 1
        violations.append(
            (
                line_no,
                m.group(0),
                "【防假绿告警】检测到恒假 Assume 条件跳过测试，请修正测试或移除死用例",
            )
        )

    # 3. @Test method immediately returning
    for line_no, _anno, header, body in extract_junit_test_methods(masked):
        stripped_body = body.strip()
        if stripped_body.startswith("return;"):
            violations.append(
                (
                    line_no,
                    header[:80] if header else "@Test",
                    "【防假绿告警】检测到 @Test 方法首行直接 return; 跳过执行",
                )
            )

    # 4. Commented-out @Test
    for idx, line in enumerate(raw_content.splitlines(), 1):
        if re.search(r"//\s*@Test\b", line):
            violations.append(
                (
                    idx,
                    line.strip()[:80],
                    "【防假绿告警】检测到被注释掉的 @Test 用例，请恢复验证或彻底清理无用测试",
                )
            )

    return violations


_COMMENT_CODE_LINE_RE = re.compile(
    r"(?:;\s*$|\{\s*$|^\s*\}\s*(?:else\b|catch\b|finally\b)?\s*$|"
    r"^(?:return|if|else|for|while|switch|try|catch|throw|public|private|protected|"
    r"final|static|const|let|var|import|export|function)\b.*(?:[;{}()]|=)|"
    r"^[a-zA-Z_][\w.]*\s*\([^)]*\)\s*;?\s*$|"
    r"^[a-zA-Z_][\w.]*\s*=\s*.+;\s*$)"
)
_COMMENT_IGNORE_MARKERS = ("guard:ignore", "expect:", "ok:", "http://", "https://", "TODO", "FIXME", "NOTE:")


def check_commented_code_blocks(file_path: str, raw_content: str) -> List[Tuple[int, str, str]]:
    """AI-HYGIENE-006: Detect >= 3 consecutive code-like // commented lines."""
    violations: List[Tuple[int, str, str]] = []
    run_start = 0
    run_count = 0
    first_snippet = ""

    for idx, line in enumerate(raw_content.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("//") and not stripped.startswith("///"):
            body = stripped[2:].strip()
            is_code = (
                bool(body)
                and not any(mk in body for mk in _COMMENT_IGNORE_MARKERS)
                and not re.match(r"^[-=*#]+$", body)
                and bool(_COMMENT_CODE_LINE_RE.search(body))
            )
            if is_code:
                if run_count == 0:
                    run_start = idx
                    first_snippet = stripped[:80]
                run_count += 1
                continue

        if run_count >= 3:
            violations.append(
                (
                    run_start,
                    first_snippet,
                    f"【AI 冗余代码告警】检测到连续 {run_count} 行疑似被注释掉的代码块，请清理废弃代码而非保留大段注释",
                )
            )
        run_count = 0

    if run_count >= 3:
        violations.append(
            (
                run_start,
                first_snippet,
                f"【AI 冗余代码告警】检测到连续 {run_count} 行疑似被注释掉的代码块，请清理废弃代码而非保留大段注释",
            )
        )
    return violations


_NOT_DONE_WORDS = r"(?:not\s+(?:yet\s+)?implemented|stub|placeholder|未实现|待实现|暂未实现)"
_STUB_WORDS = r"(?:" + _NOT_DONE_WORDS + r"|todo|fixme)"
_STUB_THROW_RE = re.compile(
    r"\bthrow\s+new\s+(?:"
    r"NotImplementedException\s*\(\s*(?:\"[^\"]*\")?\s*\)"
    r"|(?:UnsupportedOperationException|IllegalStateException|RuntimeException|Error)"
    r"\s*\(\s*[\"'`][^\"'`]*" + _STUB_WORDS + r"[^\"'`]*[\"'`]\s*\)"
    r")",
    re.IGNORECASE,
)
_STUB_COMMENT_RE = re.compile(
    r"(?://|/\*+|^\s*\*)\s*(?:"
    r"(?:TODO|FIXME)\b[:\s\-]*(?:implement|impl\b|fill\s+in|stub|实现|补充|待实现)"
    r"|" + _NOT_DONE_WORDS + r"\b"
    r")",
    re.IGNORECASE,
)


def check_stub_placeholders(file_path: str, raw_content: str) -> List[Tuple[int, str, str]]:
    """AI-HYGIENE-008: detect shell implementations left behind by an AI (stub throws / 'TODO implement')."""
    violations: List[Tuple[int, str, str]] = []
    for idx, line in enumerate(raw_content.splitlines(), 1):
        if _STUB_THROW_RE.search(line):
            kind = "抛出“未实现”异常的空壳方法"
        elif _STUB_COMMENT_RE.search(line):
            kind = "“TODO implement / not implemented / placeholder”占位注释"
        else:
            continue
        violations.append(
            (
                idx,
                line.strip()[:80],
                f"【AI 空壳占位告警】检测到{kind}，功能尚未真正落地；请补齐实现，或在验收前明确剔除该范围",
            )
        )
    return violations


_VARIANT_SUFFIX_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]{2,}?)(V[2-9]|New|Copy|Old|Bak)$")
_METHOD_DECL_VARIANT_RE = re.compile(
    r"(?:(?:public|protected|private)\s+(?:static\s+)?(?:final\s+)?(?:<[^>]+>\s+)?[A-Za-z_][\w<>\[\].,\s?]*\s+|"
    r"(?:export\s+)?(?:async\s+)?function\s+)"
    r"([a-zA-Z_][A-Za-z0-9_]+)\s*\("
)


def check_duplicate_variants(file_path: str, masked_content: str) -> List[Tuple[int, str, str]]:
    """
    AI-HYGIENE-007: Detect *V2/*New/*Copy/*Old/*Bak files or methods when the original sibling still exists.
    """
    violations: List[Tuple[int, str, str]] = []
    base = os.path.basename(file_path)
    stem, ext = os.path.splitext(base)

    # 1. File/Class variant check: only warn if original sibling file exists in same dir
    m_file = _VARIANT_SUFFIX_RE.match(stem)
    if m_file:
        orig_stem = m_file.group(1)
        parent = os.path.dirname(file_path)
        orig_path = os.path.join(parent, f"{orig_stem}{ext}") if parent else f"{orig_stem}{ext}"
        if os.path.isfile(orig_path):
            violations.append(
                (
                    1,
                    base,
                    f"【副本文件告警】检测到变体文件 `{base}`，而原版 `{orig_stem}{ext}` 仍存在，疑似 AI 平行复制未收敛",
                )
            )

    # 2. Method variant check within the same file: only warn if original method exists in same file
    declared_methods: Dict[str, int] = {}
    for m in _METHOD_DECL_VARIANT_RE.finditer(masked_content):
        mname = m.group(1)
        if mname not in declared_methods:
            declared_methods[mname] = masked_content[: m.start()].count("\n") + 1

    for mname, line_no in declared_methods.items():
        mv = _VARIANT_SUFFIX_RE.match(mname)
        if mv:
            orig_m = mv.group(1)
            if orig_m in declared_methods:
                violations.append(
                    (
                        line_no,
                        f"{mname}(...)",
                        f"【副本方法告警】检测到平行变体方法 `{mname}()`，而同文件原方法 `{orig_m}()` 仍存在，请直接演进原实现并清理旧副本",
                    )
                )

    return violations


_RAW_RULES: List[Dict[str, Any]] = [
    {
        "id": "AI-HYGIENE-001-TRIVIAL-TEST",
        "name": "低价值/POJO/Mock自证/爆量单测检测 (测试瘦身)",
        "severity": "WARN",
        "file_types": [".java"],
        "applies_to_file": is_java_test_file,
        "patterns": [],
        "checker": check_trivial_tests,
        "fix": "仅对含真实业务逻辑的核心方法编写精简单测；清理无断言、恒等断言、Getter/Setter/DTO、纯 Mock 自证及机械铺量用例。",
    },
    {
        "id": "AI-HYGIENE-002-REDUNDANT-FALLBACK",
        "name": "空 catch 吞异常与冗余 fallback 堆积检测",
        "severity": "WARN",
        "file_types": [".java", ".ts", ".tsx", ".js"],
        "patterns": [],
        "checker": check_redundant_fallback,
        "fix": "移除不再使用的旧版 fallback 兜底逻辑，禁止空 catch 块静默吞异常。",
    },
    {
        "id": "AI-HYGIENE-003-HARDCODE-ENV",
        "name": "业务代码硬编码内网 IP 或环境 URL",
        "severity": "WARN",
        "file_types": [".java", ".ts", ".tsx", ".js"],
        "applies_to_file": is_non_test_source_file,
        "ignore_logger_context": True,
        "patterns": [
            (
                r"""(['"])(?:https?://)?(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})(?::\d+)?(?:/[^'"\s]*)?\1""",
                "【防硬编码告警】检测到业务代码中硬编码内网 IP 地址，环境迁移或容器化部署极易故障",
            ),
            (
                r"""(['"])https?://(?!(?:localhost|127\.0\.0\.1|0\.0\.0\.0|example\.com|www\.w3\.org|schemas\.|xmlns\.|java\.sun\.com|www\.springframework\.org|maven\.apache\.org|apache\.org)\b)[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?::\d+)?(?:/[^'"\s]*)?\1""",
                "【防硬编码告警】检测到业务代码中硬编码 HTTP/HTTPS 环境域名 URL，请收口到 Apollo 或环境配置",
            ),
        ],
        "fix": "将环境相关 URL/IP 收口至 Apollo 配置、环境变量或统一常量配置中心，避免多环境硬编码。",
    },
    {
        "id": "AI-HYGIENE-004-NEW-DEPENDENCY",
        "name": "新增第三方依赖复用与协议核查提醒",
        "severity": "WARN",
        "strict_upgrade": False,
        "file_types": ["pom.xml", "package.json"],
        "patterns": [
            (
                r"(?s)<dependency>\s*<groupId>",
                "【依赖治理提醒】检测到修改/新增 Maven 依赖：请确认是否已充分复用现有基建组件，并核查开源协议兼容性 (MIT/Apache vs GPL/AGPL)",
            ),
            (
                r'"(?:dependencies|devDependencies)"\s*:',
                "【依赖治理提醒】检测到修改前端依赖清单：请确认复用既有依赖并核查开源协议",
            ),
        ],
        "fix": "优先复用现有成熟依赖与工具类；确认新增依赖 License 允许商用且与 Java 8 / Spring Boot 2.1.x 兼容。",
    },
    {
        "id": "AI-HYGIENE-004-COPYLEFT-LICENSE",
        "name": "传染性开源协议 (GPL/AGPL/LGPL) 告警",
        "severity": "WARN",
        "strict_upgrade": True,
        "file_types": ["pom.xml", "package.json"],
        "patterns": [
            (
                r"(?i)\b(?:AGPL|GPL-[23]|LGPL)\b",
                "【开源协议合规告警】检测到 GPL/AGPL/LGPL 传染性协议标识，商用闭源项目引入需架构/法务确认",
            ),
        ],
        "fix": "优先选择 MIT / Apache-2.0 / BSD 协议的成熟替代方案。",
    },
    {
        "id": "AI-HYGIENE-005-PROTECT-TESTS",
        "name": "测试完整性保护 (禁止无故禁用/跳过/注释 @Test)",
        "severity": "WARN",
        "file_types": [".java"],
        "applies_to_file": is_java_test_file,
        "use_raw_content": True,
        "patterns": [],
        "checker": check_disabled_tests,
        "fix": "修复失败用例本身或移除已废弃逻辑的测试，禁止通过 @Ignore / return / 注释 @Test 制造构建假绿。",
    },
    {
        "id": "AI-HYGIENE-006-COMMENTED-CODE",
        "name": "注释掉的代码块堆积检测 (>=3 行连续代码注释)",
        "severity": "WARN",
        "strict_upgrade": False,
        "file_types": [".java", ".ts", ".tsx", ".js"],
        "use_raw_content": True,
        "patterns": [],
        "checker": check_commented_code_blocks,
        "fix": "直接删除废弃代码块并依赖 Git 历史回溯，避免注释代码污染阅读与 AI 上下文。",
    },
    {
        "id": "AI-HYGIENE-007-DUPLICATE-VARIANT",
        "name": "平行副本类/方法命名检测 (*V2/*New/*Copy/*Old/*Bak)",
        "severity": "WARN",
        "strict_upgrade": False,
        "file_types": [".java", ".ts", ".tsx", ".js"],
        "applies_to_file": is_non_test_source_file,
        "patterns": [],
        "checker": check_duplicate_variants,
        "fix": "直接在原类/原方法演进或完成替换后删除旧版，禁止平行保留多套副本实现。",
    },
    {
        "id": "AI-HYGIENE-008-STUB-PLACEHOLDER",
        "name": "空壳占位实现检测 (not implemented 异常 / TODO implement 占位)",
        "severity": "WARN",
        "strict_upgrade": False,
        "file_types": [".java", ".ts", ".tsx", ".js"],
        "applies_to_file": is_non_test_source_file,
        "use_raw_content": True,
        "patterns": [],
        "checker": check_stub_placeholders,
        "fix": "补齐真实实现；确需分期交付的范围请在方案中显式列出并移除占位代码，禁止带着空壳宣称完成。",
    },
]

AI_HYGIENE_RULES = compile_rules(_RAW_RULES, pack_name="core")

CORE_HYGIENE_UNSUPPRESSIBLE_RULES: Set[str] = set()
CORE_HYGIENE_FROZEN_RULES: Set[str] = set()

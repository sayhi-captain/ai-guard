# -*- coding: utf-8 -*-
"""Tokenizer-based comment masking and logging/exception context detection."""

import re


def mask_comments_c_style(content: str) -> str:
    """Java / TypeScript / JavaScript / TSX 分词屏蔽 (置换注释为空格，保留换行符与字符绝对偏移)"""
    out = []
    i = 0
    n = len(content)
    STATE_CODE = 0
    STATE_STRING = 1
    STATE_CHAR = 2
    STATE_LINE_COMMENT = 3
    STATE_BLOCK_COMMENT = 4
    STATE_TEMPLATE = 5
    state = STATE_CODE

    while i < n:
        c = content[i]
        if state == STATE_CODE:
            if c == '"':
                state = STATE_STRING
                out.append(c)
                i += 1
            elif c == "'":
                state = STATE_CHAR
                out.append(c)
                i += 1
            elif c == "`":
                state = STATE_TEMPLATE
                out.append(c)
                i += 1
            elif c == "/" and i + 1 < n and content[i + 1] == "/":
                state = STATE_LINE_COMMENT
                out.append(" ")
                out.append(" ")
                i += 2
            elif c == "/" and i + 1 < n and content[i + 1] == "*":
                state = STATE_BLOCK_COMMENT
                out.append(" ")
                out.append(" ")
                i += 2
            else:
                out.append(c)
                i += 1
        elif state == STATE_STRING:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(content[i + 1])
                i += 2
            elif c == '"':
                state = STATE_CODE
                i += 1
            else:
                i += 1
        elif state == STATE_CHAR:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(content[i + 1])
                i += 2
            elif c == "'":
                state = STATE_CODE
                i += 1
            else:
                i += 1
        elif state == STATE_TEMPLATE:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(content[i + 1])
                i += 2
            elif c == "`":
                state = STATE_CODE
                i += 1
            else:
                i += 1
        elif state == STATE_LINE_COMMENT:
            if c == "\n":
                state = STATE_CODE
                out.append("\n")
            else:
                out.append(" ")
            i += 1
        elif state == STATE_BLOCK_COMMENT:
            if c == "*" and i + 1 < n and content[i + 1] == "/":
                state = STATE_CODE
                out.append(" ")
                out.append(" ")
                i += 2
            elif c == "\n":
                out.append("\n")
                i += 1
            else:
                out.append(" ")
                i += 1
    return "".join(out)


def mask_comments_sql_style(content: str) -> str:
    """SQL 分词屏蔽 (理解单引号字符串与转义符、--单行注释、/*块注释*/)"""
    out = []
    i = 0
    n = len(content)
    STATE_CODE = 0
    STATE_SQ = 1
    STATE_DQ = 2
    STATE_LINE_COMMENT = 3
    STATE_BLOCK_COMMENT = 4
    state = STATE_CODE

    while i < n:
        c = content[i]
        if state == STATE_CODE:
            if c == "'":
                state = STATE_SQ
                out.append(c)
                i += 1
            elif c == '"':
                state = STATE_DQ
                out.append(c)
                i += 1
            elif c == "-" and i + 1 < n and content[i + 1] == "-":
                state = STATE_LINE_COMMENT
                out.append(" ")
                out.append(" ")
                i += 2
            elif c == "/" and i + 1 < n and content[i + 1] == "*":
                state = STATE_BLOCK_COMMENT
                out.append(" ")
                out.append(" ")
                i += 2
            else:
                out.append(c)
                i += 1
        elif state == STATE_SQ:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(content[i + 1])
                i += 2
            elif c == "'":
                if i + 1 < n and content[i + 1] == "'":
                    out.append(content[i + 1])
                    i += 2
                else:
                    state = STATE_CODE
                    i += 1
            else:
                i += 1
        elif state == STATE_DQ:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(content[i + 1])
                i += 2
            elif c == '"':
                state = STATE_CODE
                i += 1
            else:
                i += 1
        elif state == STATE_LINE_COMMENT:
            if c == "\n":
                state = STATE_CODE
                out.append("\n")
            else:
                out.append(" ")
            i += 1
        elif state == STATE_BLOCK_COMMENT:
            if c == "*" and i + 1 < n and content[i + 1] == "/":
                state = STATE_CODE
                out.append(" ")
                out.append(" ")
                i += 2
            elif c == "\n":
                out.append("\n")
                i += 1
            else:
                out.append(" ")
                i += 1
    return "".join(out)


def mask_comments_sh_style(content: str) -> str:
    """Shell / Python / YAML 分词屏蔽 (理解双引号、单引号与 # 注释)"""
    out = []
    i = 0
    n = len(content)
    STATE_CODE = 0
    STATE_SQ = 1
    STATE_DQ = 2
    STATE_COMMENT = 3
    state = STATE_CODE

    while i < n:
        c = content[i]
        if state == STATE_CODE:
            if c == "'":
                state = STATE_SQ
                out.append(c)
                i += 1
            elif c == '"':
                state = STATE_DQ
                out.append(c)
                i += 1
            elif c == "#":
                state = STATE_COMMENT
                out.append(" ")
                i += 1
            else:
                out.append(c)
                i += 1
        elif state == STATE_SQ:
            out.append(c)
            if c == "'":
                state = STATE_CODE
            i += 1
        elif state == STATE_DQ:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(content[i + 1])
                i += 2
            elif c == '"':
                state = STATE_CODE
                i += 1
            else:
                i += 1
        elif state == STATE_COMMENT:
            if c == "\n":
                state = STATE_CODE
                out.append("\n")
            else:
                out.append(" ")
            i += 1
    return "".join(out)


def mask_comments(file_path: str, content: str) -> str:
    """
    分词屏蔽入口: 仅置换真正的注释内容为空格，字符偏移与行号完全一致。
    字符串字面量内部的 http://...、/api/*、echo "#" 得到完整保护。
    """
    if file_path.endswith(".xml") or file_path.endswith(".html") or file_path.endswith(".svg"):
        def replacer(match):
            s = match.group(0)
            return "".join("\n" if c == "\n" else " " for c in s)
        return re.sub(r"<!--[\s\S]*?-->", replacer, content)

    if any(file_path.endswith(ext) for ext in [".java", ".ts", ".tsx", ".js"]):
        return mask_comments_c_style(content)

    if file_path.endswith(".sql"):
        return mask_comments_sql_style(content)

    if any(file_path.endswith(ext) for ext in [".sh", ".bash", ".yml", ".yaml", ".py"]):
        return mask_comments_sh_style(content)

    return content


def is_logger_or_exception_context(line: str) -> bool:
    """判定当前代码行是否属于日志打印、异常抛出或控制台输出"""
    if re.search(r"\b(?:log|logger|LOGGER)\s*\.\s*(?:trace|debug|info|warn|error)\b", line):
        return True
    if re.search(r"\bthrow\s+new\s+[a-zA-Z0-9_]*Exception\b", line):
        return True
    if re.search(r"\bSystem\.(?:out|err)\.print", line):
        return True
    return False

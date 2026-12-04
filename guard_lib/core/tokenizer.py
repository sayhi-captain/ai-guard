# -*- coding: utf-8 -*-
"""Tokenizer-based comment masking and logging/exception context detection."""

import re


def mask_comments_c_style(content: str) -> str:
    """Mask comments in C-style languages (Java/TS/JS/TSX) with spaces, preserving newlines and offsets."""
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
    """Mask SQL comments (-- line and /* block */) while respecting single/double-quoted strings."""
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
    """Mask # comments in Shell/Python/YAML while respecting single and double-quoted strings."""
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
    Comment-masking entrypoint: replace only actual comments with spaces while keeping
    exact character offsets and line numbers. Preserves strings like http://..., /api/*, echo "#".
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
    """Return True if the line is a logging statement, exception throw, or console print."""
    if re.search(r"\b(?:log|logger|LOGGER)\s*\.\s*(?:trace|debug|info|warn|error)\b", line):
        return True
    if re.search(r"\bthrow\s+new\s+[a-zA-Z0-9_]*Exception\b", line):
        return True
    if re.search(r"\bSystem\.(?:out|err)\.print", line):
        return True
    return False

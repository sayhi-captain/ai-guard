# -*- coding: utf-8 -*-
"""
Content-Based Duplicate Code Detector (D1)
------------------------------------------
Detects copy-pasted functions/methods by normalized content hash rather than filename:
- Python (.py): AST structure normalization (variable-name-invariant)
- Java / TS / JS: Comment-stripped token-normalized method body hashing
Zero third-party dependencies (100% Python stdlib).
"""

import ast
from collections import defaultdict
import hashlib
import os
import re
from typing import Any, Dict, List, Set

from guard_lib.core.git_utils import (
    GLOBAL_TOOL_DIRS,
    ROOT_BUILD_DIRS,
    is_guard_fixture_path,
    is_ignored,
    load_guardignore,
)
from guard_lib.core.safe_mode import fail_open
from guard_lib.core.tokenizer import mask_comments

_JAVA_METHOD_HEADER_RE = re.compile(
    r"(?:public|protected|private)\s+(?:static\s+)?(?:final\s+)?(?:synchronized\s+)?"
    r"(?:<[^>]+>\s+)?[A-Za-z_][\w<>\[\].,\s?]*\s+([a-zA-Z_]\w*)\s*\([^;{]*\)\s*(?:throws\s+[\w.,\s]+)?\{"
)
_TS_FUNC_HEADER_RE = re.compile(
    r"(?:export\s+)?(?:async\s+)?function\s+([a-zA-Z_]\w*)\s*\([^;{]*\)\s*(?::\s*[^\{;]+)?\{"
)
_TOKEN_RE = re.compile(r"[A-Za-z_]\w*|\d+(?:\.\d+)?|==|!=|<=|>=|&&|\|\||[^\s]")
_KEYWORDS: Set[str] = {
    "if", "else", "for", "while", "do", "switch", "case", "default", "break", "continue",
    "return", "try", "catch", "finally", "throw", "throws", "new", "null", "true", "false",
    "this", "super", "final", "static", "void", "int", "long", "boolean", "double", "float",
    "char", "byte", "short", "const", "let", "var", "async", "await", "function", "typeof",
    "instanceof", "undefined", "of", "in", "as",
}


class _AstNormalizer(ast.NodeTransformer):
    """Strip docstrings and canonicalize local argument/variable identifiers for AST hashing."""

    def __init__(self) -> None:
        self._var_map: Dict[str, str] = {}

    def _alias(self, name: str) -> str:
        if name not in self._var_map:
            self._var_map[name] = f"v{len(self._var_map)}"
        return self._var_map[name]

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        node.name = "fn"
        if (
            node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            node.body = node.body[1:]
        return self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        node.name = "fn"
        if (
            node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            node.body = node.body[1:]
        return self.generic_visit(node)

    def visit_arg(self, node: ast.arg) -> ast.AST:
        node.arg = self._alias(node.arg)
        node.annotation = None
        return node

    def visit_Name(self, node: ast.Name) -> ast.AST:
        # Preserve builtin/module calls if stored/loaded? Canonicalize local names in args/stores
        if isinstance(node.ctx, (ast.Store, ast.Del)) or node.id in self._var_map:
            node.id = self._alias(node.id)
        return node


def _extract_python_function_hashes(
    rel_path: str, source: str, min_lines: int = 4
) -> List[Dict[str, Any]]:
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError as exc:
        fail_open(f"content_dedup.py_parse:{rel_path}", exc)
        return []

    items: List[Dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        start_ln = getattr(node, "lineno", 1)
        end_ln = getattr(node, "end_lineno", start_ln)
        span = end_ln - start_ln + 1
        if span < min_lines:
            continue

        orig_name = node.name
        # Copy via re-parsing slice is safer than mutating shared AST
        lines = source.splitlines()
        func_src = "\n".join(lines[start_ln - 1 : end_ln])
        # Dedent if nested method
        indent = len(lines[start_ln - 1]) - len(lines[start_ln - 1].lstrip(" ")) if start_ln - 1 < len(lines) else 0
        if indent > 0:
            func_src = "\n".join(
                ln[indent:] if ln.startswith(" " * indent) else ln
                for ln in func_src.splitlines()
            )
        try:
            sub_tree = ast.parse(func_src)
        except SyntaxError:
            continue
        if not sub_tree.body:
            continue
        norm_fn = _AstNormalizer().visit(sub_tree.body[0])
        if not getattr(norm_fn, "body", None):
            continue
        dumped = ast.dump(norm_fn, include_attributes=False)
        if len(dumped) < 120:
            continue
        digest = hashlib.sha1(dumped.encode("utf-8")).hexdigest()[:16]
        items.append(
            {
                "hash": f"py:{digest}",
                "lang": "python",
                "file": rel_path,
                "name": orig_name,
                "line_no": start_ln,
                "lines": span,
            }
        )
    return items


def _find_matching_brace(content: str, brace_start: int) -> int:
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


def _normalize_c_like_body(body: str) -> str:
    tokens = _TOKEN_RE.findall(body)
    ident_map: Dict[str, str] = {}
    out: List[str] = []
    for tok in tokens:
        if tok[0].isalpha() or tok[0] == "_":
            if tok in _KEYWORDS:
                out.append(tok)
            else:
                if tok not in ident_map:
                    ident_map[tok] = f"ID{len(ident_map)}"
                out.append(ident_map[tok])
        else:
            out.append(tok)
    return " ".join(out)


def _extract_brace_method_hashes(
    rel_path: str, source: str, lang: str, min_lines: int = 5
) -> List[Dict[str, Any]]:
    masked = mask_comments(rel_path, source)
    header_re = _JAVA_METHOD_HEADER_RE if lang == "java" else _TS_FUNC_HEADER_RE
    items: List[Dict[str, Any]] = []
    for m in header_re.finditer(masked):
        mname = m.group(1)
        if mname in ("if", "for", "while", "switch", "catch", "synchronized"):
            continue
        brace_start = m.end() - 1
        brace_end = _find_matching_brace(masked, brace_start)
        if brace_end == -1:
            continue
        body = masked[brace_start + 1 : brace_end]
        non_empty_lines = [ln for ln in body.splitlines() if ln.strip()]
        if len(non_empty_lines) < min_lines:
            continue
        norm = _normalize_c_like_body(body)
        if len(norm) < 60:
            continue
        digest = hashlib.sha1(norm.encode("utf-8")).hexdigest()[:16]
        line_no = masked[: m.start()].count("\n") + 1
        items.append(
            {
                "hash": f"{lang}:{digest}",
                "lang": lang,
                "file": rel_path,
                "name": mname,
                "line_no": line_no,
                "lines": len(non_empty_lines),
            }
        )
    return items


def scan_content_duplicates(
    repo_path: str,
    min_py_lines: int = 4,
    min_code_lines: int = 5,
) -> Dict[str, Any]:
    """Scan Python, Java, and TS/JS files in repo_path for structurally duplicate function bodies."""
    abs_repo = os.path.abspath(repo_path)
    skip_fixtures = not is_guard_fixture_path(abs_repo)
    ignore_patterns = load_guardignore(abs_repo)
    buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    scanned_files = 0

    for root, dirs, files in os.walk(abs_repo):
        rel_root = os.path.relpath(root, abs_repo).replace("\\", "/")
        is_root = rel_root == "."
        dirs[:] = [
            d
            for d in dirs
            if d not in GLOBAL_TOOL_DIRS
            and not (is_root and d in ROOT_BUILD_DIRS)
            and not (skip_fixtures and is_guard_fixture_path(os.path.join(root, d)))
            and not (ignore_patterns and is_ignored(os.path.join(root, d), ignore_patterns, repo_root=abs_repo))
        ]
        for fn in sorted(files):
            ext = os.path.splitext(fn)[1].lower()
            if ext not in (".py", ".java", ".ts", ".tsx", ".js"):
                continue
            full_path = os.path.join(root, fn)
            if skip_fixtures and is_guard_fixture_path(full_path):
                continue
            if ignore_patterns and is_ignored(full_path, ignore_patterns, repo_root=abs_repo):
                continue
            rel_path = os.path.relpath(full_path, abs_repo).replace("\\", "/")
            try:
                with open(full_path, "r", encoding="utf-8", errors="replace") as fp:
                    src = fp.read()
            except OSError as exc:
                fail_open(f"content_dedup.read:{rel_path}", exc)
                continue

            scanned_files += 1
            if ext == ".py":
                extracted = _extract_python_function_hashes(rel_path, src, min_lines=min_py_lines)
            elif ext == ".java":
                extracted = _extract_brace_method_hashes(rel_path, src, "java", min_lines=min_code_lines)
            else:
                extracted = _extract_brace_method_hashes(rel_path, src, "ts", min_lines=min_code_lines)

            for item in extracted:
                buckets[item["hash"]].append(item)

    duplicate_groups: List[Dict[str, Any]] = []
    for digest, locs in sorted(buckets.items()):
        distinct_files = sorted({loc["file"] for loc in locs})
        if len(distinct_files) >= 2:
            duplicate_groups.append(
                {
                    "hash": digest,
                    "lang": locs[0]["lang"],
                    "names": sorted({loc["name"] for loc in locs}),
                    "occurrences": [
                        {"file": loc["file"], "name": loc["name"], "line_no": loc["line_no"], "lines": loc["lines"]}
                        for loc in sorted(locs, key=lambda x: (x["file"], x["line_no"]))
                    ],
                }
            )

    return {
        "scanned_files": scanned_files,
        "duplicate_bodies": duplicate_groups,
    }

# -*- coding: utf-8 -*-
"""
Targeted Maven testCompile fallback for `agent-verify`.

When `mvn test` / `mvn test-compile` fails ONLY because unrelated baseline test
files under `src/test/java` have pre-existing compilation errors, this module:
1. Classifies the Maven compiler output under strict fail-closed invariants so
   main-source errors, changed/selected-test errors, Surefire failures, and
   diff-induced API breakages NEVER bypass verification.
2. Compiles ONLY the selected test files (plus their transitive helpers via
   `javac -sourcepath`) against Maven's resolved test classpath so `surefire:test`
   can still verify the user's actual changes.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from guard_lib.core.git_utils import parse_unified_diff_hunks
from guard_lib.core.i18n import t
from guard_lib.core.verify_selector import (
    _GENERIC_METHOD_STOPLIST,
    _JAVA_CONTROL_KEYWORDS,
    _METHOD_DECL_RE,
    _find_owning_module,
    _get_git_diff_for_file,
    _norm_path,
    _strip_comments_and_strings,
)

# Maven compiler-plugin error line:
#   [ERROR] /abs/path/FooTest.java:[45,28] cannot find symbol
_MVN_COMPILER_ERR_RE = re.compile(
    r"^(?:\[ERROR\]\s+)?(?P<path>(?:[A-Za-z]:)?[^\r\n:\[\]]+\.java):\[(?P<line>\d+)(?:,(?P<col>\d+))?\]\s*(?P<msg>.*)$"
)
# Raw javac error line (English or zh_CN locale):
#   /abs/path/FooTest.java:45: error: cannot find symbol
_JAVAC_ERR_RE = re.compile(
    r"^(?:\[ERROR\]\s+)?(?P<path>(?:[A-Za-z]:)?[^\r\n:\[\]]+\.java):(?P<line>\d+):\s*(?:error|错误):\s*(?P<msg>.*)$"
)

_MAIN_COMPILE_GOAL_RE = re.compile(
    r"maven-compiler-plugin:[^:\s]*:compile\b|\(default-compile\)"
)
_TEST_COMPILE_GOAL_RE = re.compile(
    r"maven-compiler-plugin:[^:\s]*:testCompile\b|\(default-testCompile\)"
)
_SUREFIRE_FAIL_RE = re.compile(
    r"maven-surefire-plugin:[^:\s]*:test\b"
    r"|\(default-test\)"
    r"|Tests run:\s*\d+,\s*Failures:\s*[1-9]"
    r"|Tests run:\s*\d+,\s*Errors:\s*[1-9]"
)
_COMPILATION_HEADER_RE = re.compile(r"COMPILATION ERROR|Compilation failure|编译错误")

# Symbol reference extractors from javac error details (English + zh_CN)
_ERR_SYMBOL_RES = (
    re.compile(r"(?:symbol|符号)\s*[:：]\s*(?:method|class|interface|enum|variable|constructor|方法|类|接口|枚举|变量|构造器)\s+([A-Za-z_]\w*)"),
    re.compile(r"\b(?:method|constructor)\s+([A-Za-z_]\w*)\s+in\s+(?:class|interface)\b"),
    re.compile(r"无法将(?:类|接口)\s+[\w.$]+\s*中的(?:方法|构造器)\s+([A-Za-z_]\w*)"),
    re.compile(r"\b([A-Za-z_]\w*)\s*\([^)]*\)\s+has\s+(?:private|protected)\s+access\s+in\b"),
    re.compile(r"\b([A-Za-z_]\w*)\s*\([^)]*\)\s*在\s+[\w.$]+\s*中是\s*(?:private|protected)\s*访问控制"),
)

_TYPE_DECL_RE = re.compile(r"\b(?:class|interface|enum|record)\s+([A-Za-z_]\w*)")
_FIELD_DECL_RE = re.compile(
    r"^\s*(?:(?:public|protected|private|static|final|volatile|transient)\s+)+"
    r"(?:[\w$.<>\[\], ?]+\s+)"
    r"([A-Za-z_]\w*)\s*[=;]"
)


def _is_test_java_path(norm_path: str) -> bool:
    return norm_path.startswith("src/test/java/") or "/src/test/java/" in norm_path


def _resolve_repo_rel_path(repo_root: str, raw_path: str) -> Optional[str]:
    """Map an absolute or relative compiler path into a normalized repo-relative path."""
    cleaned = raw_path.strip()
    if not cleaned:
        return None
    real_root = os.path.realpath(repo_root)
    candidate = cleaned if os.path.isabs(cleaned) else os.path.join(real_root, cleaned)
    real_cand = os.path.realpath(candidate)
    if real_cand == real_root:
        return None
    if not real_cand.startswith(real_root + os.sep):
        return None
    return _norm_path(os.path.relpath(real_cand, real_root))


def _extract_error_symbols(block_lines: Sequence[str]) -> Set[str]:
    symbols: Set[str] = set()
    for line in block_lines:
        for pat in _ERR_SYMBOL_RES:
            for m in pat.finditer(line):
                sym = m.group(1)
                if len(sym) >= 3 and sym not in _JAVA_CONTROL_KEYWORDS and sym not in _GENERIC_METHOD_STOPLIST:
                    symbols.add(sym)
    return symbols


def parse_maven_compile_errors(repo_root: str, mvn_output: str) -> Dict[str, Any]:
    """Parse Maven compiler/surefire output to extract failure kind, files, and symbols."""
    lines = (mvn_output or "").splitlines()
    error_files: Set[str] = set()
    outside_repo_files: Set[str] = set()
    error_symbols: Set[str] = set()

    total = len(lines)
    for idx, line in enumerate(lines):
        m = _MVN_COMPILER_ERR_RE.match(line) or _JAVAC_ERR_RE.match(line)
        if not m:
            continue
        raw_path = m.group("path").strip()
        rel = _resolve_repo_rel_path(repo_root, raw_path)
        if rel is None:
            outside_repo_files.add(raw_path)
        else:
            error_files.add(rel)

        # Gather the error line plus up to 3 continuation detail lines (symbol/location)
        detail_lines = [line]
        for off in range(1, 4):
            if idx + off >= total:
                break
            nxt = lines[idx + off]
            if _MVN_COMPILER_ERR_RE.match(nxt) or _JAVAC_ERR_RE.match(nxt):
                break
            if "Failed to execute goal" in nxt:
                break
            detail_lines.append(nxt)
        error_symbols.update(_extract_error_symbols(detail_lines))

    return {
        "is_main_compile_failure": bool(_MAIN_COMPILE_GOAL_RE.search(mvn_output or "")),
        "is_test_compile_failure": bool(_TEST_COMPILE_GOAL_RE.search(mvn_output or "")),
        "is_surefire_failure": bool(_SUREFIRE_FAIL_RE.search(mvn_output or "")),
        "has_compilation_error_header": bool(_COMPILATION_HEADER_RE.search(mvn_output or "")),
        "error_files": sorted(error_files),
        "outside_repo_files": sorted(outside_repo_files),
        "error_symbols": sorted(error_symbols),
    }


def extract_removed_main_declarations(
    repo_root: str,
    changed_files: Sequence[str],
    since_ref: str = "",
) -> Set[str]:
    """
    Extract type/method/field names removed or signature-altered in main Java diffs.
    Used to guard against skipping an untouched test that broke due to our own API edit.
    """
    removed_symbols: Set[str] = set()

    for raw_f in changed_files:
        norm_f = _norm_path(raw_f)
        if not norm_f.endswith(".java") or _is_test_java_path(norm_f):
            continue

        abs_path = os.path.join(repo_root, norm_f)
        if not os.path.isfile(abs_path):
            stem = os.path.basename(norm_f)[:-5]
            if len(stem) >= 3:
                removed_symbols.add(stem)

        diff_text = _get_git_diff_for_file(repo_root, norm_f, since_ref=since_ref)
        if not diff_text.strip():
            continue

        for hunk in parse_unified_diff_hunks(diff_text):
            for raw_line in hunk.get("removed") or []:
                clean, _ = _strip_comments_and_strings(raw_line, False)
                stripped = clean.strip()
                if not stripped or stripped.startswith(("import ", "package ", "@")):
                    continue

                for tm in _TYPE_DECL_RE.finditer(clean):
                    name = tm.group(1)
                    if len(name) >= 3 and name not in _JAVA_CONTROL_KEYWORDS:
                        removed_symbols.add(name)

                mm = _METHOD_DECL_RE.match(clean)
                if mm:
                    name = mm.group(1)
                    if (
                        len(name) >= 3
                        and name not in _JAVA_CONTROL_KEYWORDS
                        and name not in _GENERIC_METHOD_STOPLIST
                    ):
                        removed_symbols.add(name)

                fm = _FIELD_DECL_RE.match(clean)
                if fm:
                    name = fm.group(1)
                    if (
                        len(name) >= 3
                        and name not in _JAVA_CONTROL_KEYWORDS
                        and name not in _GENERIC_METHOD_STOPLIST
                    ):
                        removed_symbols.add(name)

    return removed_symbols


def classify_maven_test_compile_failure(
    repo_root: str,
    mvn_output: str,
    changed_files: Sequence[str],
    selected_test_files: Sequence[str],
    since_ref: str = "",
) -> Dict[str, Any]:
    """
    Determine whether a failed Maven invocation is strictly an unrelated baseline
    `testCompile` failure safe for targeted test compilation fallback.
    """
    parsed = parse_maven_compile_errors(repo_root, mvn_output)

    def _reject(reason: str, implicated: Optional[List[str]] = None) -> Dict[str, Any]:
        return {
            "eligible": False,
            "reason": reason,
            "broken_test_files": parsed["error_files"],
            "implicated_symbols": implicated or [],
        }

    if parsed["is_main_compile_failure"]:
        return _reject("main_compile_failure")
    if parsed["is_surefire_failure"]:
        return _reject("surefire_failure")
    if parsed["outside_repo_files"]:
        return _reject("error_outside_repo")
    if not parsed["error_files"]:
        return _reject("no_compile_error_files")
    if not (parsed["is_test_compile_failure"] or parsed["has_compilation_error_header"]):
        return _reject("not_test_compile_failure")

    for ef in parsed["error_files"]:
        if not _is_test_java_path(ef):
            return _reject("non_test_source_error")

    changed_set = {_norm_path(f) for f in changed_files if f and f.strip()}
    selected_set = {_norm_path(f) for f in selected_test_files if f and f.strip()}

    for ef in parsed["error_files"]:
        if ef in changed_set:
            return _reject("changed_file_compile_error")
        if ef in selected_set:
            return _reject("selected_test_compile_error")

    removed_main = extract_removed_main_declarations(repo_root, changed_files, since_ref=since_ref)
    implicated = sorted(set(parsed["error_symbols"]) & removed_main)
    if implicated:
        return _reject("diff_symbol_breakage", implicated=implicated)

    return {
        "eligible": True,
        "reason": "unrelated_baseline_test_compile",
        "broken_test_files": parsed["error_files"],
        "implicated_symbols": [],
    }


def _dedup_paths(paths: Sequence[str]) -> List[str]:
    seen: Set[str] = set()
    out: List[str] = []
    for p in paths:
        if p and p not in seen:
            seen.add(p)
            out.append(p)
    return out


def compile_targeted_java_test_files(
    repo_root: str,
    test_files: Sequence[str],
    modules: Sequence[str],
    cp_rel_file: str = "target/.ai_guard_test_cp",
    javac_bin: str = "javac",
) -> Tuple[int, str]:
    """
    Compile only the specified `test_files` (grouped by owning Maven module) using
    `javac -sourcepath <mod>/src/test/java` so transitive test helpers compile while
    unrelated broken baseline tests are ignored.
    """
    real_root = os.path.realpath(repo_root)
    grouped: Dict[str, List[str]] = {}
    for raw_tf in test_files:
        norm_tf = _norm_path(raw_tf)
        if not norm_tf.endswith(".java"):
            continue
        abs_tf = os.path.join(real_root, norm_tf)
        if not os.path.isfile(abs_tf):
            continue
        owner = _find_owning_module(real_root, norm_tf, "pom.xml") or "."
        grouped.setdefault(owner, []).append(abs_tf)

    if not grouped:
        return 1, t(
            "core.maven_fallback.no_target_tests",
            "No existing target Java test files to compile.",
        )

    sibling_classes: List[str] = []
    for mod in modules:
        norm_m = _norm_path(mod)
        if not norm_m:
            continue
        cls_dir = os.path.join(real_root, norm_m, "target", "classes")
        if os.path.isdir(cls_dir):
            sibling_classes.append(cls_dir)

    for mod, abs_files in sorted(grouped.items()):
        mod_dir = real_root if mod == "." else os.path.join(real_root, mod)
        main_classes = os.path.join(mod_dir, "target", "classes")
        test_classes = os.path.join(mod_dir, "target", "test-classes")
        os.makedirs(test_classes, exist_ok=True)

        cp_entries: List[str] = []
        if os.path.isdir(main_classes):
            cp_entries.append(main_classes)
        cp_entries.append(test_classes)
        cp_entries.extend(sibling_classes)

        cp_path = os.path.join(mod_dir, cp_rel_file)
        if os.path.isfile(cp_path):
            try:
                with open(cp_path, "r", encoding="utf-8", errors="ignore") as fp:
                    raw_cp = fp.read().strip()
                if raw_cp:
                    cp_entries.extend(part for part in raw_cp.split(os.pathsep) if part)
            finally:
                try:
                    os.remove(cp_path)
                except OSError:
                    pass

        sourcepaths: List[str] = []
        test_src = os.path.join(mod_dir, "src", "test", "java")
        if os.path.isdir(test_src):
            sourcepaths.append(test_src)
        gen_test_root = os.path.join(mod_dir, "target", "generated-test-sources")
        if os.path.isdir(gen_test_root):
            for entry in sorted(os.listdir(gen_test_root)):
                cand = os.path.join(gen_test_root, entry)
                if os.path.isdir(cand):
                    sourcepaths.append(cand)

        cmd = [javac_bin, "-encoding", "UTF-8", "-d", test_classes]
        dedup_cp = _dedup_paths(cp_entries)
        if dedup_cp:
            cmd.extend(["-cp", os.pathsep.join(dedup_cp)])
        dedup_sp = _dedup_paths(sourcepaths)
        if dedup_sp:
            cmd.extend(["-sourcepath", os.pathsep.join(dedup_sp)])
        cmd.extend(sorted(set(abs_files)))

        try:
            proc = subprocess.run(cmd, cwd=real_root, capture_output=True, text=True)
        except OSError as exc:
            return 1, t(
                "core.maven_fallback.javac_exec_failed",
                "Failed to execute {javac_bin}: {err}",
                javac_bin=javac_bin,
                err=exc,
            )
        if proc.returncode != 0:
            combined = "\n".join(p for p in (proc.stdout.strip(), proc.stderr.strip()) if p)
            return proc.returncode, combined

    for mod in modules:
        norm_m = _norm_path(mod)
        if not norm_m:
            continue
        extra_cp = os.path.join(real_root, norm_m, cp_rel_file)
        if os.path.isfile(extra_cp):
            try:
                os.remove(extra_cp)
            except OSError:
                pass

    return 0, ""


def _cli_main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(description="Maven testCompile fallback helper")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_cls = sub.add_parser("classify", help="Classify failed Maven output")
    p_cls.add_argument("--repo", default=".")
    p_cls.add_argument("--log", required=True)
    p_cls.add_argument("--selected-tests", default="")
    p_cls.add_argument("--since", default="")

    p_cmp = sub.add_parser("compile-tests", help="Compile only targeted test files via javac")
    p_cmp.add_argument("--repo", default=".")
    p_cmp.add_argument("--modules", default="")
    p_cmp.add_argument("--test-files", required=True)
    p_cmp.add_argument("--cp-file", default="target/.ai_guard_test_cp")

    args = parser.parse_args(list(argv))

    if args.cmd == "classify":
        try:
            with open(args.log, "r", encoding="utf-8", errors="ignore") as fp:
                mvn_output = fp.read()
        except OSError:
            mvn_output = ""
        changed = [ln.strip() for ln in sys.stdin.read().splitlines() if ln.strip()]
        selected = [t.strip() for t in args.selected_tests.split(",") if t.strip()]
        result = classify_maven_test_compile_failure(
            repo_root=args.repo,
            mvn_output=mvn_output,
            changed_files=changed,
            selected_test_files=selected,
            since_ref=args.since,
        )
        print(json.dumps(result, ensure_ascii=False))
        return 0

    if args.cmd == "compile-tests":
        modules = [m.strip() for m in args.modules.split(",") if m.strip()]
        test_files = [t.strip() for t in args.test_files.split(",") if t.strip()]
        rc, out = compile_targeted_java_test_files(
            repo_root=args.repo,
            test_files=test_files,
            modules=modules,
            cp_rel_file=args.cp_file,
        )
        if out:
            print(out, file=sys.stderr if rc != 0 else sys.stdout)
        return rc

    return 2


if __name__ == "__main__":
    raise SystemExit(_cli_main(sys.argv[1:]))

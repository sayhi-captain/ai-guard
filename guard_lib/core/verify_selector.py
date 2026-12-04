# -*- coding: utf-8 -*-
"""
Precise test selection and framework partitioning for `agent-verify`.

Solves three issues in legacy / multi-module Java repositories:
1. Tightens `--changed-tests` filename matching from loose substring (`stem in tstem`)
   to prefix + word-boundary matching with same-package preference.
2. Applies diff-symbol relevance filtering when a single God Class fans out to many
   feature-sliced `*Test` classes (e.g. >= 3 candidates), with 1-hop private-caller
   expansion and fail-safe fallback.
3. Resolves explicit `--tests <ClassA,ClassB>` targets and detects mixed TestNG + JUnit
   batches so Maven Surefire does not silently drop JUnit classes.
"""

import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from guard_lib.core.git_utils import parse_unified_diff_hunks, run_git
from guard_lib.core.i18n import t

JAVA_TEST_SUFFIXES = ("Test", "Tests", "IT")
DEFAULT_FANOUT_THRESHOLD = 3

_SKIP_DIRS = {
    ".git",
    ".idea",
    ".vscode",
    "target",
    "build",
    "out",
    "node_modules",
    ".gradle",
    "__pycache__",
}

_JAVA_CONTROL_KEYWORDS = {
    "if",
    "for",
    "while",
    "switch",
    "catch",
    "return",
    "new",
    "throw",
    "assert",
    "synchronized",
    "try",
    "else",
    "super",
    "this",
    "class",
    "interface",
    "enum",
    "record",
}

_GENERIC_METHOD_STOPLIST = {
    "get",
    "set",
    "put",
    "add",
    "remove",
    "clear",
    "size",
    "length",
    "equals",
    "hashCode",
    "toString",
    "valueOf",
    "format",
    "trim",
    "replace",
    "split",
    "contains",
    "startsWith",
    "endsWith",
    "substring",
    "isEmpty",
    "isBlank",
    "isNotEmpty",
    "isNotBlank",
    "emptyList",
    "emptyMap",
    "emptySet",
    "singletonList",
    "asList",
    "info",
    "warn",
    "error",
    "debug",
    "trace",
    "getCode",
    "getName",
    "getId",
    "getMessage",
    "getValue",
    "nonNull",
    "isNull",
    "requireNonNull",
    "forLanguageTag",
    "getLanguage",
    "codePointAt",
}

_METHOD_DECL_RE = re.compile(
    r"^\s*"
    r"(?:(?:public|protected|private|static|final|synchronized|abstract|default|native|strictfp)\s+)*"
    r"(?:<[^>{};]+>\s+)?"
    r"(?:[\w$.<>\[\], ?]+\s+)"
    r"([a-zA-Z_]\w*)\s*\("
)

_CALL_IDENT_RE = re.compile(r"\b([a-zA-Z_]\w{3,})\s*\(")


def _norm_path(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def is_java_test_stem(stem: str) -> bool:
    return bool(stem) and stem.endswith(JAVA_TEST_SUFFIXES)


def matches_java_test_class(src_stem: str, test_stem: str) -> bool:
    """Match `<SrcStem>(Test|Tests|IT)` or `<SrcStem><WordBoundary>*?(Test|Tests|IT)`."""
    if not src_stem or not is_java_test_stem(test_stem):
        return False
    if not test_stem.startswith(src_stem):
        return False
    rest = test_stem[len(src_stem):]
    if not rest:
        return True
    # Require a non-lowercase boundary so `Order` does not match `OrderedTest`.
    return not rest[0].islower()


def _extract_java_package_dir(norm_path: str) -> str:
    for marker in ("src/main/java/", "src/test/java/"):
        idx = norm_path.find(marker)
        if idx >= 0:
            after = norm_path[idx + len(marker):]
            return os.path.dirname(after)
    return ""


def _strip_comments_and_strings(line: str, in_block_comment: bool) -> Tuple[str, bool]:
    out: List[str] = []
    i = 0
    n = len(line)
    in_str: Optional[str] = None
    while i < n:
        ch = line[i]
        nxt = line[i + 1] if i + 1 < n else ""
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
                i += 1
            continue
        if in_str is not None:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue
        if ch == "/" and nxt == "/":
            break
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch in ('"', "'"):
            in_str = ch
            out.append(" ")
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out), in_block_comment


def _find_java_method_spans(source_text: str) -> List[Dict[str, Any]]:
    """
    Lightweight Java method span extractor with brace-depth tracking.
    Returns list of dicts: {name, is_private, start_line, end_line, body_text}.
    """
    lines = source_text.splitlines()
    spans: List[Dict[str, Any]] = []
    in_block_comment = False
    brace_depth = 0
    pending: Optional[Dict[str, Any]] = None
    active_stack: List[Dict[str, Any]] = []

    for idx, raw_line in enumerate(lines, start=1):
        clean, in_block_comment = _strip_comments_and_strings(raw_line, in_block_comment)
        stripped = clean.strip()

        if pending is None and stripped and not stripped.startswith("@"):
            m = _METHOD_DECL_RE.match(clean)
            if m:
                name = m.group(1)
                if name not in _JAVA_CONTROL_KEYWORDS and not re.search(r"\b(?:class|interface|enum)\b", clean):
                    is_private = bool(re.search(r"\bprivate\b", clean))
                    pending = {
                        "name": name,
                        "is_private": is_private,
                        "start_line": idx,
                        "decl_lines": 1,
                    }

        open_braces = clean.count("{")
        close_braces = clean.count("}")

        if pending is not None:
            if open_braces > 0:
                pending["open_depth"] = brace_depth
                pending["body_start"] = idx
                active_stack.append(pending)
                pending = None
            elif ";" in clean or pending["decl_lines"] >= 6:
                pending = None
            else:
                pending["decl_lines"] += 1

        brace_depth += open_braces - close_braces
        if brace_depth < 0:
            brace_depth = 0

        while active_stack and brace_depth <= active_stack[-1]["open_depth"]:
            finished = active_stack.pop()
            start_ln = finished["start_line"]
            spans.append(
                {
                    "name": finished["name"],
                    "is_private": finished["is_private"],
                    "start_line": start_ln,
                    "end_line": idx,
                    "body_text": "\n".join(lines[start_ln - 1:idx]),
                }
            )

    # Close any unclosed methods defensively
    total_lines = len(lines)
    while active_stack:
        finished = active_stack.pop()
        start_ln = finished["start_line"]
        spans.append(
            {
                "name": finished["name"],
                "is_private": finished["is_private"],
                "start_line": start_ln,
                "end_line": total_lines,
                "body_text": "\n".join(lines[start_ln - 1:total_lines]),
            }
        )

    return spans


def _get_git_diff_for_file(repo_root: str, rel_path: str, since_ref: str = "") -> str:
    """Fetch unified diff (-U0) for rel_path matching agent-verify's change scope."""
    chunks: List[str] = []
    if since_ref:
        for args in (
            ["diff", "-U0", f"{since_ref}...HEAD", "--", rel_path],
            ["diff", "-U0", "HEAD", "--", rel_path],
            ["diff", "-U0", "--cached", "--", rel_path],
        ):
            res = run_git(repo_root, args)
            if res.returncode == 0 and res.stdout.strip():
                chunks.append(res.stdout)
        return "\n".join(chunks)

    for args in (
        ["diff", "-U0", "HEAD", "--", rel_path],
        ["diff", "-U0", "--cached", "--", rel_path],
        ["diff", "-U0", "--", rel_path],
    ):
        res = run_git(repo_root, args)
        if res.returncode == 0 and res.stdout.strip():
            chunks.append(res.stdout)
    if chunks:
        return "\n".join(chunks)

    # Clean worktree fallback (same order as bin/agent-verify)
    up = run_git(repo_root, ["rev-parse", "-q", "--verify", "@{u}"])
    if up.returncode == 0:
        res = run_git(repo_root, ["diff", "-U0", "@{u}..HEAD", "--", rel_path])
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout

    head_ok = run_git(repo_root, ["rev-parse", "-q", "--verify", "HEAD"])
    if head_ok.returncode == 0:
        res = run_git(repo_root, ["show", "--format=", "-U0", "HEAD", "--", rel_path])
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout
    return ""


def extract_java_diff_symbols(
    repo_root: str,
    rel_path: str,
    since_ref: str = "",
) -> Tuple[Set[str], Set[str]]:
    """
    Extract (tier1_methods, tier2_calls) affected by git diff of a Java production file.
    - tier1_methods: enclosing method names for changed hunks (+ 1-hop intra-file callers
      of private enclosing methods) and newly declared methods in added lines.
    - tier2_calls: non-generic method call identifiers on added/removed diff lines.
    """
    abs_path = os.path.join(repo_root, rel_path)
    if not os.path.isfile(abs_path):
        return set(), set()

    diff_text = _get_git_diff_for_file(repo_root, rel_path, since_ref=since_ref)
    if not diff_text.strip():
        return set(), set()

    hunks = parse_unified_diff_hunks(diff_text)
    if not hunks:
        return set(), set()

    try:
        with open(abs_path, "r", encoding="utf-8", errors="ignore") as fp:
            source_text = fp.read()
    except OSError:
        return set(), set()

    spans = _find_java_method_spans(source_text)

    changed_line_nums: Set[int] = set()
    tier1: Set[str] = set()
    tier2: Set[str] = set()
    private_touched: Set[str] = set()

    for hunk in hunks:
        if hunk["added"]:
            for ln, txt in hunk["added"]:
                changed_line_nums.add(ln)
                _collect_line_symbols(txt, tier1, tier2)
        elif hunk.get("start_new", 0) > 0:
            changed_line_nums.add(int(hunk["start_new"]))
        for txt in hunk["removed"]:
            _collect_line_symbols(txt, tier1, tier2)

    for ln in changed_line_nums:
        enclosing = [s for s in spans if s["start_line"] <= ln <= s["end_line"]]
        if not enclosing:
            continue
        # Innermost enclosing method
        inner = min(enclosing, key=lambda s: s["end_line"] - s["start_line"])
        tier1.add(inner["name"])
        if inner["is_private"]:
            private_touched.add(inner["name"])

    # 1-hop intra-file caller expansion for private modified methods
    if private_touched:
        call_patterns = {m: re.compile(r"\b" + re.escape(m) + r"\s*\(") for m in private_touched}
        for sp in spans:
            if sp["name"] in private_touched:
                continue
            body = sp["body_text"]
            if any(pat.search(body) for pat in call_patterns.values()):
                tier1.add(sp["name"])

    tier2 -= tier1
    return tier1, tier2


def _collect_line_symbols(line_text: str, tier1: Set[str], tier2: Set[str]) -> None:
    clean, _ = _strip_comments_and_strings(line_text, False)
    stripped = clean.strip()
    if not stripped or stripped.startswith(("import ", "package ", "@")):
        return

    decl_m = _METHOD_DECL_RE.match(clean)
    if decl_m:
        name = decl_m.group(1)
        if name not in _JAVA_CONTROL_KEYWORDS and name not in _GENERIC_METHOD_STOPLIST:
            tier1.add(name)

    for call_m in _CALL_IDENT_RE.finditer(clean):
        ident = call_m.group(1)
        if ident not in _JAVA_CONTROL_KEYWORDS and ident not in _GENERIC_METHOD_STOPLIST:
            tier2.add(ident)


def _read_text_safe(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fp:
            return fp.read()
    except OSError:
        return ""


def _filter_candidates_by_symbols(
    repo_root: str,
    candidates: List[Tuple[str, str]],
    tier1: Set[str],
    tier2: Set[str],
) -> List[Tuple[str, str]]:
    """Filter candidate `(test_stem, rel_path)` pairs using Tier-1 then Tier-2 diff symbols."""
    if not candidates or (not tier1 and not tier2):
        return []

    contents = {rel: _read_text_safe(os.path.join(repo_root, rel)) for _, rel in candidates}

    if tier1:
        t1_patterns = [re.compile(r"\b" + re.escape(sym) + r"\b") for sym in sorted(tier1)]
        t1_hits = [
            item for item in candidates if any(pat.search(contents[item[1]]) for pat in t1_patterns)
        ]
        if t1_hits:
            return t1_hits

    if tier2:
        discriminating: List[re.Pattern] = []
        total_cands = len(candidates)
        for sym in sorted(tier2):
            pat = re.compile(r"\b" + re.escape(sym) + r"\b")
            hit_count = sum(1 for _, rel in candidates if pat.search(contents[rel]))
            # Skip symbols that appear in every candidate test (zero discriminating power).
            if 0 < hit_count < total_cands:
                discriminating.append(pat)
        if discriminating:
            t2_hits = [
                item
                for item in candidates
                if any(pat.search(contents[item[1]]) for pat in discriminating)
            ]
            if t2_hits:
                return t2_hits

    return []


def select_java_tests(
    repo_root: str,
    changed_files: Sequence[str],
    modules: Sequence[str],
    since_ref: str = "",
    fanout_threshold: int = DEFAULT_FANOUT_THRESHOLD,
) -> Dict[str, Any]:
    """
    Select Java test classes/files for `--changed-tests`.
    Returns dict with keys: test_classes, test_files, notes, batches, mixed_frameworks, frameworks.
    """
    search_roots = list(modules) if modules else ["."]
    matched_classes: Set[str] = set()
    matched_files: Set[str] = set()
    notes: List[str] = []

    java_changed = [_norm_path(f) for f in changed_files if _norm_path(f).endswith(".java")]

    # Pre-index test files once across search_roots
    indexed_tests: List[Tuple[str, str, str]] = []  # (tstem, rel_path, pkg_dir)
    seen_test_rel: Set[str] = set()
    for root in search_roots:
        test_dir = os.path.join(repo_root, root, "src", "test", "java")
        if not os.path.isdir(test_dir):
            continue
        for dp, _dns, fns in os.walk(test_dir):
            for fn in fns:
                if not fn.endswith(".java"):
                    continue
                tstem = fn[:-5]
                if not is_java_test_stem(tstem):
                    continue
                abs_f = os.path.join(dp, fn)
                rel_f = _norm_path(os.path.relpath(abs_f, repo_root))
                if rel_f in seen_test_rel:
                    continue
                seen_test_rel.add(rel_f)
                indexed_tests.append((tstem, rel_f, _extract_java_package_dir(rel_f)))

    # 1. Directly changed test files (always kept if still present)
    for norm_f in java_changed:
        base = os.path.basename(norm_f)
        stem = base[:-5]
        if is_java_test_stem(stem):
            if os.path.isfile(os.path.join(repo_root, norm_f)):
                matched_classes.add(stem)
                matched_files.add(norm_f)

    # 2. Production Java files -> prefix/boundary + package-aware + God-class diff-symbol filtering
    for norm_f in java_changed:
        base = os.path.basename(norm_f)
        stem = base[:-5]
        if is_java_test_stem(stem):
            continue

        src_pkg = _extract_java_package_dir(norm_f)
        raw_cands = [
            (tstem, rel_f, pkg_dir)
            for (tstem, rel_f, pkg_dir) in indexed_tests
            if matches_java_test_class(stem, tstem)
        ]
        if not raw_cands:
            continue

        if src_pkg:
            same_pkg = [(t, r) for (t, r, p) in raw_cands if p == src_pkg]
            cands = same_pkg if same_pkg else [(t, r) for (t, r, _p) in raw_cands]
        else:
            cands = [(t, r) for (t, r, _p) in raw_cands]

        selected = cands
        if len(cands) >= fanout_threshold:
            tier1, tier2 = extract_java_diff_symbols(repo_root, norm_f, since_ref=since_ref)
            filtered = _filter_candidates_by_symbols(repo_root, cands, tier1, tier2)
            if filtered and len(filtered) < len(cands):
                skipped = sorted({t for t, _ in cands} - {t for t, _ in filtered} - matched_classes)
                selected = filtered
                if skipped:
                    notes.append(
                        t(
                            "core.verify_selector.diff_symbol_narrowed",
                            "Narrowed {stem} candidate tests by diff symbols ({total} -> {kept}), skipped unrelated: {skipped}",
                            stem=stem,
                            total=len(cands),
                            kept=len(filtered),
                            skipped=", ".join(skipped),
                        )
                    )

        for tstem, rel_f in selected:
            matched_classes.add(tstem)
            matched_files.add(rel_f)

    sorted_classes = sorted(matched_classes)
    sorted_files = sorted(matched_files)
    fw_info = partition_java_test_frameworks(repo_root, sorted_classes, sorted_files)

    return {
        "test_classes": sorted_classes,
        "test_files": sorted_files,
        "modules": list(modules),
        "notes": notes,
        **fw_info,
    }


def _find_owning_module(repo_root: str, rel_file: str, build_marker: str) -> Optional[str]:
    cur = os.path.dirname(_norm_path(rel_file))
    while cur and cur not in (".", "/"):
        if os.path.isfile(os.path.join(repo_root, cur, build_marker)) or os.path.isfile(
            os.path.join(repo_root, cur, "build.gradle.kts")
        ):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return None


def resolve_explicit_java_tests(
    repo_root: str,
    raw_specs: str,
    existing_modules: Sequence[str],
    build_marker: str = "pom.xml",
) -> Dict[str, Any]:
    """
    Resolve explicit `--tests ClassA,ClassB#method` specs into test_classes, test_files,
    and owning modules, plus framework partitioning.
    """
    tokens = [t.strip() for t in re.split(r"[,\s]+", raw_specs or "") if t.strip()]
    ordered_classes: List[str] = []
    seen_classes: Set[str] = set()
    matched_files: Set[str] = set()
    resolved_modules: List[str] = list(existing_modules)

    # Index all src/test/java files across repo (prefer existing_modules first)
    all_test_files: List[Tuple[str, str, str]] = []  # (stem, fqn_no_ext, rel_path)
    for dp, dns, fns in os.walk(repo_root):
        dns[:] = [d for d in dns if d not in _SKIP_DIRS]
        norm_dp = _norm_path(os.path.relpath(dp, repo_root))
        if "src/test/java" not in norm_dp and not norm_dp.endswith("src/test/java"):
            continue
        for fn in fns:
            if not fn.endswith(".java"):
                continue
            rel_f = _norm_path(os.path.relpath(os.path.join(dp, fn), repo_root))
            stem = fn[:-5]
            pkg = _extract_java_package_dir(rel_f)
            fqn = f"{pkg.replace('/', '.')}.{stem}" if pkg else stem
            all_test_files.append((stem, fqn, rel_f))

    def _module_priority(rel_f: str) -> Tuple[int, str]:
        for idx, mod in enumerate(existing_modules):
            if rel_f.startswith(mod.rstrip("/") + "/"):
                return (0, f"{idx:04d}:{rel_f}")
        return (1, rel_f)

    all_test_files.sort(key=lambda item: _module_priority(item[2]))

    for tok in tokens:
        norm_tok = _norm_path(tok)
        method_suffix = ""
        class_part = tok
        rel_match: Optional[str] = None

        if norm_tok.endswith(".java") and os.path.isfile(os.path.join(repo_root, norm_tok)):
            rel_match = norm_tok
            class_token = os.path.basename(norm_tok)[:-5]
        else:
            if "#" in tok:
                class_part, method_suffix = tok.split("#", 1)
                method_suffix = "#" + method_suffix
            class_part = class_part.strip()
            if class_part.endswith(".java"):
                class_part = class_part[:-5]
            simple_name = class_part.rsplit(".", 1)[-1]
            class_token = class_part + method_suffix

            for stem, fqn, rel_f in all_test_files:
                if class_part == fqn or simple_name == stem:
                    rel_match = rel_f
                    break

        if class_token and class_token not in seen_classes:
            seen_classes.add(class_token)
            ordered_classes.append(class_token)

        if rel_match:
            matched_files.add(rel_match)
            owner = _find_owning_module(repo_root, rel_match, build_marker)
            if owner and owner not in resolved_modules:
                resolved_modules.append(owner)

    sorted_files = sorted(matched_files)
    fw_info = partition_java_test_frameworks(repo_root, ordered_classes, sorted_files)
    return {
        "test_classes": ordered_classes,
        "test_files": sorted_files,
        "modules": resolved_modules,
        "notes": [],
        **fw_info,
    }


def detect_java_test_framework(source_text: str) -> str:
    """Return 'testng', 'junit', or 'unknown' based on Java test imports/annotations."""
    has_testng = bool(re.search(r"^\s*import\s+org\.testng\.", source_text, re.MULTILINE))
    has_junit = bool(re.search(r"^\s*import\s+(?:static\s+)?org\.junit\.", source_text, re.MULTILINE))
    if has_testng and not has_junit:
        return "testng"
    if has_junit and not has_testng:
        return "junit"
    if has_testng and has_junit:
        # Prefer explicit @Test import if both appear (e.g. JUnit Assert + TestNG @Test)
        if re.search(r"^\s*import\s+org\.testng\.annotations\.Test\b", source_text, re.MULTILINE):
            return "testng"
        if re.search(r"^\s*import\s+org\.junit\.(?:jupiter\.api\.)?Test\b", source_text, re.MULTILINE):
            return "junit"
        return "testng"
    return "unknown"


def partition_java_test_frameworks(
    repo_root: str,
    test_classes: Sequence[str],
    test_files: Sequence[str],
) -> Dict[str, Any]:
    """
    Group Java test classes by framework (`testng` vs `junit`) to avoid Maven Surefire
    silently skipping JUnit classes when mixed with TestNG in a single `-Dtest=...`.
    """
    file_by_stem: Dict[str, str] = {}
    for rel_f in test_files:
        stem = os.path.basename(rel_f)[:-5]
        file_by_stem[stem] = rel_f

    frameworks: Dict[str, str] = {}
    testng_cls: List[str] = []
    junit_cls: List[str] = []
    unknown_cls: List[str] = []

    for cls_spec in test_classes:
        base_cls = cls_spec.split("#", 1)[0].rsplit(".", 1)[-1]
        rel_f = file_by_stem.get(base_cls)
        fw = "unknown"
        if rel_f:
            fw = detect_java_test_framework(_read_text_safe(os.path.join(repo_root, rel_f)))
        frameworks[cls_spec] = fw
        if fw == "testng":
            testng_cls.append(cls_spec)
        elif fw == "junit":
            junit_cls.append(cls_spec)
        else:
            unknown_cls.append(cls_spec)

    mixed = bool(testng_cls and junit_cls)
    if mixed:
        batches = [
            {"framework": "testng", "classes": testng_cls + unknown_cls},
            {"framework": "junit", "classes": junit_cls},
        ]
    elif test_classes:
        single_fw = "testng" if testng_cls else ("junit" if junit_cls else "unknown")
        batches = [{"framework": single_fw, "classes": list(test_classes)}]
    else:
        batches = []

    return {
        "mixed_frameworks": mixed,
        "frameworks": frameworks,
        "batches": batches,
    }


def _cli_main(argv: Sequence[str]) -> int:
    """CLI entrypoint invoked by `bin/agent-verify`."""
    import argparse

    parser = argparse.ArgumentParser(description="agent-verify Java test selector")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--mode", choices=("auto", "explicit"), default="auto")
    parser.add_argument("--modules", default="")
    parser.add_argument("--since", default="")
    parser.add_argument("--tests", default="")
    parser.add_argument("--build-marker", default="pom.xml")
    parser.add_argument("--fanout-threshold", type=int, default=DEFAULT_FANOUT_THRESHOLD)
    args = parser.parse_args(list(argv))

    modules = [m.strip() for m in args.modules.split(",") if m.strip()]
    if args.mode == "explicit":
        result = resolve_explicit_java_tests(
            repo_root=args.repo,
            raw_specs=args.tests,
            existing_modules=modules,
            build_marker=args.build_marker,
        )
    else:
        changed = [ln.strip() for ln in sys.stdin.read().splitlines() if ln.strip()]
        result = select_java_tests(
            repo_root=args.repo,
            changed_files=changed,
            modules=modules,
            since_ref=args.since,
            fanout_threshold=args.fanout_threshold,
        )

    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli_main(sys.argv[1:]))

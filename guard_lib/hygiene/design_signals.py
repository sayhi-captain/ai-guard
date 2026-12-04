# -*- coding: utf-8 -*-
"""
Architecture & Hotpath Design Signals (v3.1)
--------------------------------------------
Pure-static, diff-aware advisory review signals shared by:
- Edit-time hook (`guard-agent-hook PostToolUse`)
- Diff review CLI (`guard-review diff` / `guard-review packet`)
- Staged commit scan (`ai-guard --staged`)

Signals:
- DESIGN-001-LAYER-LEAK     : Logic layer hardcoding locale branches / multi-lang wordlists
- DESIGN-002-LEGACY-BYPASS  : Wrapping existing calls in new conditional guards or cross-method boolean flags
- DESIGN-003-HOTPATH-COST   : Duplicate Normalizer.normalize, heavy call before cheap early-return, or regex/key match before cheap env/flag short-circuit
- DESIGN-004-NULL-FAILOPEN  : `x != null && (<range>) { return false; }` fall-through on null in guards/deciders
- DESIGN-005-UNUSED-PRIVATE : Newly added private method with 0 call-site references in the file
- DESIGN-006-INDENT-NOISE   : Pure whitespace/indentation churn (>= 3 lines) in hunks without structural block changes
"""

from collections import Counter
import os
import re
import subprocess
from typing import Any, Dict, List, Optional, Set, Tuple

from guard_lib.core.git_utils import (
    extract_diff_added_lines,
    is_guard_fixture_path,
    is_ignored,
    parse_unified_diff_hunks,
)
from guard_lib.core.models import Violation
from guard_lib.core.safe_mode import fail_open
from guard_lib.core.scanner import extract_line_suppressions
from guard_lib.core.tokenizer import is_logger_or_exception_context, mask_comments
from guard_lib.packs.core.ai_hygiene_rules import is_java_test_file as _is_java_test_path

_DATA_OR_TEST_FILE_RE = re.compile(
    r"(?:Registry|Config|Properties|Spec|Lexicon|Normalizer|Helper|Util|Utils|"
    r"Mapping|Mapper|Catalog|Constant|Constants|Enum|Enums|Test|Tests|IT)\.java$"
)
_SIBLING_DATA_FILE_RE = re.compile(r"(?:Registry|Config|Properties|Spec|Lexicon)\.java$")
_GUARD_LIKE_FILE_RE = re.compile(
    r"(?:Decider|Guard|Filter|Processor|Policy|Gate|Validator|Checker)\.java$"
)

_BCP47_TAG = r"(?:zh|en|ja|ko|th|vi|id|ms|tl|fil|es|pt|ar|hi|fr|de|ru|it|tr|bn|ur)[-_][A-Z]{2}"
_LOCALE_COND_RE = re.compile(
    rf'(?:"({_BCP47_TAG})"\s*\.equals(?:IgnoreCase)?\s*\('
    rf'|\.equals(?:IgnoreCase)?\s*\(\s*"({_BCP47_TAG})"\s*\)'
    rf'|\bcase\s+"({_BCP47_TAG})"\s*:)'
)
_LOCALE_CONST_RE = re.compile(
    r"\b((?:JA|ZH|EN|TH|VI|ID|MS|KO|ES|PT|AR|HI|FIL|TL)_[A-Z0-9_]*"
    r"(?:UNITS|WORDS|TOKENS|LIST|SET|AIZUCHI|FILLER|BACKCHANNEL|PROGRESS|CODEPOINTS|PHRASES))\b\s*="
)
_STATIC_COLLECTION_RE = re.compile(
    r"(?:\bArrays\.asList\s*\(([^)]{1,450})\)|\bnew\s+String\s*\[\s*\]\s*\{([^}]{1,450})\})"
)
_NON_ASCII_LITERAL_RE = re.compile(r'"([^"\n]*[^\x00-\x7F][^"\n]*)"')

_METHOD_CALL_STMT_RE = re.compile(r"^(?:this\.)?[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)*\s*\([^;]*\)\s*;$")
_CROSS_METHOD_FLAG_RE = re.compile(
    r"^\s*private\s+(?:volatile\s+)?boolean\s+"
    r"(last[A-Z]\w*|[a-z]\w*(?:Authoritative|Handled|Bypassed|Skipped))\s*(?:=|;)"
)
_HEAVY_HOTPATH_CALL_RE = re.compile(
    r"\bNormalizer\.normalize\s*\(|\bPattern\.compile\s*\("
    r"|\bisVetoHit\s*\(|\bjoinCompactTokens\s*\(|\bnew\s+StringBuilder\s*\(|\.replaceAll\s*\("
)
_EARLY_RETURN_GUARD_RE = re.compile(
    r"\bTOO_LONG\b"
    r"|if\s*\([^;\n]*(?:\.length\s*\(\)|\.size\s*\(\)|CodePointLength\s*\([^)]*\))\s*>"
)
_IF_AND_SPLIT_RE = re.compile(r"\bif\s*\(\s*([^&|;\n]{4,140})\s*&&\s*([^&|;\n]{4,120})\)")
_EXPENSIVE_MATCH_LHS_RE = re.compile(
    r"(?:\.matches\s*\(|\.matcher\s*\(|\bPattern\.[A-Za-z_]\w*\s*\("
    r"|\b[A-Za-z_]\w*(?:Keys?|Pattern|Regex)\.[a-zA-Z_]\w*\s*\("
    r"|\bis[A-Z]\w*(?:Key|Match|Pattern)\s*\(|\bNormalizer\.normalize\s*\()"
)
_CHEAP_GATE_RHS_RE = re.compile(
    r"(?:\bis[A-Z]\w*(?:Enabled|Switch|Open|Active|Gray)\s*\("
    r"|\bis(?:Sig|Tcs|Singapore)[A-Z]\w*\s*\("
    r"|\b[a-z]\w*(?:Enabled|Switch)\b)"
)
_CHEAP_GATE_LHS_GUARD_RE = re.compile(
    r"(?:Enabled|Switch|Flag|\bisSig|\bisTcs|\bisSingapore)\b"
)
_NULL_GUARD_FALLTHROUGH_RE = re.compile(
    r"\bif\s*\(\s*([a-zA-Z_]\w*)\s*!=\s*null\s*&&\s*\(?[^;\n]{1,140}(?:<=?|>=?)[^;\n]{1,140}\)?\s*\)\s*\{\s*\n?\s*return\s+false\s*;"
)
_PRIVATE_METHOD_DECL_RE = re.compile(
    r"^\s*private\s+(?:static\s+)?(?:final\s+)?(?:synchronized\s+)?(?:<[^>]+>\s+)?"
    r"[A-Za-z_][\w<>\[\].,\s?]*\s+([a-z_][A-Za-z0-9_]*)\s*\([^;]*\)\s*(?:throws\s+[\w.,\s]+)?\{"
)
_SKIP_PRIVATE_METHODS: Set[str] = {
    "readObject", "writeObject", "readResolve", "writeReplace", "readObjectNoData",
}
_REFLECTION_ANNOT_RE = re.compile(
    r"@(?:PostConstruct|PreDestroy|Scheduled|EventListener|TransactionalEventListener|"
    r"Bean|Async|InitBinder|ExceptionHandler|ModelAttribute|Pointcut|Around|Before|After)\b"
)


def _leading_indent(line: str) -> int:
    expanded = line.replace("\t", "    ")
    return len(expanded) - len(expanded.lstrip(" "))


def _find_siblings(file_path: str, repo_root: Optional[str] = None) -> List[str]:
    full = file_path
    if repo_root and not os.path.isabs(file_path):
        full = os.path.join(repo_root, file_path)
    parent = os.path.dirname(full)
    if not parent or not os.path.isdir(parent):
        return []
    base = os.path.basename(full)
    found: List[str] = []
    try:
        for fn in sorted(os.listdir(parent)):
            if fn != base and _SIBLING_DATA_FILE_RE.search(fn):
                found.append(fn)
    except OSError:
        return []
    return found[:4]


def _parse_hunks(diff_text: str) -> List[Dict[str, Any]]:
    """Delegate unified diff hunk parsing to shared git_utils implementation."""
    return parse_unified_diff_hunks(diff_text)


def extract_added_line_numbers(diff_text: str) -> Set[int]:
    """Extract exact 1-based line numbers of '+' added lines from any unified diff."""
    return extract_diff_added_lines(diff_text)


def build_synthetic_added_diff(content: str) -> str:
    """Create a synthetic unified diff treating all lines as added (for brand-new untracked files)."""
    lines = content.splitlines()
    if not lines:
        return ""
    header = f"@@ -0,0 +1,{len(lines)} @@\n"
    return header + "\n".join("+" + ln for ln in lines) + "\n"


def analyze_file_diff_design_signals(
    file_path: str,
    diff_text: str,
    content: str,
    repo_root: Optional[str] = None,
    include_layer_leak: bool = True,
    is_new_file: bool = False,
) -> List[Dict[str, Any]]:
    """
    Analyze a single Java file's diff + full content for architecture & hotpath design signals.
    Returns a list of signal dicts:
      {signal_id, severity, file_path, line_no, snippet, message, fix_suggestion}
    """
    if not file_path.endswith(".java") or _is_java_test_path(file_path):
        return []
    if not diff_text or not content:
        return []

    hunks = _parse_hunks(diff_text)
    if not hunks:
        return []

    added_lines: Set[int] = set()
    for h in hunks:
        for ln, _txt in h["added"]:
            added_lines.add(ln)
    if not added_lines:
        return []

    raw_lines = content.splitlines()
    suppressions, _ = extract_line_suppressions(raw_lines)
    masked = mask_comments(file_path, content)
    masked_lines = masked.splitlines()

    signals: List[Dict[str, Any]] = []
    seen_keys: Set[Tuple[str, int]] = set()

    def _emit(sig_id: str, line_no: int, snippet: str, message: str, fix: str) -> None:
        if sig_id in suppressions.get(line_no, {}):
            return
        if (sig_id, line_no) in seen_keys:
            return
        seen_keys.add((sig_id, line_no))
        signals.append(
            {
                "signal_id": sig_id,
                "severity": "WARN",
                "file_path": file_path,
                "line_no": line_no,
                "snippet": snippet.strip()[:90],
                "message": message,
                "fix_suggestion": fix,
            }
        )

    base = os.path.basename(file_path)
    is_logic_class = not _DATA_OR_TEST_FILE_RE.search(base)
    siblings = _find_siblings(file_path, repo_root=repo_root)
    sibling_suffix = (
        f" (existing in package: {', '.join(siblings)})" if siblings else ""
    )

    # 1. DESIGN-001-LAYER-LEAK: Logic-layer locale hardcoding / multi-lang wordlist
    if include_layer_leak and is_logic_class:
        const_lines: Set[int] = set()
        for ln in sorted(added_lines):
            if ln < 1 or ln > len(masked_lines):
                continue
            ml = masked_lines[ln - 1]
            rl = raw_lines[ln - 1]
            if not ml.strip() or is_logger_or_exception_context(rl):
                continue
            m_loc = _LOCALE_COND_RE.search(ml)
            if m_loc:
                loc = m_loc.group(1) or m_loc.group(2) or m_loc.group(3)
                _emit(
                    "DESIGN-001-LAYER-LEAK",
                    ln,
                    rl,
                    f"[Layer-leak signal] Logic class adds hardcoded locale branch ({loc}){sibling_suffix}; move to data-driven lexicon/config model",
                    "Move locale rules and wordlists to *Registry / *Config / *Spec with hot-reload; keep the logic layer locale-agnostic.",
                )
                continue
            m_const = _LOCALE_CONST_RE.search(ml)
            if m_const:
                const_lines.add(ln)
                _emit(
                    "DESIGN-001-LAYER-LEAK",
                    ln,
                    rl,
                    f"[Layer-leak signal] Logic class adds locale wordlist/threshold constant ({m_const.group(1)}){sibling_suffix}, bypassing config hot-reload",
                    "Move wordlists and thresholds into *Registry / *Config to avoid dual sources of truth alongside hot-reloaded config.",
                )

        for m_col in _STATIC_COLLECTION_RE.finditer(masked):
            ln = masked[: m_col.start()].count("\n") + 1
            end_ln = masked[: m_col.end()].count("\n") + 1
            if not (set(range(ln, end_ln + 1)) & added_lines):
                continue
            same_stmt_const = any(
                ln == cl or (ln == cl + 1 and cl <= len(raw_lines) and not raw_lines[cl - 1].rstrip().endswith(";"))
                for cl in const_lines
            )
            if same_stmt_const:
                continue
            inner = m_col.group(1) or m_col.group(2) or ""
            items = {tok.strip() for tok in _NON_ASCII_LITERAL_RE.findall(inner) if len(tok.strip()) <= 16}
            if len(items) >= 3:
                rl = raw_lines[ln - 1] if ln <= len(raw_lines) else m_col.group(0)
                if not is_logger_or_exception_context(rl):
                    _emit(
                        "DESIGN-001-LAYER-LEAK",
                        ln,
                        rl,
                        f"[Layer-leak signal] Logic class adds hardcoded multi-language wordlist ({len(items)} entries){sibling_suffix}; move to lexicon/config class",
                        "Move wordlists down to *Registry / *Config to support no-deploy hot-reload and multi-locale extensibility.",
                    )

    # 2. DESIGN-002-LEGACY-BYPASS: Wrapping existing call in new `if (...)` or adding cross-method mutable flag
    if not is_new_file:
        for h in hunks:
            removed_calls: Dict[str, int] = {}
            for rem in h["removed"]:
                s = rem.strip()
                if (
                    len(s) >= 12
                    and _METHOD_CALL_STMT_RE.match(s)
                    and not s.startswith(("log.", "logger.", "LOG.", "LOGGER.", "Assert.", "System."))
                ):
                    removed_calls[s] = _leading_indent(rem)

            if removed_calls:
                has_added_if = any(
                    re.match(r"^\s*if\s*\(", txt) for _ln, txt in h["added"]
                )
                if has_added_if:
                    for ln, txt in h["added"]:
                        s = txt.strip()
                        if s in removed_calls and _leading_indent(txt) > removed_calls[s]:
                            _emit(
                                "DESIGN-002-LEGACY-BYPASS",
                                ln,
                                txt,
                                f"[Legacy-path bypass signal] Existing call `{s}` is wrapped in a new conditional branch and may skip legacy interception/cleanup",
                                "Verify the pass-through path leaves legacy flow untouched and state-free; if replacing legacy logic, sunset it via config or explicit approval.",
                            )

            if len(raw_lines) >= 300:
                for ln, txt in h["added"]:
                    if ln < 1 or ln > len(masked_lines):
                        continue
                    m_flag = _CROSS_METHOD_FLAG_RE.match(masked_lines[ln - 1])
                    if m_flag:
                        _emit(
                            "DESIGN-002-LEGACY-BYPASS",
                            ln,
                            txt,
                            f"[Implicit state-flag signal] Added cross-method instance boolean flag `{m_flag.group(1)}` to an existing large class; risks reentrancy/stale state and implicit downstream control-flow shifts",
                            "Pass decisions via explicit return values instead of mutable instance flags that implicitly bypass legacy paths across methods.",
                        )

    # 3. DESIGN-003-HOTPATH-COST: Duplicate Normalizer.normalize or heavy call hoisted before cheap early-return
    norm_positions = [m.start() for m in re.finditer(r"\bNormalizer\.normalize\s*\(", masked)]
    if len(norm_positions) >= 2:
        for pos in norm_positions:
            ln = masked[:pos].count("\n") + 1
            if ln in added_lines and ln <= len(raw_lines):
                _emit(
                    "DESIGN-003-HOTPATH-COST",
                    ln,
                    raw_lines[ln - 1],
                    f"[Hot-path duplicate work signal] File contains {len(norm_positions)} `Normalizer.normalize(...)` calls; may normalize the same input repeatedly",
                    "Reuse normalized text from the main flow or skip Normalizer for pure ASCII input to avoid hot-path allocations.",
                )

    for ln in sorted(added_lines):
        if ln < 1 or ln > len(masked_lines):
            continue
        ml = masked_lines[ln - 1]
        rl = raw_lines[ln - 1]
        if is_logger_or_exception_context(rl):
            continue

        # 3b. Expensive regex/key-match placed before cheap env/feature-flag check in `if (A && B)`
        m_and = _IF_AND_SPLIT_RE.search(ml)
        if m_and:
            lhs, rhs = m_and.group(1), m_and.group(2)
            if (
                _EXPENSIVE_MATCH_LHS_RE.search(lhs)
                and not _CHEAP_GATE_LHS_GUARD_RE.search(lhs)
                and _CHEAP_GATE_RHS_RE.search(rhs)
            ):
                _emit(
                    "DESIGN-003-HOTPATH-COST",
                    ln,
                    rl,
                    "[Hot-path short-circuit order signal] Regex/key matching runs before env or feature-flag guard, incurring matching cost even when disabled",
                    "Put O(1) env/grayscale switch checks on the left side of `&&` to short-circuit first (e.g., `isSigEnabled() && isTargetKey(k)`).",
                )

        m_heavy = _HEAVY_HOTPATH_CALL_RE.search(ml)
        if not m_heavy:
            continue
        # Skip static final Pattern.compile field declarations
        if "Pattern.compile" in m_heavy.group(0) and re.search(r"\bstatic\b", ml):
            continue
        added_indent = _leading_indent(rl)
        lookahead_end = min(len(masked_lines), ln + 25)
        for next_ln in range(ln + 1, lookahead_end + 1):
            nml = masked_lines[next_ln - 1]
            nrl = raw_lines[next_ln - 1]
            if not nml.strip():
                continue
            next_indent = _leading_indent(nrl)
            # Stop if we exited the enclosing block/method
            if nml.strip() == "}" and next_indent < added_indent:
                break
            if _EARLY_RETURN_GUARD_RE.search(nml) and added_indent <= next_indent:
                # Confirm there is a return shortly after the early-return guard
                ret_window = "\n".join(masked_lines[next_ln - 1 : min(len(masked_lines), next_ln + 5)])
                if re.search(r"\breturn\b", ret_window):
                    _emit(
                        "DESIGN-003-HOTPATH-COST",
                        ln,
                        rl,
                        f"[Hot-path short-circuit regression signal] Added `{m_heavy.group(0).strip()}` runs before the cheap length/early-return guard on line {next_ln}, causing wasted allocations/scans on non-matching traffic",
                        "Keep O(1) length/null/switch early-returns first and defer heavy work until the matching branch is hit.",
                    )
                    break

    # 4. DESIGN-004-NULL-FAILOPEN: `x != null && (range) { return false; }` in guard/decider classes
    if _GUARD_LIKE_FILE_RE.search(base):
        for m_null in _NULL_GUARD_FALLTHROUGH_RE.finditer(masked):
            ln = masked[: m_null.start()].count("\n") + 1
            end_ln = masked[: m_null.end()].count("\n") + 1
            if not (set(range(ln, end_ln + 1)) & added_lines):
                continue
            var_name = m_null.group(1)
            rl = raw_lines[ln - 1] if ln <= len(raw_lines) else m_null.group(0)
            _emit(
                "DESIGN-004-NULL-FAILOPEN",
                ln,
                rl,
                f"[Fail-open boundary signal] Guard `{var_name} != null && (...)` returns false only when non-null; `{var_name} == null` skips the boundary check and falls through",
                f"If the contract requires fail-open when uncertain, use `if ({var_name} == null || ...)`; if null fall-through is intentional, document it explicitly.",
            )

    # 5. DESIGN-005-UNUSED-PRIVATE: Newly added private method with 0 call-site references in the file
    for ln in sorted(added_lines):
        if ln > len(masked_lines):
            continue
        ml = masked_lines[ln - 1]
        m_priv = _PRIVATE_METHOD_DECL_RE.match(ml)
        if not m_priv:
            continue
        mname = m_priv.group(1)
        if mname in _SKIP_PRIVATE_METHODS:
            continue
        # Skip framework/reflection-annotated methods
        prev_window = "\n".join(raw_lines[max(0, ln - 5) : ln - 1])
        if _REFLECTION_ANNOT_RE.search(prev_window):
            continue
        call_matches = re.findall(rf"(?:\b{re.escape(mname)}\s*\(|::{re.escape(mname)}\b)", masked)
        if len(call_matches) <= 1:
            rl = raw_lines[ln - 1] if ln <= len(raw_lines) else ml
            _emit(
                "DESIGN-005-UNUSED-PRIVATE",
                ln,
                rl,
                f"[Unused private method signal] Newly added private method `{mname}()` has no call sites in this file and looks like dead code",
                "Wire up the intended call site or delete the unused private helper to prevent dead-code accumulation.",
            )

    # 6. DESIGN-006-INDENT-NOISE: Pure whitespace/indentation-only churn in hunks with no structural block change
    if not is_new_file:
        indent_noise_lines: List[Tuple[int, str]] = []
        for h in hunks:
            if not h["removed"] or not h["added"]:
                continue
            rem_counter: Counter = Counter(r.strip() for r in h["removed"] if r.strip())
            add_counter: Counter = Counter(txt.strip() for _ln, txt in h["added"] if txt.strip())
            matched_keys = set(rem_counter.keys()) & set(add_counter.keys())
            if not matched_keys:
                continue

            # Exclude hunks where semantic edits add/remove block braces (legitimate re-indentation for if/try/for wrap)
            unmatched_rem = [r for r in h["removed"] if r.strip() and r.strip() not in matched_keys]
            unmatched_add = [txt for _ln, txt in h["added"] if txt.strip() and txt.strip() not in matched_keys]
            has_structural_brace = any(
                ("{" in s or "}" in s) for s in (unmatched_rem + unmatched_add)
            )
            if has_structural_brace:
                continue

            rem_raw_by_stripped: Dict[str, List[str]] = {}
            for r in h["removed"]:
                rs = r.strip()
                if rs in matched_keys:
                    rem_raw_by_stripped.setdefault(rs, []).append(r)

            for ln, txt in h["added"]:
                ts = txt.strip()
                if ts not in rem_raw_by_stripped or not rem_raw_by_stripped[ts]:
                    continue
                orig_raw = rem_raw_by_stripped[ts].pop(0)
                if orig_raw != txt:
                    indent_noise_lines.append((ln, txt))

        if len(indent_noise_lines) >= 3:
            first_ln, first_txt = indent_noise_lines[0]
            _emit(
                "DESIGN-006-INDENT-NOISE",
                first_ln,
                first_txt,
                f"[Minimal-diff noise signal] Detected {len(indent_noise_lines)} whitespace/indentation-only lines without structural block changes, polluting the diff",
                "Do not reformat or re-indent unrelated lines in hotfixes or feature diffs; revert incidental whitespace churn to keep the diff minimal.",
            )

    return signals


def signals_to_violations(
    signals: List[Dict[str, Any]],
    existing_violations: Optional[List[Violation]] = None,
) -> List[Violation]:
    """
    Convert design signal dicts into advisory Violation objects (`severity="WARN"`, `strict_upgrade=False`),
    deduplicating `DESIGN-001-LAYER-LEAK` against `LESSON-007-LOCALE-GUARD` on the same file & line.
    """
    lesson7_locs: Set[Tuple[str, int]] = set()
    if existing_violations:
        for v in existing_violations:
            if v.rule_id == "LESSON-007-LOCALE-GUARD":
                lesson7_locs.add((os.path.normpath(v.file_path), v.line_no))

    out: List[Violation] = []
    for sig in signals:
        sig_id = sig["signal_id"]
        fp = sig["file_path"]
        ln = int(sig["line_no"])
        if sig_id == "DESIGN-001-LAYER-LEAK" and (os.path.normpath(fp), ln) in lesson7_locs:
            continue
        out.append(
            Violation(
                rule_id=sig_id,
                file_path=fp,
                line_no=ln,
                line_content=sig.get("snippet", ""),
                message=sig.get("message", ""),
                fix_suggestion=sig.get("fix_suggestion", ""),
                severity="WARN",
                pack="core",
                strict_upgrade=False,
            )
        )
    return out


def collect_staged_design_signals(
    repo_path: Optional[str],
    ignore_patterns: Optional[List[str]] = None,
    existing_violations: Optional[List[Violation]] = None,
) -> List[Violation]:
    """Collect advisory architecture & hotpath design signals from Git staged Java diffs."""
    cmd_prefix = ["git"]
    if repo_path:
        cmd_prefix.extend(["-C", repo_path])

    try:
        ns_res = subprocess.run(
            cmd_prefix + ["diff", "--cached", "--name-status", "--diff-filter=ACMR"],
            capture_output=True,
            text=True,
        )
    except OSError as exc:
        return fail_open("design_signals.collect_staged_diff", exc, default=[])
    if ns_res.returncode != 0 or not ns_res.stdout.strip():
        return []

    abs_repo = os.path.abspath(repo_path) if repo_path else os.getcwd()
    signals: List[Dict[str, Any]] = []
    for raw in ns_res.stdout.splitlines():
        parts = raw.split("\t")
        if len(parts) < 2:
            continue
        status = parts[0].strip()
        rel_p = parts[2].strip() if status.startswith("R") and len(parts) >= 3 else parts[1].strip()
        if not rel_p.endswith(".java") or _is_java_test_path(rel_p):
            continue
        if is_guard_fixture_path(os.path.join(abs_repo, rel_p)):
            continue
        if ignore_patterns and is_ignored(rel_p, ignore_patterns, repo_root=repo_path):
            continue

        try:
            d_res = subprocess.run(
                cmd_prefix + ["diff", "--cached", "-U3", "--", rel_p],
                capture_output=True,
            )
            s_res = subprocess.run(
                cmd_prefix + ["show", f":{rel_p}"],
                capture_output=True,
            )
        except OSError as exc:
            fail_open(f"design_signals.staged_file:{rel_p}", exc)
            continue
        if d_res.returncode != 0 or s_res.returncode != 0:
            continue
        diff_text = d_res.stdout.decode("utf-8", errors="replace")
        content = s_res.stdout.decode("utf-8", errors="replace")
        if not diff_text or not content:
            continue
        signals.extend(
            analyze_file_diff_design_signals(
                rel_p,
                diff_text,
                content,
                repo_root=repo_path,
                include_layer_leak=True,
                is_new_file=status.startswith("A"),
            )
        )

    return signals_to_violations(signals, existing_violations=existing_violations)


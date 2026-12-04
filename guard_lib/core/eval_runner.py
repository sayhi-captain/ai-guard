# -*- coding: utf-8 -*-
"""
Incidents-as-Evals Regression Runner
------------------------------------
Evaluates static guard rules against curated historical incident/revert slices
(positive recall cases) and known-clean production code slices (false-positive
guardrail cases), inspired by continuous reviewer evaluation practices.
"""

import json
import os
from typing import Any, Dict, List, Optional, Set

from guard_lib import BASE_DIR
from guard_lib.core.i18n import t
from guard_lib.core.scanner import scan_text

DEFAULT_EVAL_SUITE_PATH = os.path.join(BASE_DIR, "tests", "evals", "incidents.json")


def load_eval_suite(eval_path: Optional[str] = None) -> Dict[str, Any]:
    """Load an incidents/clean-baseline eval suite JSON file."""
    target = os.path.abspath(eval_path) if eval_path else DEFAULT_EVAL_SUITE_PATH
    if not os.path.isfile(target):
        raise FileNotFoundError(f"Eval suite not found: {target}")
    with open(target, "r", encoding="utf-8") as fp:
        data = json.load(fp)
    if not isinstance(data, dict):
        raise ValueError(f"Eval suite must be a JSON object: {target}")
    return {
        "path": target,
        "name": str(data.get("name") or os.path.basename(target)),
        "version": str(data.get("version") or "1.0"),
        "positive_cases": list(data.get("positive_cases") or []),
        "clean_cases": list(data.get("clean_cases") or []),
    }


def run_eval_suite(
    eval_path: Optional[str] = None,
    enabled_packs: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """Run positive incident recall and clean-baseline false-positive evaluation."""
    suite = load_eval_suite(eval_path)
    pos_cases = suite["positive_cases"]
    clean_cases = suite["clean_cases"]

    pos_results: List[Dict[str, Any]] = []
    missed_cases: List[Dict[str, Any]] = []
    pos_hits = 0

    for case in pos_cases:
        cid = str(case.get("id") or "")
        title = str(case.get("title") or cid)
        file_name = str(case.get("file_name") or "src/main/java/EvalCase.java")
        code = str(case.get("code") or "")
        expected = [str(r) for r in (case.get("expected_rules") or []) if str(r)]
        repo_stack = case.get("repo_stack") or {"is_java_project": file_name.endswith(".java")}

        violations = scan_text(
            file_name,
            code,
            repo_stack=repo_stack,
            is_commit_mode=True,
            enabled_packs=enabled_packs,
        )
        actual_ids = sorted({v.rule_id for v in violations})
        matched = all(exp in actual_ids for exp in expected) if expected else bool(actual_ids)
        if matched:
            pos_hits += 1
        else:
            missed_cases.append(
                {
                    "id": cid,
                    "title": title,
                    "file_name": file_name,
                    "expected_rules": expected,
                    "actual_rules": actual_ids,
                }
            )
        pos_results.append(
            {
                "id": cid,
                "title": title,
                "matched": matched,
                "expected_rules": expected,
                "actual_rules": actual_ids,
            }
        )

    clean_results: List[Dict[str, Any]] = []
    fp_cases: List[Dict[str, Any]] = []
    blocking_fp_cases: List[Dict[str, Any]] = []

    for case in clean_cases:
        cid = str(case.get("id") or "")
        title = str(case.get("title") or cid)
        file_name = str(case.get("file_name") or "src/main/java/CleanCase.java")
        code = str(case.get("code") or "")
        allowed = set(str(r) for r in (case.get("allowed_rules") or []))
        repo_stack = case.get("repo_stack") or {"is_java_project": file_name.endswith(".java")}

        violations = scan_text(
            file_name,
            code,
            repo_stack=repo_stack,
            is_commit_mode=True,
            enabled_packs=enabled_packs,
        )
        unexpected = [v for v in violations if v.rule_id not in allowed]
        unexpected_blocking = [
            v for v in unexpected if v.severity == "ERROR" or v.strict_upgrade
        ]
        is_clean = len(unexpected) == 0
        if not is_clean:
            entry = {
                "id": cid,
                "title": title,
                "file_name": file_name,
                "unexpected_rules": sorted({v.rule_id for v in unexpected}),
                "blocking_rules": sorted({v.rule_id for v in unexpected_blocking}),
            }
            fp_cases.append(entry)
            if unexpected_blocking:
                blocking_fp_cases.append(entry)
        clean_results.append(
            {
                "id": cid,
                "title": title,
                "clean": is_clean,
                "unexpected_rules": sorted({v.rule_id for v in unexpected}),
            }
        )

    pos_total = len(pos_cases)
    clean_total = len(clean_cases)
    recall = round((pos_hits / pos_total * 100.0), 1) if pos_total else 100.0
    clean_fp_rate = round((len(fp_cases) / clean_total * 100.0), 1) if clean_total else 0.0
    blocking_fp_rate = (
        round((len(blocking_fp_cases) / clean_total * 100.0), 1) if clean_total else 0.0
    )

    return {
        "suite_name": suite["name"],
        "suite_path": suite["path"],
        "positive_total": pos_total,
        "positive_hits": pos_hits,
        "recall_pct": recall,
        "clean_total": clean_total,
        "clean_fp_count": len(fp_cases),
        "clean_fp_rate_pct": clean_fp_rate,
        "blocking_fp_count": len(blocking_fp_cases),
        "blocking_fp_rate_pct": blocking_fp_rate,
        "passed": len(missed_cases) == 0 and len(fp_cases) == 0,
        "missed_cases": missed_cases,
        "false_positive_cases": fp_cases,
        "positive_results": pos_results,
        "clean_results": clean_results,
    }


def format_eval_markdown(result: Dict[str, Any]) -> str:
    """Format eval suite summary as concise Markdown."""
    verdict = "✅ PASS" if result.get("passed") else "❌ FAIL"
    lines = [
        t(
            "core.eval_runner.report_title",
            "# 🧪 Incident & False-Positive Regression Eval Report ({verdict})",
            verdict=verdict,
        ),
        "",
        t(
            "core.eval_runner.suite_line",
            "- **Eval Suite**: `{name}` (`{path}`)",
            name=result["suite_name"],
            path=result["suite_path"],
        ),
        t(
            "core.eval_runner.recall_line",
            "- **Incident Recall**: **{hits}/{total}** (`{pct}%`)",
            hits=result["positive_hits"],
            total=result["positive_total"],
            pct=result["recall_pct"],
        ),
        t(
            "core.eval_runner.fp_line",
            "- **Clean Baseline FP**: **{fp}/{total}** (`{pct}%` | Blocking FPs: `{blocking}`)",
            fp=result["clean_fp_count"],
            total=result["clean_total"],
            pct=result["clean_fp_rate_pct"],
            blocking=result["blocking_fp_count"],
        ),
        "",
    ]
    if result.get("missed_cases"):
        lines.append(t("core.eval_runner.missed_heading", "## ❌ Missed Incident Samples"))
        no_hit = t("core.eval_runner.no_hit", "none")
        for m in result["missed_cases"]:
            lines.append(
                t(
                    "core.eval_runner.missed_item",
                    "- `{id}` {title} (`{file_name}`): expected `{expected}` vs actual `{actual}`",
                    id=m["id"],
                    title=m["title"],
                    file_name=m["file_name"],
                    expected=", ".join(m["expected_rules"]),
                    actual=", ".join(m["actual_rules"]) or no_hit,
                )
            )
        lines.append("")
    if result.get("false_positive_cases"):
        lines.append(t("core.eval_runner.fp_heading", "## ⚠️ Clean Sample False Positives"))
        for fp in result["false_positive_cases"]:
            lines.append(
                t(
                    "core.eval_runner.fp_item",
                    "- `{id}` {title} (`{file_name}`): unexpected `{rules}`",
                    id=fp["id"],
                    title=fp["title"],
                    file_name=fp["file_name"],
                    rules=", ".join(fp["unexpected_rules"]),
                )
            )
        lines.append("")
    if result.get("passed"):
        lines.append(
            t(
                "core.eval_runner.all_passed",
                "✅ All historical incident samples recalled accurately with zero false positives on clean baseline.",
            )
        )
    return "\n".join(lines)

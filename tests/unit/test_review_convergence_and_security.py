# -*- coding: utf-8 -*-
"""
Unit & Behavioral Tests for Claude-Code-Inspired Review Enhancements:
- High-confidence static security rules (SECURITY-001 ~ SECURITY-003)
- Repository-level REVIEW.md contract & finding tier classification
- Review convergence state machine (idempotency, round limit, incremental re-review, reset)
- Two-stage code review packet & PR three-question summary (`pr-summary`)
- Incidents-as-Evals regression runner & audit convergence/feedback noise analytics
"""

import json
import os
import subprocess
import tempfile
import unittest

from guard_lib import BASE_DIR
from guard_lib.core.audit import log_review_run, record_review_feedback
from guard_lib.core.audit_analytics import (
    compute_feedback_noise_stats,
    compute_review_convergence_stats,
    generate_markdown_report,
)
from guard_lib.core.eval_runner import run_eval_suite
from guard_lib.core.scanner import scan_text
from guard_lib.hygiene.doc_gardener import scan_docs
from guard_lib.hygiene.review_helper import (
    analyze_diff,
    classify_review_findings,
    load_review_policy,
    render_review_packet,
)
from guard_lib.hygiene.review_state import (
    get_review_state,
    record_review_round,
    reset_review_state,
)


def _git(repo: str, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", repo, *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def _init_git_repo(tmp_dir: str) -> str:
    _git(tmp_dir, "init", "-b", "feature/review-test")
    _git(tmp_dir, "config", "user.email", "dev@example.com")
    _git(tmp_dir, "config", "user.name", "Dev")
    return tmp_dir


class TestStaticSecurityRules(unittest.TestCase):
    def test_security_001_detects_hardcoded_secrets_and_masks_snippet(self) -> None:
        bad_java = (
            "public class CloudClient {\n"
            "    private static final String AK = \"LTAI5t9876543210abcd\";\n"
            "    private static final String KEY = \"-----BEGIN RSA PRIVATE KEY-----\";\n"
            "}\n"
        )
        vs = scan_text("src/main/java/com/acme/CloudClient.java", bad_java, enabled_packs={"common"})
        sec_vs = [v for v in vs if v.rule_id == "SECURITY-001-HARDCODED-SECRET"]
        self.assertEqual(len(sec_vs), 2)
        self.assertEqual(sec_vs[0].severity, "ERROR")
        # Snippet must mask raw token middle characters
        self.assertNotIn("LTAI5t9876543210abcd", sec_vs[0].line_content)
        self.assertIn("LTAI5t98***", sec_vs[0].line_content)

    def test_security_001_allows_placeholders_and_test_files(self) -> None:
        safe_java = (
            "import org.springframework.beans.factory.annotation.Value;\n"
            "public class CloudProps {\n"
            "    @Value(\"${aliyun.oss.accessKeySecret}\")\n"
            "    private String accessKeySecret;\n"
            "    private static final String SAMPLE = \"your_api_secret_placeholder\";\n"
            "    private static final String KEY_NAME = \"ALIYUN_ACCESS_KEY_SECRET\";\n"
            "}\n"
        )
        vs = scan_text("src/main/java/com/acme/CloudProps.java", safe_java, enabled_packs={"common"})
        self.assertEqual([v for v in vs if v.rule_id == "SECURITY-001-HARDCODED-SECRET"], [])

        # Test file should be skipped by is_non_test_security_file
        test_java = 'public class CloudClientTest { String ak = "LTAI5t9876543210abcd"; }\n'
        vs_test = scan_text("src/test/java/com/acme/CloudClientTest.java", test_java, enabled_packs={"common"})
        self.assertEqual([v for v in vs_test if v.rule_id == "SECURITY-001-HARDCODED-SECRET"], [])

    def test_security_002_unsafe_deserialization(self) -> None:
        bad = (
            "import java.io.ObjectInputStream;\n"
            "import com.alibaba.fastjson.parser.ParserConfig;\n"
            "public class Loader {\n"
            "    public Object read(java.io.InputStream in) throws Exception {\n"
            "        ParserConfig.getGlobalInstance().setAutoTypeSupport(true);\n"
            "        return new ObjectInputStream(in).readObject();\n"
            "    }\n"
            "}\n"
        )
        vs = scan_text("src/main/java/com/acme/Loader.java", bad, enabled_packs={"common"})
        hits = [v for v in vs if v.rule_id == "SECURITY-002-UNSAFE-DESERIALIZATION"]
        self.assertEqual(len(hits), 2)

        # Mention in comment must not trigger
        clean = "// Never use new ObjectInputStream(in) or setAutoTypeSupport(true)\npublic class SafeLoader {}\n"
        vs_clean = scan_text("src/main/java/com/acme/SafeLoader.java", clean, enabled_packs={"common"})
        self.assertEqual([v for v in vs_clean if v.rule_id == "SECURITY-002-UNSAFE-DESERIALIZATION"], [])

    def test_security_003_spel_injection(self) -> None:
        bad = (
            "import org.springframework.expression.spel.standard.SpelExpressionParser;\n"
            "import org.springframework.expression.spel.support.StandardEvaluationContext;\n"
            "public class ExprEval {\n"
            "    public Object run(String expr, Object root) {\n"
            "        SpelExpressionParser p = new SpelExpressionParser();\n"
            "        StandardEvaluationContext ctx = new StandardEvaluationContext(root);\n"
            "        return p.parseExpression(expr).getValue(ctx);\n"
            "    }\n"
            "}\n"
        )
        vs = scan_text("src/main/java/com/acme/ExprEval.java", bad, enabled_packs={"common"})
        self.assertEqual(len([v for v in vs if v.rule_id == "SECURITY-003-SPEL-INJECTION"]), 1)

        safe = (
            "import org.springframework.expression.spel.standard.SpelExpressionParser;\n"
            "import org.springframework.expression.spel.support.SimpleEvaluationContext;\n"
            "public class SafeExprEval {\n"
            "    public Object run(String expr, Object root) {\n"
            "        SpelExpressionParser p = new SpelExpressionParser();\n"
            "        SimpleEvaluationContext ctx = SimpleEvaluationContext.forReadOnlyDataBinding().withRootObject(root).build();\n"
            "        return p.parseExpression(expr).getValue(ctx);\n"
            "    }\n"
            "}\n"
        )
        vs_safe = scan_text("src/main/java/com/acme/SafeExprEval.java", safe, enabled_packs={"common"})
        self.assertEqual([v for v in vs_safe if v.rule_id == "SECURITY-003-SPEL-INJECTION"], [])


class TestReviewPolicyAndConvergence(unittest.TestCase):
    def test_review_md_loading_precedence_and_doc_gardener_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root_review = os.path.join(tmp, "REVIEW.md")
            with open(root_review, "w", encoding="utf-8") as fp:
                fp.write("# Root Review\n" + "\n".join(f"- rule {i}" for i in range(130)) + "\n")
            pol = load_review_policy(tmp)
            self.assertTrue(pol["found"])
            self.assertEqual(pol["path"], "REVIEW.md")
            self.assertTrue(pol["over_limit"])

            # doc_gardener also tracks REVIEW.md map line budget
            doc_res = scan_docs(tmp, map_max_lines=120)
            bloated_files = [b["file"] for b in doc_res["bloated_maps"]]
            self.assertIn("REVIEW.md", bloated_files)

            # .ai-guard/REVIEW.md takes precedence over root REVIEW.md
            jg_dir = os.path.join(tmp, ".ai-guard")
            os.makedirs(jg_dir, exist_ok=True)
            with open(os.path.join(jg_dir, "REVIEW.md"), "w", encoding="utf-8") as fp:
                fp.write("# Scoped Review Policy\n- No raw SQL\n")
            pol2 = load_review_policy(tmp)
            self.assertEqual(pol2["path"], ".ai-guard/REVIEW.md")
            self.assertFalse(pol2["over_limit"])

    def test_classify_findings_tiers_and_rule_grouping(self) -> None:
        violations = [
            {"rule_id": "SECURITY-001-HARDCODED-SECRET", "file_path": "A.java", "line_no": 10, "severity": "ERROR", "message": "ak1"},
            {"rule_id": "SECURITY-001-HARDCODED-SECRET", "file_path": "B.java", "line_no": 20, "severity": "ERROR", "message": "ak2"},
            {"rule_id": "AI-HYGIENE-006-COMMENTED-CODE", "file_path": "A.java", "line_no": 30, "severity": "WARN", "strict_upgrade": False, "message": "commented"},
        ]
        classified = classify_review_findings(violations, [], [], [], [], [], [])
        self.assertEqual(classified["counts"]["important"], 2)
        self.assertEqual(classified["counts"]["nit"], 1)
        self.assertEqual(classified["counts"]["pre_existing"], 0)
        self.assertEqual(len(classified["grouped_by_rule"]), 1)
        self.assertEqual(classified["grouped_by_rule"][0]["rule_id"], "SECURITY-001-HARDCODED-SECRET")
        self.assertEqual(classified["grouped_by_rule"][0]["count"], 2)

    def test_convergence_idempotency_limit_incremental_and_reset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _init_git_repo(tmp)
            src = os.path.join(tmp, "src", "main", "java", "com", "acme")
            os.makedirs(src, exist_ok=True)
            f1 = os.path.join(src, "Demo.java")
            with open(f1, "w", encoding="utf-8") as fp:
                fp.write("public class Demo { public int v() { return 1; } }\n")
            _git(tmp, "add", ".")
            _git(tmp, "commit", "-m", "init")

            # Round 1: commit a clean change and track an important finding in convergence state
            with open(f1, "w", encoding="utf-8") as fp:
                fp.write("public class Demo { public int v() { return 10; } }\n")
            _git(tmp, "add", ".")
            _git(tmp, "commit", "-m", "round1 update")

            # Track round 1 against initial commit
            st1 = record_review_round(
                tmp,
                important_fingerprints=["LEGACY-001-SYNTAX:Demo.java:1"],
                all_fingerprints=["LEGACY-001-SYNTAX:Demo.java:1"],
                head_sha=_git(tmp, "rev-parse", "HEAD"),
                diff_hash="hash-r1",
            )
            self.assertEqual(st1["round"], 1)
            self.assertFalse(st1["limit_reached"])
            self.assertEqual(st1["repeated_fingerprints"], [])

            # Same snapshot is idempotent (does not inflate round count)
            st1_dup = record_review_round(
                tmp,
                important_fingerprints=["LEGACY-001-SYNTAX:Demo.java:1"],
                all_fingerprints=["LEGACY-001-SYNTAX:Demo.java:1"],
                head_sha=_git(tmp, "rev-parse", "HEAD"),
                diff_hash="hash-r1",
            )
            self.assertEqual(st1_dup["round"], 1)

            # Round 2 with new diff detects repeated fingerprint
            st2 = record_review_round(
                tmp,
                important_fingerprints=["LEGACY-001-SYNTAX:Demo.java:1"],
                all_fingerprints=["LEGACY-001-SYNTAX:Demo.java:1"],
                head_sha=_git(tmp, "rev-parse", "HEAD"),
                diff_hash="hash-r2",
            )
            self.assertEqual(st2["round"], 2)
            self.assertEqual(st2["repeated_fingerprints"], ["LEGACY-001-SYNTAX:Demo.java:1"])

            # Round 3 hits default review_max_rounds (3)
            st3 = record_review_round(
                tmp,
                important_fingerprints=["LEGACY-001-SYNTAX:Demo.java:1"],
                all_fingerprints=["LEGACY-001-SYNTAX:Demo.java:1"],
                head_sha=_git(tmp, "rev-parse", "HEAD"),
                diff_hash="hash-r3",
            )
            self.assertEqual(st3["round"], 3)
            self.assertTrue(st3["limit_reached"])

            # Add a clean second file in a new commit and verify --incremental only scans new diff
            f2 = os.path.join(src, "CleanHelper.java")
            with open(f2, "w", encoding="utf-8") as fp:
                fp.write("public class CleanHelper { public int ok() { return 2; } }\n")
            _git(tmp, "add", ".")
            _git(tmp, "commit", "-m", "round4 clean incremental")

            inc_analysis = analyze_diff(tmp, incremental=True, enabled_packs={"common"})
            self.assertTrue(inc_analysis["incremental_base"])
            changed_paths = [c["path"] for c in inc_analysis["changed_files"]]
            self.assertEqual(changed_paths, ["src/main/java/com/acme/CleanHelper.java"])
            self.assertEqual(inc_analysis["classified_findings"]["counts"]["important"], 0)

            # Reset clears round state
            reset_review_state(tmp)
            self.assertEqual(get_review_state(tmp)["round"], 0)

    def test_two_stage_code_packet_and_pr_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            _init_git_repo(tmp)
            with open(os.path.join(tmp, "REVIEW.md"), "w", encoding="utf-8") as fp:
                fp.write("# Repo Review Rules\n- Never break billing ledger\n")
            f1 = os.path.join(tmp, "App.java")
            with open(f1, "w", encoding="utf-8") as fp:
                fp.write("public class App {}\n")
            _git(tmp, "add", ".")
            _git(tmp, "commit", "-m", "init")
            with open(f1, "w", encoding="utf-8") as fp:
                fp.write("public class App { public int ok() { return 42; } }\n")

            analysis = analyze_diff(tmp, enabled_packs={"common"})
            code_pkt = render_review_packet("code", tmp, diff_analysis=analysis, tier="deep")
            self.assertIn("Stage 1:", code_pkt)
            self.assertIn("Stage 2:", code_pkt)
            self.assertIn("Never break billing ledger", code_pkt)
            self.assertIn("No Important Issues Found", code_pkt)
            self.assertIn("Deep Security Audit", code_pkt)

            pr_pkt = render_review_packet("pr-summary", tmp, diff_analysis=analysis, issue="手工验证通过")
            self.assertIn("## Testing", pr_pkt)
            self.assertIn("## Risk", pr_pkt)
            self.assertIn("## How to revert", pr_pkt)
            self.assertIn("手工验证通过", pr_pkt)


class TestEvalSuiteAndAuditMetrics(unittest.TestCase):
    def test_builtin_incidents_eval_suite_passes(self) -> None:
        res = run_eval_suite()
        self.assertGreaterEqual(res["positive_total"], 8)
        self.assertGreaterEqual(res["clean_total"], 4)
        self.assertEqual(res["recall_pct"], 100.0, f"Missed incidents: {res['missed_cases']}")
        self.assertEqual(res["clean_fp_count"], 0, f"Unexpected FPs: {res['false_positive_cases']}")
        self.assertTrue(res["passed"])

    def test_custom_eval_suite_detects_missed_and_fp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            eval_file = os.path.join(tmp, "custom.json")
            payload = {
                "name": "synthetic-check",
                "positive_cases": [
                    {
                        "id": "MISS-1",
                        "title": "Expected rule not triggered",
                        "file_name": "src/main/java/Clean.java",
                        "expected_rules": ["SECURITY-001-HARDCODED-SECRET"],
                        "code": "public class Clean { int a = 1; }\n",
                    }
                ],
                "clean_cases": [
                    {
                        "id": "FP-1",
                        "title": "Clean case unexpectedly violates rule",
                        "file_name": "src/main/java/Bad.java",
                        "code": "public class Bad { public void f() { var x = 1; } }\n",
                    }
                ],
            }
            with open(eval_file, "w", encoding="utf-8") as fp:
                json.dump(payload, fp)
            res = run_eval_suite(eval_path=eval_file, enabled_packs={"common"})
            self.assertFalse(res["passed"])
            self.assertEqual(res["positive_hits"], 0)
            self.assertEqual(res["clean_fp_count"], 1)

    def test_audit_convergence_and_feedback_noise_analytics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_env = os.environ.get("AI_GUARD_AUDIT_DIR")
            os.environ["AI_GUARD_AUDIT_DIR"] = tmp
            try:
                log_review_run(tmp, "feature/a", 1, False, 2, 1, source="real")
                log_review_run(tmp, "feature/a", 2, True, 0, 0, source="real")
                record_review_feedback("SECURITY-002-UNSAFE-DESERIALIZATION", "fixed", note="switched to Jackson", source="real")
                record_review_feedback("AI-HYGIENE-006-COMMENTED-CODE", "rejected", note="false positive", source="real")
                record_review_feedback("AI-HYGIENE-006-COMMENTED-CODE", "intentional", note="kept", source="real")

                report = generate_markdown_report(audit_dir=tmp)
                self.assertIn("Review 收敛效率与人工处置噪声分布", report)
                self.assertIn("cycles-to-pass", report)
                self.assertIn("SECURITY-002-UNSAFE-DESERIALIZATION", report)

                conv = compute_review_convergence_stats(
                    [{"round": 1, "converged": False}, {"round": 2, "converged": True}]
                )
                self.assertEqual(conv["avg_cycles_to_pass"], 2.0)

                fb = compute_feedback_noise_stats(
                    [
                        {"rule_id": "R1", "disposition": "fixed"},
                        {"rule_id": "R1", "disposition": "rejected"},
                    ]
                )
                self.assertEqual(fb["noise_rate_pct"], 50.0)
            finally:
                if old_env is None:
                    os.environ.pop("AI_GUARD_AUDIT_DIR", None)
                else:
                    os.environ["AI_GUARD_AUDIT_DIR"] = old_env

    def test_cli_eval_and_init_repo_review_md(self) -> None:
        r_eval = subprocess.run(
            [os.path.join(BASE_DIR, "bin", "guard-audit"), "--eval", "--strict", "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(r_eval.returncode, 0, r_eval.stderr)
        data = json.loads(r_eval.stdout)
        self.assertTrue(data["passed"])

        with tempfile.TemporaryDirectory() as tmp:
            r_init = subprocess.run(
                [
                    os.path.join(BASE_DIR, "bin", "guard-hygiene"),
                    "init-repo",
                    "--dir",
                    tmp,
                    "--with-review-md",
                    "--out",
                    os.path.join(tmp, "AGENTS.md"),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(r_init.returncode, 0, r_init.stderr)
            self.assertTrue(os.path.isfile(os.path.join(tmp, "REVIEW.md")))


if __name__ == "__main__":
    unittest.main()

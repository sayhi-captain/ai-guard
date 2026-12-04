# -*- coding: utf-8 -*-
"""
Fast Unit & Component Test Suite (C3)
-------------------------------------
Covers pure functions and core workflows in sub-second execution time:
- Unified diff parsing & inline suppressions (including unsuppressible redlines)
- Safe-mode fail_open diagnostics
- Unified config (.ai-guard/config.json) & local declarative packs (E2, E3)
- SARIF 2.1.0 & `ai-guard ci` MR gate (E4, E5)
- Audit source classification & test-noise filtering
- Critical paths B1 (PreToolUse inject), B2 (max_changed_lines/mixed refactor), B3 (verify receipt)
- Content-based duplication detection (D1), AI-HYGIENE-006/007 (D2/D3), DESIGN-005 (D5), Churn (D4)
- Doc Gardener A4 (applies_to + DOC-IMPACT) & A5 (active plans), Review B4/B5, Hook latency F3
"""

import json
import os
import subprocess
import tempfile
import unittest

from guard_lib.agent_hook.handler import _consume_pending_alert, _handle_pre_tool_use
from guard_lib.cli.ai_guard_cli import run_ci_subcommand
from guard_lib.core.audit import classify_audit_source
from guard_lib.core.audit_analytics import analyze_audit, compute_hook_latency_stats
from guard_lib.core.config import load_repo_config
from guard_lib.core.git_utils import extract_diff_added_lines, parse_unified_diff_hunks
from guard_lib.core.safe_mode import fail_open, get_safe_mode_events, reset_safe_mode_events
from guard_lib.core.sarif import build_sarif_report
from guard_lib.core.scanner import extract_line_suppressions, scan_text
from guard_lib.hygiene.churn_analyzer import analyze_churn
from guard_lib.hygiene.content_dedup import scan_content_duplicates
from guard_lib.hygiene.critical_paths import (
    evaluate_diff_critical_paths,
    glob_match_path,
    verify_critical_paths_receipt,
)
from guard_lib.hygiene.design_signals import analyze_file_diff_design_signals
from guard_lib.hygiene.doc_gardener import (
    find_doc_impacts_for_files,
    parse_doc_front_matter,
)
from guard_lib.hygiene.review_helper import analyze_diff, render_review_packet


def _init_git_repo(repo_dir: str) -> None:
    subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.email", "tester@example.com"], cwd=repo_dir, check=True)
    # Isolate unit-test temp git repo hooks from global audit directory
    empty_hooks = os.path.join(repo_dir, ".git", "hooks")
    os.makedirs(empty_hooks, exist_ok=True)
    subprocess.run(["git", "config", "core.hooksPath", empty_hooks], cwd=repo_dir, check=True)


class TestCoreFoundations(unittest.TestCase):
    def test_unified_diff_parsing(self) -> None:
        diff = "@@ -10,0 +11,3 @@\n+line11\n+line12\n+line13\n@@ -20,2 +23,1 @@\n-old\n+new23\n"
        hunks = parse_unified_diff_hunks(diff)
        self.assertEqual(len(hunks), 2)
        added = extract_diff_added_lines(diff)
        self.assertEqual(added, {11, 12, 13, 23})

    def test_inline_suppression_and_unsuppressible_redline(self) -> None:
        code = (
            "// guard:ignore LESSON-003-009-LOCK-BAN try bypass\n"
            'String sql = "SELECT id FROM t FOR UPDATE";\n'
            "// guard:ignore LEGACY-014-SELECT-STAR approved reporting query\n"
            'String q = "SELECT * FROM report";\n'
        )
        sup, warns = extract_line_suppressions(code.splitlines())
        self.assertEqual(warns, [])
        self.assertIn("LEGACY-014-SELECT-STAR", sup[4])

        violations = scan_text("Demo.java", code, is_commit_mode=True)
        rids = {v.rule_id for v in violations}
        self.assertIn("LESSON-003-009-LOCK-BAN", rids)
        self.assertNotIn("LEGACY-014-SELECT-STAR", rids)

    def test_safe_mode_fail_open_records_events(self) -> None:
        reset_safe_mode_events()
        res = fail_open("unit.test.ctx", ValueError("boom"), default=42)
        self.assertEqual(res, 42)
        events = get_safe_mode_events()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["context"], "unit.test.ctx")
        self.assertEqual(events[0]["error_type"], "ValueError")


class TestConfigAndLocalPacks(unittest.TestCase):
    def test_unified_config_and_local_pack_rules(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            jg_dir = os.path.join(td, ".ai-guard")
            packs_dir = os.path.join(jg_dir, "packs")
            os.makedirs(packs_dir, exist_ok=True)
            with open(os.path.join(jg_dir, "config.json"), "w", encoding="utf-8") as fp:
                json.dump({"packs": ["common"], "thresholds": {"doc_map_max_lines": 100}}, fp)
            with open(os.path.join(packs_dir, "custom.json"), "w", encoding="utf-8") as fp:
                json.dump(
                    {
                        "name": "repo-custom",
                        "rules": [
                            {
                                "id": "LOCAL-001-NO-SLEEP",
                                "name": "No Thread.sleep",
                                "severity": "ERROR",
                                "file_types": [".java"],
                                "patterns": [[r"\bThread\.sleep\s*\(", "禁止直接 Thread.sleep"]],
                                "fix": "改用调度器",
                            }
                        ],
                    },
                    fp,
                )

            cfg = load_repo_config(td)
            self.assertEqual(cfg["thresholds"]["doc_map_max_lines"], 100)
            self.assertIn(".ai-guard/config.json", cfg["sources"])

            violations = scan_text(
                os.path.join(td, "Worker.java"),
                "public class Worker { void f() throws Exception { Thread.sleep(100); } }\n",
                repo_path=td,
                is_commit_mode=True,
            )
            rids = [v.rule_id for v in violations]
            self.assertIn("LOCAL-001-NO-SLEEP", rids)


class TestSarifAndCiGate(unittest.TestCase):
    def test_sarif_210_structure_and_ci_blocking(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _init_git_repo(td)
            good_p = os.path.join(td, "App.java")
            with open(good_p, "w", encoding="utf-8") as fp:
                fp.write("public class App { public String ok() { return \"a\"; } }\n")
            subprocess.run(["git", "add", "."], cwd=td, check=True)
            subprocess.run(["git", "commit", "--no-verify", "-q", "-m", "base"], cwd=td, check=True)
            base_sha = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=td, capture_output=True, text=True, check=True
            ).stdout.strip()

            # Introduce an ERROR violation on HEAD
            with open(good_p, "w", encoding="utf-8") as fp:
                fp.write('import jakarta.servlet.http.HttpServletRequest;\npublic class App {}\n')
            subprocess.run(["git", "add", "."], cwd=td, check=True)
            subprocess.run(["git", "commit", "--no-verify", "-q", "-m", "bad"], cwd=td, check=True)

            # Capture SARIF via build_sarif_report & run_ci_subcommand exit code
            violations = scan_text(good_p, 'import jakarta.servlet.http.HttpServletRequest;\n', repo_path=td)
            sarif = build_sarif_report(violations, repo_path=td)
            self.assertEqual(sarif["version"], "2.1.0")
            self.assertEqual(sarif["runs"][0]["tool"]["driver"]["name"], "ai-guard")
            self.assertEqual(sarif["runs"][0]["results"][0]["ruleId"], "LEGACY-002-JAKARTA")

            rc = run_ci_subcommand(["--base", base_sha, "--dir", td, "--format", "sarif"])
            self.assertEqual(rc, 1)


class TestAuditSourceAndLatency(unittest.TestCase):
    def test_source_filtering_excludes_temp_dir_noise(self) -> None:
        self.assertEqual(classify_audit_source("/private/var/folders/xx/tmp123"), "test")
        self.assertEqual(classify_audit_source("/Users/dev/my-service"), "real")

        with tempfile.TemporaryDirectory() as ad:
            with open(os.path.join(ad, "bypasses.jsonl"), "w", encoding="utf-8") as fp:
                # Legacy temp-dir pollution (no source field)
                fp.write(
                    json.dumps(
                        {
                            "timestamp": "2026-11-29 10:00:00",
                            "rule_id": "LEGACY-003-JUNIT5",
                            "repo_path": "/private/var/folders/ab/cd/T/tmp123",
                            "branch": "main",
                            "bypass_reason": "GIT_NO_VERIFY",
                        }
                    )
                    + "\n"
                )
                # Real business record
                fp.write(
                    json.dumps(
                        {
                            "timestamp": "2026-11-29 10:05:00",
                            "source": "real",
                            "rule_id": "LEGACY-003-JUNIT5",
                            "repo_path": "/Users/dev/real-app",
                            "branch": "feat/x",
                            "bypass_reason": "GIT_NO_VERIFY",
                        }
                    )
                    + "\n"
                )
            res_default = analyze_audit(audit_dir=ad, include_test=False)
            self.assertEqual(res_default["summary"]["bypasses_total"], 1)
            self.assertEqual(res_default["summary"]["filtered_test_count"], 1)

            res_all = analyze_audit(audit_dir=ad, include_test=True)
            self.assertEqual(res_all["summary"]["bypasses_total"], 2)

    def test_hook_latency_p95_budget(self) -> None:
        hooks = [
            {"hook_event": "post-tool-use", "duration_ms": 120.0},
            {"hook_event": "post-tool-use", "duration_ms": 250.0},
            {"hook_event": "post-tool-use", "duration_ms": 1450.0},
        ]
        stats = compute_hook_latency_stats(hooks, budget_ms=1000.0)
        self.assertTrue(stats["budget_exceeded"])
        self.assertGreater(stats["post_tool_p95_ms"], 1000.0)


class TestCriticalPaths(unittest.TestCase):
    def test_glob_match_double_star(self) -> None:
        self.assertTrue(glob_match_path("src/main/java/com/a/schedule/CallSchedulerService.java", "**/schedule/**/CallScheduler*.java"))
        self.assertFalse(glob_match_path("src/main/java/com/a/other/Foo.java", "**/schedule/**/CallScheduler*.java"))

    def test_b1_b2_b3_critical_paths_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            jg = os.path.join(td, ".ai-guard")
            os.makedirs(jg, exist_ok=True)
            with open(os.path.join(jg, "critical-paths.json"), "w", encoding="utf-8") as fp:
                json.dump(
                    [
                        {
                            "id": "outbound-schedule",
                            "paths": ["**/schedule/**/CallScheduler*.java"],
                            "owner": "joshchen",
                            "invariants": ["epoch 毫秒契约不可破坏(LSN-005)"],
                            "tests": ["**/schedule/**/*Test.java"],
                            "max_changed_lines": 50,
                            "require": ["tests_touched_or_run"],
                        }
                    ],
                    fp,
                )

            target = os.path.join(td, "src/main/java/schedule/CallScheduler.java")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8") as fp:
                fp.write("public class CallScheduler {}\n")

            # B1: PreToolUse injects invariant into pending alert for Antigravity
            conv_id = "unit-test-cp-conv"
            rc = _handle_pre_tool_use(
                "antigravity",
                {
                    "conversationId": conv_id,
                    "cwd": td,
                    "toolCall": {"name": "edit_file", "args": {"Path": target}},
                },
                None,
                None,
                no_audit=True,
            )
            self.assertEqual(rc, 0)
            consumed = _consume_pending_alert(conv_id)
            self.assertIsNotNone(consumed)
            assert consumed is not None
            self.assertIn("outbound-schedule", consumed[0])
            self.assertIn("LSN-005", consumed[0])

            # B2: Diff size & mixed refactor check
            findings = evaluate_diff_critical_paths(
                td,
                [
                    {"path": "src/main/java/schedule/CallScheduler.java", "status": "M", "added": 60, "deleted": 10},
                    {"path": "src/main/java/schedule/CallSchedulerHelper.java", "status": "R100", "added": 0, "deleted": 0},
                ],
            )
            rids = {f["rule_id"] for f in findings}
            self.assertIn("CRITICAL-PATH-MAX-LINES", rids)
            self.assertIn("CRITICAL-PATH-MIXED-REFACTOR", rids)

            # B3: Receipt verification fails without matching test, passes with matching test
            ok_fail, errs = verify_critical_paths_receipt(
                td,
                ["src/main/java/schedule/CallScheduler.java"],
                {"mode": "changed-tests", "ran_tests": True, "executed_test_files": ["src/test/java/other/OtherTest.java"]},
            )
            self.assertFalse(ok_fail)
            self.assertTrue(errs)

            ok_pass, errs2 = verify_critical_paths_receipt(
                td,
                ["src/main/java/schedule/CallScheduler.java"],
                {"mode": "changed-tests", "ran_tests": True, "executed_test_files": ["src/test/java/schedule/CallSchedulerTest.java"]},
            )
            self.assertTrue(ok_pass)
            self.assertEqual(errs2, [])


class TestHygieneAndReviewUpgrades(unittest.TestCase):
    def test_d1_content_dedup_catches_renamed_python_helpers(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            body_a = (
                "import subprocess\n"
                "def _is_git_repo(repo_path):\n"
                "    r = subprocess.run(['git', '-C', repo_path, 'rev-parse', '--is-inside-work-tree'], capture_output=True, text=True)\n"
                "    if r.returncode != 0:\n"
                "        return False\n"
                "    return r.stdout.strip() == 'true'\n"
            )
            body_b = (
                "import subprocess\n"
                "def check_repo(target_dir):\n"
                "    res = subprocess.run(['git', '-C', target_dir, 'rev-parse', '--is-inside-work-tree'], capture_output=True, text=True)\n"
                "    if res.returncode != 0:\n"
                "        return False\n"
                "    return res.stdout.strip() == 'true'\n"
            )
            with open(os.path.join(td, "a.py"), "w", encoding="utf-8") as fp:
                fp.write(body_a)
            with open(os.path.join(td, "b.py"), "w", encoding="utf-8") as fp:
                fp.write(body_b)

            res = scan_content_duplicates(td)
            self.assertEqual(len(res["duplicate_bodies"]), 1)
            self.assertEqual(sorted(res["duplicate_bodies"][0]["names"]), ["_is_git_repo", "check_repo"])

    def test_d5_unused_private_method_signal(self) -> None:
        java_src = (
            "public class OrderService {\n"
            "    public void run() {\n"
            "        usedHelper();\n"
            "    }\n"
            "    private void usedHelper() {}\n"
            "    private void orphanHelper() {\n"
            "        int x = 1;\n"
            "    }\n"
            "}\n"
        )
        diff = "@@ -5,0 +6,3 @@\n+    private void orphanHelper() {\n+        int x = 1;\n+    }\n"
        sigs = analyze_file_diff_design_signals("OrderService.java", diff, java_src)
        sids = [s["signal_id"] for s in sigs]
        self.assertIn("DESIGN-005-UNUSED-PRIVATE", sids)

    def test_d4_churn_hotspots_and_a4_doc_impact_and_b4_b5(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _init_git_repo(td)
            os.makedirs(os.path.join(td, "src"), exist_ok=True)
            os.makedirs(os.path.join(td, "docs"), exist_ok=True)

            doc_p = os.path.join(td, "docs", "billing.md")
            with open(doc_p, "w", encoding="utf-8") as fp:
                fp.write("---\napplies_to: [src/Billing*.java]\nowner: joshchen\n---\n# Billing Doc\n")

            caller_p = os.path.join(td, "src", "Controller.java")
            with open(caller_p, "w", encoding="utf-8") as fp:
                fp.write("public class Controller { void go(BillingService s) { s.calculateFee(); } }\n")

            svc_p = os.path.join(td, "src", "BillingService.java")
            for idx in range(1, 5):
                with open(svc_p, "w", encoding="utf-8") as fp:
                    fp.write(
                        f"public class BillingService {{\n"
                        f"    public int calculateFee() {{ return {idx}; }}\n"
                        f"}}\n"
                    )
                subprocess.run(["git", "add", "."], cwd=td, check=True)
                subprocess.run(["git", "commit", "--no-verify", "-q", "-m", f"iter {idx}"], cwd=td, check=True)

            # A4 front matter parsing + doc impact
            with open(doc_p, "r", encoding="utf-8") as fp:
                fm = parse_doc_front_matter(fp.read())
            self.assertEqual(fm["owner"], "joshchen")
            impacts = find_doc_impacts_for_files(td, ["src/BillingService.java"])
            self.assertEqual(len(impacts), 1)
            self.assertEqual(impacts[0]["doc"], "docs/billing.md")

            # D4 churn hotspot
            churn = analyze_churn(td, days=30, min_commits=3)
            self.assertTrue(churn["is_git_repo"])
            self.assertTrue(any(h["file"] == "src/BillingService.java" for h in churn["hotspots"]))

            # B4 impact callers on last commit diff
            da = analyze_diff(td, commit_ref="HEAD")
            self.assertTrue(any(c["symbol"] == "calculateFee" and "src/Controller.java" in c["callers"] for c in da["impact_callers"]))

            # B5 characterize packet
            pkt = render_review_packet("characterize", td, issue="BillingService.calculateFee")
            self.assertIn("Characterization", pkt)
            self.assertIn("ApprovalTests", pkt)

    def test_lesson012_raw_apollo_config_service_reuse(self) -> None:
        from guard_lib.packs.team.indata_lessons import check_duplicate_env_profile

        bad_src = (
            "public class CachePenetrationProtector {\n"
            "    private boolean enabled() {\n"
            '        return ConfigService.getAppConfig().getBooleanProperty("sig.cache.enabled", false);\n'
            "    }\n"
            "}\n"
        )
        hits = check_duplicate_env_profile("CachePenetrationProtector.java", bad_src)
        self.assertEqual(len(hits), 1)
        self.assertIn("ConfigService", hits[0][2])

        # Public *Util helper is allowed to wrap ConfigService
        ok_hits = check_duplicate_env_profile("ApolloConfigUtil.java", bad_src)
        self.assertEqual(ok_hits, [])

    def test_design003_short_circuit_order(self) -> None:
        bad_src = (
            "public class CachePenetrationProtector {\n"
            "    public Object load(String cacheKey) {\n"
            "        if (IntentionCacheKeys.isIntentionContentResultsKey(cacheKey) && isSigLocalCacheEnabled()) {\n"
            "            return null;\n"
            "        }\n"
            "        return cacheKey;\n"
            "    }\n"
            "}\n"
        )
        bad_diff = (
            "@@ -2,0 +3,3 @@\n"
            "+        if (IntentionCacheKeys.isIntentionContentResultsKey(cacheKey) && isSigLocalCacheEnabled()) {\n"
            "+            return null;\n"
            "+        }\n"
        )
        sigs = analyze_file_diff_design_signals("CachePenetrationProtector.java", bad_diff, bad_src)
        self.assertIn("DESIGN-003-HOTPATH-COST", [s["signal_id"] for s in sigs])

        good_src = bad_src.replace(
            "IntentionCacheKeys.isIntentionContentResultsKey(cacheKey) && isSigLocalCacheEnabled()",
            "isSigLocalCacheEnabled() && IntentionCacheKeys.isIntentionContentResultsKey(cacheKey)",
        )
        good_diff = bad_diff.replace(
            "IntentionCacheKeys.isIntentionContentResultsKey(cacheKey) && isSigLocalCacheEnabled()",
            "isSigLocalCacheEnabled() && IntentionCacheKeys.isIntentionContentResultsKey(cacheKey)",
        )
        good_sigs = analyze_file_diff_design_signals("CachePenetrationProtector.java", good_diff, good_src)
        self.assertNotIn("DESIGN-003-HOTPATH-COST", [s["signal_id"] for s in good_sigs])

    def test_design006_indent_noise_signal(self) -> None:
        src = (
            "public class DemoService {\n"
            "    public int run(int x) {\n"
            "      int a = x + 1;\n"
            "      int b = a + 2;\n"
            "      int c = b + 3;\n"
            "      return c;\n"
            "    }\n"
            "}\n"
        )
        noisy_diff = (
            "@@ -3,4 +3,4 @@\n"
            "-        int a = x + 1;\n"
            "-        int b = a + 2;\n"
            "-        int c = b + 3;\n"
            "-        return c;\n"
            "+      int a = x + 1;\n"
            "+      int b = a + 2;\n"
            "+      int c = b + 3;\n"
            "+      return c;\n"
        )
        sigs = analyze_file_diff_design_signals("DemoService.java", noisy_diff, src)
        self.assertIn("DESIGN-006-INDENT-NOISE", [s["signal_id"] for s in sigs])

        # Wrapping lines in a new `if` block changes nesting braces -> must NOT fire DESIGN-006
        wrap_src = (
            "public class DemoService {\n"
            "    public int run(int x) {\n"
            "        if (x > 0) {\n"
            "            int a = x + 1;\n"
            "            int b = a + 2;\n"
            "            int c = b + 3;\n"
            "        }\n"
            "        return x;\n"
            "    }\n"
            "}\n"
        )
        wrap_diff = (
            "@@ -3,3 +3,5 @@\n"
            "+        if (x > 0) {\n"
            "-        int a = x + 1;\n"
            "-        int b = a + 2;\n"
            "-        int c = b + 3;\n"
            "+            int a = x + 1;\n"
            "+            int b = a + 2;\n"
            "+            int c = b + 3;\n"
            "+        }\n"
        )
        wrap_sigs = analyze_file_diff_design_signals("DemoService.java", wrap_diff, wrap_src)
        self.assertNotIn("DESIGN-006-INDENT-NOISE", [s["signal_id"] for s in wrap_sigs])

    def test_prompts_repo_cache_isolation_and_cn_signals(self) -> None:
        from unittest import mock

        from guard_lib.prompts.analyzer import classify_prompt_signals
        from guard_lib.prompts.ingestors import _infer_repo_candidate, _is_ignored_workspace_path

        # 1. Ancestor cache must not be polluted by a sibling non-git fallback directory
        with tempfile.TemporaryDirectory() as td:
            dir_a = os.path.join(td, "skills", "ub-mode")
            dir_b = os.path.join(td, "project", "indata")
            os.makedirs(dir_a, exist_ok=True)
            os.makedirs(dir_b, exist_ok=True)
            cache = {}
            with mock.patch("guard_lib.prompts.ingestors._is_non_repo_fallback_dir", return_value=False):
                res_a = _infer_repo_candidate(dir_a, cache)
                res_b = _infer_repo_candidate(dir_b, cache)
            self.assertEqual(res_a, (os.path.abspath(dir_a), False))
            self.assertEqual(res_b, (os.path.abspath(dir_b), False))

        self.assertTrue(_is_ignored_workspace_path(os.path.expanduser("~/.agents/skills/ub-mode")))
        self.assertTrue(_is_ignored_workspace_path(os.path.expanduser("~/.codex/sessions")))

        # 2. Report request mentioning "翻译" column is not misclassified as pure translation
        s_report = classify_prompt_signals(
            "把相同通话和通话链接汇总，然后内部分栏 列出对应时间线、进度、翻译和判断等内容",
            turn_index=2,
        )
        self.assertFalse(s_report["is_translation"])

        s_trans = classify_prompt_signals("把下面内容翻译成英文\nhello", turn_index=1)
        self.assertTrue(s_trans["is_translation"])

        # 3. High-signal Chinese correction phrases are captured
        s_corr = classify_prompt_signals("改动太大看不懂，归一化逻辑都不要改", turn_index=3, prev_tools=["edit_file"])
        self.assertTrue(s_corr["is_correction"])


if __name__ == "__main__":
    unittest.main()

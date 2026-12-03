# -*- coding: utf-8 -*-
"""
Unit & Integration Tests for Anti-Slop Rules, Frozen Paths, Circuit Breaker,
Branch/Process Ledgers, Workspace Hygiene, Review Profiles, and Lesson Lifecycle.
"""

import io
import json
import os
import subprocess
import tempfile
import time
import unittest
from contextlib import redirect_stdout

from guard_lib.agent_hook.handler import (
    _consume_pending_alert,
    _handle_post_tool_use,
    _handle_pre_tool_use,
)
from guard_lib.core.audit import record_manual_lesson
from guard_lib.core.audit_analytics import (
    compute_repeated_clusters,
    evaluate_lesson_staleness,
    load_jsonl,
    search_lessons,
)
from guard_lib.core.scanner import scan_text
from guard_lib.hygiene.branch_ledger import (
    check_branch_baseline,
    close_merged_branches,
    handle_post_checkout_hook,
    list_branches,
    register_branch,
)
from guard_lib.hygiene.frozen_paths import add_frozen, thaw_frozen
from guard_lib.hygiene.process_ledger import (
    check_processes,
    clean_processes,
    register_process,
)
from guard_lib.hygiene.release_gate import run_release_checks
from guard_lib.hygiene.review_helper import analyze_diff
from guard_lib.hygiene.test_regression import compare_test_sources, detect_test_regressions
from guard_lib.hygiene.verify_breaker import (
    get_breaker_status,
    record_verify_result,
    reset_breaker,
)
from guard_lib.hygiene.workspace_hygiene import scan_workspace


def _init_repo(repo_dir: str, branch: str = "main") -> None:
    subprocess.run(["git", "init", "-q", "-b", branch], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.email", "tester@example.com"], cwd=repo_dir, check=True)
    empty_hooks = os.path.join(repo_dir, ".git", "hooks")
    os.makedirs(empty_hooks, exist_ok=True)
    subprocess.run(["git", "config", "core.hooksPath", empty_hooks], cwd=repo_dir, check=True)


def _git(repo_dir: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo_dir, capture_output=True, text=True, check=True)


class TestStubAndTestRegression(unittest.TestCase):
    def test_stub_placeholder_rule(self) -> None:
        bad_src = (
            "public class Svc {\n"
            "  public void a() { throw new UnsupportedOperationException(\"not implemented\"); }\n"
            "  public String b() {\n"
            "    // TODO implement actual fetch\n"
            "    return null;\n"
            "  }\n"
            "}\n"
        )
        hits = [v for v in scan_text("src/main/java/Svc.java", bad_src, is_commit_mode=True)
                if v.rule_id == "AI-HYGIENE-008-STUB-PLACEHOLDER"]
        self.assertEqual(len(hits), 2)

        good_src = (
            "public class Svc {\n"
            "  public void ro() { throw new UnsupportedOperationException(\"immutable collection\"); }\n"
            "  public int ok(int x) {\n"
            "    // TODO(JIRA-42) revisit timeout threshold\n"
            "    return x + 1;\n"
            "  }\n"
            "}\n"
        )
        good_hits = [v for v in scan_text("src/main/java/Svc.java", good_src, is_commit_mode=True)
                     if v.rule_id == "AI-HYGIENE-008-STUB-PLACEHOLDER"]
        self.assertEqual(good_hits, [])

        # Test files should not trigger AI-HYGIENE-008
        test_hits = [v for v in scan_text("src/test/java/SvcTest.java", bad_src, is_commit_mode=True)
                     if v.rule_id == "AI-HYGIENE-008-STUB-PLACEHOLDER"]
        self.assertEqual(test_hits, [])

    def test_compare_and_detect_test_regressions(self) -> None:
        old_src = (
            "public class OrderTest {\n"
            "  @Test public void t1() { assertEquals(1, svc.a()); assertTrue(svc.b()); }\n"
            "  @Test public void t2() { assertEquals(2, svc.c()); }\n"
            "}\n"
        )
        new_src = (
            "public class OrderTest {\n"
            "  @Test public void t1() { assertEquals(1, svc.a()); }\n"
            "}\n"
        )
        findings = compare_test_sources("src/test/java/OrderTest.java", old_src, new_src)
        kinds = {f["kind"] for f in findings}
        self.assertEqual(kinds, {"removed_test", "weakened_assertions"})

        # Deleting a test along with its tested class is NOT flagged
        with tempfile.TemporaryDirectory() as td:
            _init_repo(td)
            os.makedirs(os.path.join(td, "src/main/java"), exist_ok=True)
            os.makedirs(os.path.join(td, "src/test/java"), exist_ok=True)
            with open(os.path.join(td, "src/main/java/Gone.java"), "w", encoding="utf-8") as fp:
                fp.write("public class Gone {}\n")
            with open(os.path.join(td, "src/test/java/GoneTest.java"), "w", encoding="utf-8") as fp:
                fp.write("public class GoneTest { @Test public void x() { assertTrue(true); } }\n")
            _git(td, "add", "-A")
            _git(td, "commit", "-qm", "init")

            os.remove(os.path.join(td, "src/main/java/Gone.java"))
            os.remove(os.path.join(td, "src/test/java/GoneTest.java"))
            self.assertEqual(detect_test_regressions(td, "HEAD", None), [])

    def test_review_profile_auto_light_and_critical_override(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _init_repo(td)
            os.makedirs(os.path.join(td, "src/main/java"), exist_ok=True)
            target = os.path.join(td, "src/main/java/Small.java")
            with open(target, "w", encoding="utf-8") as fp:
                fp.write("public class Small { int x = 1; }\n")
            _git(td, "add", "-A")
            _git(td, "commit", "-qm", "init")

            with open(target, "w", encoding="utf-8") as fp:
                fp.write("public class Small { int x = 2; }\n")
            light = analyze_diff(td, profile="auto")
            self.assertEqual(light["profile"], "light")

            # Adding a matching critical path forces auto -> full
            os.makedirs(os.path.join(td, ".ai-guard"), exist_ok=True)
            with open(os.path.join(td, ".ai-guard/critical-paths.json"), "w", encoding="utf-8") as fp:
                json.dump([{"id": "core", "paths": ["src/main/java/Small.java"], "invariants": ["keep x"]}], fp)
            forced_full = analyze_diff(td, profile="auto")
            self.assertEqual(forced_full["profile"], "full")


class TestFrozenPathsAndBreaker(unittest.TestCase):
    def _run_pre_hook(self, payload: dict) -> dict:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = _handle_pre_tool_use("antigravity", payload, None, None, no_audit=True)
        self.assertEqual(rc, 0)
        return json.loads(buf.getvalue().strip())

    def test_frozen_tests_and_builtin_migrations(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _init_repo(td)
            os.makedirs(os.path.join(td, "src/test/java"), exist_ok=True)
            os.makedirs(os.path.join(td, "src/main/resources/db/migration"), exist_ok=True)
            acc_test = os.path.join(td, "src/test/java/OrderAcceptanceTest.java")
            v1_sql = os.path.join(td, "src/main/resources/db/migration/V1__init.sql")
            with open(acc_test, "w", encoding="utf-8") as fp:
                fp.write("public class OrderAcceptanceTest {}\n")
            with open(v1_sql, "w", encoding="utf-8") as fp:
                fp.write("CREATE TABLE t(id INT);\n")
            _git(td, "add", "-A")
            _git(td, "commit", "-qm", "init")

            add_frozen(td, "acceptance", ["src/test/java/*AcceptanceTest.java"], "冻结验收用例")

            # Editing frozen test is denied
            res1 = self._run_pre_hook({"cwd": td, "toolCall": {"name": "edit_file", "args": {"Path": acc_test}}})
            self.assertEqual(res1["decision"], "deny")
            self.assertIn("冻结路径拦截", res1["reason"])

            # Shell redirect targeting frozen test is denied
            res2 = self._run_pre_hook({
                "cwd": td,
                "toolCall": {"name": "run_command", "args": {"CommandLine": "echo x > src/test/java/OrderAcceptanceTest.java"}},
            })
            self.assertEqual(res2["decision"], "deny")

            # Editing tracked Flyway V1__init.sql is denied by builtin frozen rule
            res3 = self._run_pre_hook({"cwd": td, "toolCall": {"name": "edit_file", "args": {"Path": v1_sql}}})
            self.assertEqual(res3["decision"], "deny")

            # Creating a NEW V2__add_col.sql is allowed (include_new=False)
            v2_sql = os.path.join(td, "src/main/resources/db/migration/V2__add_col.sql")
            res4 = self._run_pre_hook({"cwd": td, "toolCall": {"name": "write_file", "args": {"Path": v2_sql}}})
            self.assertEqual(res4["decision"], "allow")

            # AI self-bypass attempts are denied
            res5 = self._run_pre_hook({
                "cwd": td,
                "toolCall": {"name": "run_command", "args": {"CommandLine": "guard-ledger freeze thaw acceptance"}},
            })
            self.assertEqual(res5["decision"], "deny")
            res6 = self._run_pre_hook({
                "cwd": td,
                "toolCall": {"name": "run_command", "args": {"CommandLine": "agent-verify --changed-tests --allow-test-reduction"}},
            })
            self.assertEqual(res6["decision"], "deny")
            res7 = self._run_pre_hook({
                "cwd": td,
                "toolCall": {"name": "edit_file", "args": {"Path": os.path.join(td, ".ai-guard/frozen.json")}},
            })
            self.assertEqual(res7["decision"], "deny")

            # Developer thaw unblocks editing acceptance test
            self.assertTrue(thaw_frozen(td, "acceptance"))
            res8 = self._run_pre_hook({"cwd": td, "toolCall": {"name": "edit_file", "args": {"Path": acc_test}}})
            self.assertEqual(res8["decision"], "allow")

    def test_verify_circuit_breaker_and_post_hook_injection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _init_repo(td)
            with open(os.path.join(td, "a.txt"), "w", encoding="utf-8") as fp:
                fp.write("1\n")
            _git(td, "add", "-A")
            _git(td, "commit", "-qm", "init")

            s1 = record_verify_result(td, passed=False, mode="changed-tests", files=["Foo.java"])
            self.assertEqual(s1["consecutive_fails"], 1)
            self.assertFalse(s1["tripped"])

            s2 = record_verify_result(td, passed=False, mode="changed-tests", files=["Foo.java"])
            self.assertEqual(s2["consecutive_fails"], 2)
            self.assertTrue(s2["tripped"])

            # PostToolUse for antigravity queues a pending stop-loss alert even when payload.error is set
            conv_id = f"test-breaker-{os.getpid()}"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = _handle_post_tool_use(
                    "antigravity",
                    {
                        "cwd": td,
                        "conversationId": conv_id,
                        "error": "exit status 1",
                        "toolCall": {"name": "run_command", "args": {"CommandLine": "agent-verify --changed-tests"}},
                    },
                    None,
                    {"common"},
                    no_audit=True,
                )
            self.assertEqual(rc, 0)
            alert = _consume_pending_alert(conv_id)
            self.assertIsNotNone(alert)
            self.assertIn("bug-triage", alert[0])

            # Reset clears tripped state
            reset_breaker(td)
            self.assertFalse(get_breaker_status(td)["tripped"])


class TestBranchProcessWorkspaceAndLessons(unittest.TestCase):
    def test_branch_ledger_lifecycle_and_release_baseline_check(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _init_repo(td, branch="main")
            with open(os.path.join(td, "README.md"), "w", encoding="utf-8") as fp:
                fp.write("# demo\n")
            _git(td, "add", "-A")
            _git(td, "commit", "-qm", "init")
            base_sha = _git(td, "rev-parse", "HEAD").stdout.strip()

            # Switch to feature branch and invoke hook handler
            _git(td, "checkout", "-qb", "feature/order-timeout")
            rec = handle_post_checkout_hook(td, base_sha, base_sha, "1")
            self.assertIsNotNone(rec)
            self.assertEqual(rec["branch"], "feature/order-timeout")
            self.assertEqual(rec["parent"], "main")

            # Add intent and verify baseline check passes
            register_branch(td, intent="TAPD-1001 fix timeout")
            chk_ok = check_branch_baseline(td)
            self.assertTrue(chk_ok["ok"])
            self.assertEqual(chk_ok["status"], "PASS")

            # Commit & merge back into main -> close_merged_branches closes ledger entry
            with open(os.path.join(td, "README.md"), "a", encoding="utf-8") as fp:
                fp.write("fix\n")
            _git(td, "add", "-A")
            _git(td, "commit", "-qm", "fix")
            _git(td, "checkout", "-q", "main")
            _git(td, "merge", "-q", "--no-ff", "feature/order-timeout", "-m", "merge feat")
            closed = close_merged_branches(td)
            self.assertIn("feature/order-timeout", closed)
            self.assertEqual(list_branches(td, include_closed=False)["entries"], [])

            # Branch off release/* triggers LSN-008 FAIL in both branch check and guard-release check
            _git(td, "checkout", "-qb", "release/20261201")
            _git(td, "checkout", "-qb", "fix/bad-base")
            register_branch(td, branch="fix/bad-base", parent="release/20261201", intent="bad")
            chk_bad = check_branch_baseline(td)
            self.assertFalse(chk_bad["ok"])
            self.assertTrue(chk_bad.get("disallowed_parent"))
            rel = run_release_checks(td)
            bl_checks = [c for c in rel["checks"] if c["name"] == "branch_baseline"]
            self.assertEqual(len(bl_checks), 1)
            self.assertFalse(bl_checks[0]["passed"])

    def test_process_ledger_and_workspace_hygiene(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _init_repo(td, branch="main")
            app_f = os.path.join(td, "App.java")
            with open(app_f, "w", encoding="utf-8") as fp:
                fp.write("public class App {}\n")
            _git(td, "add", "-A")
            _git(td, "commit", "-qm", "init")

            # Register current alive PID and a dead PID
            register_process(td, "live-svc", pid=os.getpid(), port=0, command="java -jar app.jar")
            register_process(td, "dead-svc", pid=999999, port=0, command="old")
            rep1 = check_processes(td)
            self.assertEqual(rep1["alive_count"], 1)
            self.assertEqual(rep1["dead_count"], 1)
            self.assertEqual(rep1["stale_count"], 0)

            # Mutate file with future mtime -> live-svc flagged stale
            with open(app_f, "w", encoding="utf-8") as fp:
                fp.write("public class App { int v = 2; }\n")
            future = time.time() + 5
            os.utime(app_f, (future, future))
            rep2 = check_processes(td)
            self.assertEqual(rep2["stale_count"], 1)

            # Clean dead entries
            cleaned = clean_processes(td, kill_stale=False)
            self.assertEqual(cleaned["removed_dead"], ["dead-svc"])

            # Workspace hygiene detects stray .orig, unignored target/, and merged linked worktree
            with open(os.path.join(td, "App.java.orig"), "w", encoding="utf-8") as fp:
                fp.write("backup\n")
            os.makedirs(os.path.join(td, "target"), exist_ok=True)
            with open(os.path.join(td, "target/out.txt"), "w", encoding="utf-8") as fp:
                fp.write("compiled\n")

            wt_dir = tempfile.mkdtemp(prefix="guard-wt-")
            try:
                _git(td, "worktree", "add", "-q", "-b", "wt-merged", wt_dir)
                ws = scan_workspace(td)
                self.assertTrue(any(f["path"] == "App.java.orig" for f in ws["stray_files"]))
                self.assertIn("target", ws["stray_dirs"])
                self.assertIn("target/", ws["gitignore_gaps"])
                self.assertEqual(len(ws["cleanup_worktrees"]), 1)
                self.assertTrue(ws["cleanup_worktrees"][0]["merged"])
            finally:
                subprocess.run(["git", "worktree", "remove", "--force", wt_dir], cwd=td, capture_output=True)

    def test_lesson_lifecycle_supersede_staleness_and_search(self) -> None:
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as audit_dir:
            _init_repo(td, branch="main")
            os.makedirs(os.path.join(td, "src/main/java"), exist_ok=True)
            svc = os.path.join(td, "src/main/java/CallService.java")
            with open(svc, "w", encoding="utf-8") as fp:
                fp.write("public class CallService { int v = 1; }\n")
            _git(td, "add", "-A")
            _git(td, "commit", "-qm", "v1")

            prev_audit = os.environ.get("AI_GUARD_AUDIT_DIR")
            os.environ["AI_GUARD_AUDIT_DIR"] = audit_dir
            try:
                old_rec = record_manual_lesson(
                    "OLD-CACHE",
                    "旧缓存策略建议 60s TTL",
                    scope="team",
                    repo_path=td,
                    applies_to=["src/main/java/CallService.java"],
                )
                self.assertEqual(old_rec["status"], "active")
                self.assertTrue(old_rec["commit"])

                new_rec = record_manual_lesson(
                    "NEW-CACHE",
                    "新缓存策略改为 300s TTL 防止穿透",
                    scope="team",
                    repo_path=td,
                    applies_to=["src/main/java/CallService.java"],
                    supersedes=old_rec["id"],
                )
                self.assertEqual(new_rec["superseded_count"], 1)

                # Default search excludes superseded record
                hits = search_lessons(query="缓存", audit_dir=audit_dir, repo_path=td)
                self.assertEqual([h["tag"] for h in hits], ["NEW-CACHE"])

                # Including superseded ranks active ahead of superseded
                all_hits = search_lessons(query="缓存", include_superseded=True, audit_dir=audit_dir, repo_path=td)
                self.assertEqual([h["tag"] for h in all_hits], ["NEW-CACHE", "OLD-CACHE"])
                self.assertEqual(all_hits[1]["effective_status"], "superseded")

                # Superseded lessons do not trigger repeated_clusters
                all_raw = load_jsonl(os.path.join(audit_dir, "lessons.jsonl"))
                clusters = compute_repeated_clusters([], [], all_raw, {})
                self.assertEqual(clusters["repeated_lessons"], [])

                # Mutating applies_to file in a subsequent commit marks lesson needs_review
                with open(svc, "w", encoding="utf-8") as fp:
                    fp.write("public class CallService { int v = 2; }\n")
                _git(td, "add", "-A")
                _git(td, "commit", "-qm", "v2")

                evald = evaluate_lesson_staleness(all_raw, repo_path=td)
                active_new = [x for x in evald if x["tag"] == "NEW-CACHE"][0]
                self.assertEqual(active_new["effective_status"], "needs_review")
                self.assertIn("src/main/java/CallService.java", active_new["stale_changed_files"])

                file_hits = search_lessons(file_path="src/main/java/CallService.java", audit_dir=audit_dir, repo_path=td)
                self.assertEqual(len(file_hits), 1)
                self.assertEqual(file_hits[0]["effective_status"], "needs_review")
            finally:
                if prev_audit is None:
                    os.environ.pop("AI_GUARD_AUDIT_DIR", None)
                else:
                    os.environ["AI_GUARD_AUDIT_DIR"] = prev_audit


if __name__ == "__main__":
    unittest.main()

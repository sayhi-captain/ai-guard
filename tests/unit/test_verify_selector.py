# -*- coding: utf-8 -*-
"""Behavior tests for precise Java test selection, `--tests`, and TestNG/JUnit batch splitting."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from guard_lib.core.verify_selector import (  # noqa: E402
    matches_java_test_class,
    resolve_explicit_java_tests,
    select_java_tests,
)
from guard_lib.hygiene.critical_paths import verify_critical_paths_receipt  # noqa: E402


def _git(cwd, *args):
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )


def _write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(content)


def _init_git_repo(repo):
    _git(repo, "init", "-q")
    _git(repo, "config", "user.name", "Tester")
    _git(repo, "config", "user.email", "tester@example.com")


class VerifySelectorTests(unittest.TestCase):
    def test_prefix_word_boundary_and_package_preference(self):
        self.assertTrue(matches_java_test_class("Order", "OrderTest"))
        self.assertTrue(matches_java_test_class("Order", "OrderIT"))
        self.assertTrue(matches_java_test_class("Order", "OrderRefundTest"))
        self.assertFalse(matches_java_test_class("Order", "OrderedTest"))
        self.assertFalse(matches_java_test_class("Order", "PreOrderTest"))

        with tempfile.TemporaryDirectory() as td:
            _init_git_repo(td)
            _write(os.path.join(td, "src/main/java/com/a/Order.java"), "package com.a; class Order {}\n")
            _write(os.path.join(td, "src/test/java/com/a/OrderTest.java"), "package com.a; class OrderTest {}\n")
            _write(os.path.join(td, "src/test/java/com/b/OrderTest.java"), "package com.b; class OrderTest {}\n")
            _write(os.path.join(td, "src/test/java/com/a/OrderedTest.java"), "package com.a; class OrderedTest {}\n")
            _write(os.path.join(td, "src/test/java/com/a/PreOrderTest.java"), "package com.a; class PreOrderTest {}\n")

            res = select_java_tests(td, ["src/main/java/com/a/Order.java"], modules=[])
            self.assertEqual(res["test_classes"], ["OrderTest"])
            self.assertEqual(res["test_files"], ["src/test/java/com/a/OrderTest.java"])

    def test_god_class_fanout_filters_by_diff_symbols_with_private_caller_expansion(self):
        with tempfile.TemporaryDirectory() as td:
            _init_git_repo(td)
            src = os.path.join(td, "core/src/main/java/com/demo/SoundManager.java")
            _write(
                src,
                "package com.demo;\n"
                "public class SoundManager {\n"
                "    private static final String TAG = \"v1\";\n"
                "    protected boolean handleNoiseFilter(String text) {\n"
                "        return isWhitelisted(text);\n"
                "    }\n"
                "    private boolean isWhitelisted(String text) {\n"
                "        return \"ok\".equals(text);\n"
                "    }\n"
                "    protected void syncLlmLog() {}\n"
                "    protected String buildWarmupKey() { return \"k\"; }\n"
                "}\n",
            )
            _write(
                os.path.join(td, "core/src/test/java/com/demo/SoundManagerWhitelistTest.java"),
                "package com.demo;\nimport org.testng.annotations.Test;\n"
                "public class SoundManagerWhitelistTest { @Test void t() { new SoundManager().handleNoiseFilter(\"a\"); } }\n",
            )
            _write(
                os.path.join(td, "core/src/test/java/com/demo/SoundManagerLanguageWhitelistTest.java"),
                "package com.demo;\nimport org.junit.Test;\n"
                "public class SoundManagerLanguageWhitelistTest { @Test public void t() { new SoundManager().handleNoiseFilter(\"b\"); } }\n",
            )
            _write(
                os.path.join(td, "core/src/test/java/com/demo/SoundManagerLlmLogTest.java"),
                "package com.demo;\nimport org.testng.annotations.Test;\n"
                "public class SoundManagerLlmLogTest { @Test void t() { new SoundManager().syncLlmLog(); } }\n",
            )
            _write(
                os.path.join(td, "core/src/test/java/com/demo/SoundManagerWarmupKeyTest.java"),
                "package com.demo;\nimport org.testng.annotations.Test;\n"
                "public class SoundManagerWarmupKeyTest { @Test void t() { new SoundManager().buildWarmupKey(); } }\n",
            )
            _git(td, "add", ".")
            _git(td, "commit", "-q", "--no-verify", "-m", "init")

            # 1. Edit ONLY private helper `isWhitelisted`: 1-hop caller expansion finds `handleNoiseFilter`
            _write(
                src,
                "package com.demo;\n"
                "public class SoundManager {\n"
                "    private static final String TAG = \"v1\";\n"
                "    protected boolean handleNoiseFilter(String text) {\n"
                "        return isWhitelisted(text);\n"
                "    }\n"
                "    private boolean isWhitelisted(String text) {\n"
                "        return \"ok\".equals(text) || \"yes\".equals(text);\n"
                "    }\n"
                "    protected void syncLlmLog() {}\n"
                "    protected String buildWarmupKey() { return \"k\"; }\n"
                "}\n",
            )
            res = select_java_tests(td, ["core/src/main/java/com/demo/SoundManager.java"], modules=["core"])
            self.assertEqual(
                res["test_classes"],
                ["SoundManagerLanguageWhitelistTest", "SoundManagerWhitelistTest"],
            )
            self.assertTrue(res["mixed_frameworks"])
            self.assertEqual(len(res["batches"]), 2)
            self.assertTrue(any("跳过无关候选" in n for n in res["notes"]))

            # 2. Edit ONLY an unreferenced constant: fail-safe fallback keeps all 4 candidates
            _git(td, "checkout", "--", "core/src/main/java/com/demo/SoundManager.java")
            with open(src, "r", encoding="utf-8") as fp:
                content = fp.read().replace('TAG = "v1"', 'TAG = "v2"')
            _write(src, content)
            res_fallback = select_java_tests(td, ["core/src/main/java/com/demo/SoundManager.java"], modules=["core"])
            self.assertEqual(len(res_fallback["test_classes"]), 4)

    def test_agent_verify_changed_tests_narrows_god_class_and_splits_mixed_frameworks(self):
        verify_bin = os.path.join(ROOT, "bin", "agent-verify")
        with tempfile.TemporaryDirectory() as td:
            fake_bin = os.path.join(td, "fakebin")
            repo = os.path.join(td, "repo")
            mvn_log = os.path.join(td, "mvn.log")
            os.makedirs(fake_bin)
            os.makedirs(repo)

            _write(
                os.path.join(fake_bin, "mvn"),
                f'#!/usr/bin/env bash\necho "$@" >> "{mvn_log}"\nexit 0\n',
            )
            os.chmod(os.path.join(fake_bin, "mvn"), 0o755)
            _write(
                os.path.join(fake_bin, "java"),
                '#!/usr/bin/env bash\necho \'openjdk version "1.8.0_462"\' >&2\nexit 0\n',
            )
            os.chmod(os.path.join(fake_bin, "java"), 0o755)

            _init_git_repo(repo)
            _write(os.path.join(repo, "pom.xml"), "<project><properties><java.version>1.8</java.version></properties></project>\n")
            _write(os.path.join(repo, "core/pom.xml"), "<project/>\n")
            src = os.path.join(repo, "core/src/main/java/com/demo/SoundManager.java")
            _write(
                src,
                "package com.demo;\n"
                "public class SoundManager {\n"
                "    protected boolean handleNoiseFilter(String s) { return false; }\n"
                "    protected void syncLlmLog() {}\n"
                "    protected void warmup() {}\n"
                "}\n",
            )
            _write(
                os.path.join(repo, "core/src/test/java/com/demo/SoundManagerWhitelistTest.java"),
                "package com.demo;\nimport org.testng.annotations.Test;\n"
                "public class SoundManagerWhitelistTest { @Test void a() { new SoundManager().handleNoiseFilter(\"x\"); } }\n",
            )
            _write(
                os.path.join(repo, "core/src/test/java/com/demo/SoundManagerLlmLogTest.java"),
                "package com.demo;\nimport org.testng.annotations.Test;\n"
                "public class SoundManagerLlmLogTest { @Test void a() { new SoundManager().syncLlmLog(); } }\n",
            )
            _write(
                os.path.join(repo, "core/src/test/java/com/demo/SoundManagerWarmupTest.java"),
                "package com.demo;\nimport org.testng.annotations.Test;\n"
                "public class SoundManagerWarmupTest { @Test void a() { new SoundManager().warmup(); } }\n",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-q", "--no-verify", "-m", "init")

            # Modify handleNoiseFilter and add a JUnit 4 test
            _write(
                src,
                "package com.demo;\n"
                "public class SoundManager {\n"
                "    protected boolean handleNoiseFilter(String s) { return s != null; }\n"
                "    protected void syncLlmLog() {}\n"
                "    protected void warmup() {}\n"
                "}\n",
            )
            _write(
                os.path.join(repo, "core/src/test/java/com/demo/SoundManagerLanguageWhitelistTest.java"),
                "package com.demo;\nimport org.junit.Test;\n"
                "public class SoundManagerLanguageWhitelistTest { @Test public void b() { new SoundManager().handleNoiseFilter(\"y\"); } }\n",
            )

            env = dict(os.environ)
            env["PATH"] = fake_bin + ":" + env["PATH"]
            env.pop("JAVA_HOME", None)

            res = subprocess.run(
                [verify_bin, "--allow-jdk-mismatch", "--changed-tests"],
                cwd=repo,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=res.stdout + "\n" + res.stderr)
            self.assertIn("TestNG 与 JUnit", res.stdout)
            with open(mvn_log, "r", encoding="utf-8") as fp:
                mvn_calls = [ln.strip() for ln in fp.read().splitlines() if ln.strip()]
            self.assertEqual(len(mvn_calls), 2)
            self.assertIn("-Dtest=SoundManagerWhitelistTest", mvn_calls[0])
            self.assertIn("-Dtest=SoundManagerLanguageWhitelistTest", mvn_calls[1])
            self.assertNotIn("SoundManagerLlmLogTest", "\n".join(mvn_calls))
            self.assertNotIn("SoundManagerWarmupTest", "\n".join(mvn_calls))

            with open(os.path.join(repo, ".git", ".ai_guard_verified"), "r", encoding="utf-8") as fp:
                receipt = json.load(fp)
            self.assertTrue(receipt["ran_tests"])
            self.assertFalse(receipt["explicit_tests"])
            self.assertEqual(
                sorted(receipt["test_classes"]),
                ["SoundManagerLanguageWhitelistTest", "SoundManagerWhitelistTest"],
            )

    def test_agent_verify_explicit_tests_flag_issues_valid_receipt_and_resolves_modules(self):
        verify_bin = os.path.join(ROOT, "bin", "agent-verify")
        with tempfile.TemporaryDirectory() as td:
            fake_bin = os.path.join(td, "fakebin")
            repo = os.path.join(td, "repo")
            mvn_log = os.path.join(td, "mvn.log")
            os.makedirs(fake_bin)
            os.makedirs(repo)

            _write(
                os.path.join(fake_bin, "mvn"),
                f'#!/usr/bin/env bash\necho "$@" >> "{mvn_log}"\nexit 0\n',
            )
            os.chmod(os.path.join(fake_bin, "mvn"), 0o755)
            _write(
                os.path.join(fake_bin, "java"),
                '#!/usr/bin/env bash\necho \'openjdk version "1.8.0_462"\' >&2\nexit 0\n',
            )
            os.chmod(os.path.join(fake_bin, "java"), 0o755)

            _init_git_repo(repo)
            _write(os.path.join(repo, "pom.xml"), "<project><properties><java.version>1.8</java.version></properties></project>\n")
            _write(os.path.join(repo, "mod-core/pom.xml"), "<project/>\n")
            _write(
                os.path.join(repo, "mod-core/src/main/java/com/demo/ScheduleService.java"),
                "package com.demo; public class ScheduleService {}\n",
            )
            _write(
                os.path.join(repo, "mod-core/src/test/java/com/demo/ScheduleServiceTest.java"),
                "package com.demo;\nimport org.junit.Test;\npublic class ScheduleServiceTest { @Test public void ok() {} }\n",
            )
            _write(
                os.path.join(repo, ".ai-guard/critical-paths.json"),
                json.dumps(
                    {
                        "paths": [
                            {
                                "id": "schedule",
                                "glob": "**/ScheduleService.java",
                                "tests": ["**/ScheduleServiceTest.java"],
                            }
                        ]
                    }
                ),
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-q", "--no-verify", "-m", "init")

            env = dict(os.environ)
            env["PATH"] = fake_bin + ":" + env["PATH"]
            env.pop("JAVA_HOME", None)

            # Invalid empty --tests should fail fast with exit code 2
            res_bad = subprocess.run([verify_bin, "--tests"], cwd=repo, env=env, capture_output=True, text=True)
            self.assertEqual(res_bad.returncode, 2)

            # Valid --tests resolves module, runs targeted test, and satisfies critical-paths receipt
            res = subprocess.run(
                [verify_bin, "--allow-jdk-mismatch", "--tests", "ScheduleServiceTest#ok"],
                cwd=repo,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=res.stdout + "\n" + res.stderr)
            with open(mvn_log, "r", encoding="utf-8") as fp:
                logged = fp.read().strip()
            self.assertIn("-pl mod-core -am", logged)
            self.assertIn("-Dtest=ScheduleServiceTest#ok", logged)

            with open(os.path.join(repo, ".git", ".ai_guard_verified"), "r", encoding="utf-8") as fp:
                receipt = json.load(fp)
            self.assertEqual(receipt["mode"], "changed-tests")
            self.assertTrue(receipt["ran_tests"])
            self.assertTrue(receipt["explicit_tests"])
            self.assertIn("mod-core/src/test/java/com/demo/ScheduleServiceTest.java", receipt["executed_test_files"])

            ok, failures = verify_critical_paths_receipt(
                repo,
                ["mod-core/src/main/java/com/demo/ScheduleService.java"],
                receipt,
            )
            self.assertTrue(ok, msg=str(failures))

    def test_resolve_explicit_java_tests_accepts_file_path_and_fqn(self):
        with tempfile.TemporaryDirectory() as td:
            _write(os.path.join(td, "svc/pom.xml"), "<project/>\n")
            _write(
                os.path.join(td, "svc/src/test/java/com/x/AlphaTest.java"),
                "package com.x;\nimport org.junit.Test;\npublic class AlphaTest {}\n",
            )
            res = resolve_explicit_java_tests(
                td,
                "svc/src/test/java/com/x/AlphaTest.java, com.x.AlphaTest#case1",
                existing_modules=[],
                build_marker="pom.xml",
            )
            self.assertEqual(res["test_classes"], ["AlphaTest", "com.x.AlphaTest#case1"])
            self.assertEqual(res["test_files"], ["svc/src/test/java/com/x/AlphaTest.java"])
            self.assertEqual(res["modules"], ["svc"])


if __name__ == "__main__":
    unittest.main()

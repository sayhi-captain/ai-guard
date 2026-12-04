# -*- coding: utf-8 -*-
"""Behavior tests for Maven unrelated baseline testCompile fallback in agent-verify."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
UNIT_DIR = os.path.dirname(os.path.abspath(__file__))
for _p in (ROOT, UNIT_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from guard_lib.core.maven_fallback import classify_maven_test_compile_failure  # noqa: E402
from test_verify_selector import _git, _init_git_repo, _write  # noqa: E402


class MavenFallbackClassifierTests(unittest.TestCase):
    def test_eligible_for_unrelated_baseline_broken_tests_en_and_zh(self):
        with tempfile.TemporaryDirectory() as td:
            _init_git_repo(td)
            main_src = os.path.join(td, "svc/src/main/java/com/demo/IntentionCacheManager.java")
            target_test = os.path.join(td, "svc/src/test/java/com/demo/IntentionLanguageScopeBehaviorTest.java")
            broken_a = os.path.join(td, "svc/src/test/java/com/demo/OpenAiCallBackListenerTest.java")
            broken_b = os.path.join(td, "svc/src/test/java/com/demo/ModelFactoryTtsVoiceServiceMyVocalTest.java")

            _write(main_src, "package com.demo; public class IntentionCacheManager { public int load() { return 1; } }\n")
            _write(target_test, "package com.demo; public class IntentionLanguageScopeBehaviorTest {}\n")
            _write(broken_a, "package com.demo; public class OpenAiCallBackListenerTest {}\n")
            _write(broken_b, "package com.demo; public class ModelFactoryTtsVoiceServiceMyVocalTest {}\n")
            _git(td, "add", ".")
            _git(td, "commit", "-q", "--no-verify", "-m", "init")

            # Normal body change (does not remove selectByVoiceCode)
            _write(main_src, "package com.demo; public class IntentionCacheManager { public int load() { return 2; } }\n")

            mvn_out = "\n".join(
                [
                    "[ERROR] COMPILATION ERROR :",
                    f"[ERROR] {broken_a}:[12,17] 已在类 com.demo.OpenAiCallBackListenerTest中定义了方法 dup()",
                    f"[ERROR] {broken_b}:[45,28] cannot find symbol",
                    "[ERROR]   symbol:   method selectByVoiceCode(java.lang.String)",
                    "[ERROR]   location: variable service of type com.demo.ModelFactoryTtsVoiceService",
                    "[ERROR] Failed to execute goal org.apache.maven.plugins:maven-compiler-plugin:3.8.1:testCompile (default-testCompile) on project svc: Compilation failure",
                ]
            )

            res = classify_maven_test_compile_failure(
                repo_root=td,
                mvn_output=mvn_out,
                changed_files=[
                    "svc/src/main/java/com/demo/IntentionCacheManager.java",
                    "svc/src/test/java/com/demo/IntentionLanguageScopeBehaviorTest.java",
                ],
                selected_test_files=["svc/src/test/java/com/demo/IntentionLanguageScopeBehaviorTest.java"],
            )
            self.assertTrue(res["eligible"], msg=str(res))
            self.assertEqual(res["reason"], "unrelated_baseline_test_compile")
            self.assertEqual(
                res["broken_test_files"],
                [
                    "svc/src/test/java/com/demo/ModelFactoryTtsVoiceServiceMyVocalTest.java",
                    "svc/src/test/java/com/demo/OpenAiCallBackListenerTest.java",
                ],
            )

    def test_rejects_main_compile_selected_test_surefire_and_diff_symbol_breakage(self):
        with tempfile.TemporaryDirectory() as td:
            _init_git_repo(td)
            main_src = os.path.join(td, "svc/src/main/java/com/demo/VoiceService.java")
            other_test = os.path.join(td, "svc/src/test/java/com/demo/OtherVoiceTest.java")
            my_test = os.path.join(td, "svc/src/test/java/com/demo/VoiceServiceTest.java")

            _write(
                main_src,
                "package com.demo;\n"
                "public class VoiceService {\n"
                "    public String selectByVoiceCode(String code) { return code; }\n"
                "}\n",
            )
            _write(other_test, "package com.demo; public class OtherVoiceTest {}\n")
            _write(my_test, "package com.demo; public class VoiceServiceTest {}\n")
            _git(td, "add", ".")
            _git(td, "commit", "-q", "--no-verify", "-m", "init")

            # Rename method in main source -> breaks untouched OtherVoiceTest
            _write(
                main_src,
                "package com.demo;\n"
                "public class VoiceService {\n"
                "    public String findByVoiceCode(String code) { return code; }\n"
                "}\n",
            )

            # 1. Diff-induced API breakage in untouched test must NOT be skipped
            api_break_out = "\n".join(
                [
                    "[ERROR] COMPILATION ERROR :",
                    f"[ERROR] {other_test}:[10,20] cannot find symbol",
                    "[ERROR]   symbol:   method selectByVoiceCode(java.lang.String)",
                    "[ERROR] Failed to execute goal org.apache.maven.plugins:maven-compiler-plugin:3.8.1:testCompile (default-testCompile) on project svc: Compilation failure",
                ]
            )
            r_api = classify_maven_test_compile_failure(
                repo_root=td,
                mvn_output=api_break_out,
                changed_files=["svc/src/main/java/com/demo/VoiceService.java"],
                selected_test_files=["svc/src/test/java/com/demo/VoiceServiceTest.java"],
            )
            self.assertFalse(r_api["eligible"])
            self.assertEqual(r_api["reason"], "diff_symbol_breakage")
            self.assertIn("selectByVoiceCode", r_api["implicated_symbols"])

            # 2. Main source compile error must NOT be skipped
            main_err_out = "\n".join(
                [
                    "[ERROR] COMPILATION ERROR :",
                    f"[ERROR] {main_src}:[3,10] ';' expected",
                    "[ERROR] Failed to execute goal org.apache.maven.plugins:maven-compiler-plugin:3.8.1:compile (default-compile) on project svc: Compilation failure",
                ]
            )
            r_main = classify_maven_test_compile_failure(
                repo_root=td,
                mvn_output=main_err_out,
                changed_files=["svc/src/main/java/com/demo/VoiceService.java"],
                selected_test_files=["svc/src/test/java/com/demo/VoiceServiceTest.java"],
            )
            self.assertFalse(r_main["eligible"])
            self.assertEqual(r_main["reason"], "main_compile_failure")

            # 3. Selected test compile error must NOT be skipped
            sel_err_out = "\n".join(
                [
                    "[ERROR] COMPILATION ERROR :",
                    f"[ERROR] {my_test}:[5,12] ';' expected",
                    "[ERROR] Failed to execute goal org.apache.maven.plugins:maven-compiler-plugin:3.8.1:testCompile (default-testCompile) on project svc: Compilation failure",
                ]
            )
            r_sel = classify_maven_test_compile_failure(
                repo_root=td,
                mvn_output=sel_err_out,
                changed_files=["svc/src/main/java/com/demo/VoiceService.java"],
                selected_test_files=["svc/src/test/java/com/demo/VoiceServiceTest.java"],
            )
            self.assertFalse(r_sel["eligible"])
            self.assertEqual(r_sel["reason"], "selected_test_compile_error")

            # 4. Surefire test failure must NOT be skipped
            sf_err_out = "\n".join(
                [
                    "[ERROR] Tests run: 1, Failures: 1, Errors: 0, Skipped: 0",
                    "[ERROR] Failed to execute goal org.apache.maven.plugins:maven-surefire-plugin:2.22.2:test (default-test) on project svc: There are test failures.",
                ]
            )
            r_sf = classify_maven_test_compile_failure(
                repo_root=td,
                mvn_output=sf_err_out,
                changed_files=["svc/src/main/java/com/demo/VoiceService.java"],
                selected_test_files=["svc/src/test/java/com/demo/VoiceServiceTest.java"],
            )
            self.assertFalse(r_sf["eligible"])
            self.assertEqual(r_sf["reason"], "surefire_failure")


class AgentVerifyMavenFallbackEndToEndTests(unittest.TestCase):
    def test_agent_verify_falls_back_on_unrelated_broken_test_in_changed_tests_and_compile_modes(self):
        verify_bin = os.path.join(ROOT, "bin", "agent-verify")
        with tempfile.TemporaryDirectory() as td:
            fake_bin = os.path.join(td, "fakebin")
            repo = os.path.join(td, "repo")
            mvn_log = os.path.join(td, "mvn.log")
            javac_log = os.path.join(td, "javac.log")
            os.makedirs(fake_bin)
            os.makedirs(repo)

            broken_rel = "svc/src/test/java/com/demo/OpenAiCallBackListenerTest.java"
            broken_abs = os.path.join(repo, broken_rel)

            # Fake mvn: fail full `test` / `test-compile` with unrelated broken testCompile error,
            # succeed on fallback goals (`process-test-resources`, `compile`, `surefire:test`).
            _write(
                os.path.join(fake_bin, "mvn"),
                f"""#!/usr/bin/env bash
echo "$@" >> "{mvn_log}"
case " $* " in
  *" dependency:build-classpath "*)
    mkdir -p svc/target/classes svc/target/test-classes
    echo "/fake/junit.jar" > svc/target/.ai_guard_test_cp
    exit 0
    ;;
  *" surefire:test "*)
    exit 0
    ;;
  *" compile "*)
    exit 0
    ;;
  *" test "*|*" test-compile "*)
    echo "[ERROR] COMPILATION ERROR :"
    echo "[ERROR] {broken_abs}:[99,17] method dup() is already defined in class com.demo.OpenAiCallBackListenerTest"
    echo "[ERROR] Failed to execute goal org.apache.maven.plugins:maven-compiler-plugin:3.8.1:testCompile (default-testCompile) on project svc: Compilation failure"
    exit 1
    ;;
esac
exit 0
""",
            )
            os.chmod(os.path.join(fake_bin, "mvn"), 0o755)
            _write(
                os.path.join(fake_bin, "java"),
                '#!/usr/bin/env bash\necho \'openjdk version "1.8.0_462"\' >&2\nexit 0\n',
            )
            os.chmod(os.path.join(fake_bin, "java"), 0o755)
            _write(
                os.path.join(fake_bin, "javac"),
                f'#!/usr/bin/env bash\necho "$@" >> "{javac_log}"\nexit 0\n',
            )
            os.chmod(os.path.join(fake_bin, "javac"), 0o755)

            _init_git_repo(repo)
            _write(os.path.join(repo, "pom.xml"), "<project><properties><java.version>1.8</java.version></properties></project>\n")
            _write(os.path.join(repo, "svc/pom.xml"), "<project/>\n")
            _write(os.path.join(repo, "svc/src/main/java/com/demo/CacheManager.java"), "package com.demo; public class CacheManager { int v() { return 1; } }\n")
            _write(os.path.join(repo, broken_rel), "package com.demo; public class OpenAiCallBackListenerTest { void dup(){} void dup(){} }\n")
            _git(repo, "add", ".")
            _git(repo, "commit", "-q", "--no-verify", "-m", "init")

            # Change main class + add new behavior test
            _write(os.path.join(repo, "svc/src/main/java/com/demo/CacheManager.java"), "package com.demo; public class CacheManager { int v() { return 2; } }\n")
            _write(
                os.path.join(repo, "svc/src/test/java/com/demo/CacheManagerTest.java"),
                "package com.demo;\nimport org.junit.Test;\npublic class CacheManagerTest { @Test public void ok() {} }\n",
            )

            env = dict(os.environ)
            env["PATH"] = fake_bin + ":" + env["PATH"]
            env.pop("JAVA_HOME", None)

            # 1. --changed-tests should trigger targeted testCompile fallback and succeed
            res = subprocess.run(
                [verify_bin, "--allow-jdk-mismatch", "--changed-tests"],
                cwd=repo,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, msg=res.stdout + "\n" + res.stderr)
            self.assertIn("自动启用定向测试编译兜底", res.stderr)
            self.assertIn(broken_rel, res.stderr)

            with open(mvn_log, "r", encoding="utf-8") as fp:
                mvn_calls = [ln.strip() for ln in fp.read().splitlines() if ln.strip()]
            self.assertTrue(any("dependency:build-classpath" in c for c in mvn_calls), msg=str(mvn_calls))
            self.assertTrue(any("surefire:test" in c and "-Dtest=CacheManagerTest" in c for c in mvn_calls), msg=str(mvn_calls))

            with open(javac_log, "r", encoding="utf-8") as fp:
                javac_call = fp.read().strip()
            self.assertIn("CacheManagerTest.java", javac_call)
            self.assertNotIn("OpenAiCallBackListenerTest.java", javac_call)

            with open(os.path.join(repo, ".git", ".ai_guard_verified"), "r", encoding="utf-8") as fp:
                receipt = json.load(fp)
            self.assertTrue(receipt["ran_tests"])
            self.assertEqual(receipt.get("fallback_mode"), "targeted-test-compile")
            self.assertEqual(receipt.get("skipped_baseline_broken_tests"), [broken_rel])

            # 2. --full-verify must stay strict and NOT fallback
            res_full = subprocess.run(
                [verify_bin, "--allow-jdk-mismatch", "--full-verify"],
                cwd=repo,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res_full.returncode, 0)

            # 3. Default compile mode (bare `agent-verify`) with only main changes falls back to `mvn compile`
            os.remove(os.path.join(repo, "svc/src/test/java/com/demo/CacheManagerTest.java"))
            res_cmp = subprocess.run(
                [verify_bin, "--allow-jdk-mismatch"],
                cwd=repo,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_cmp.returncode, 0, msg=res_cmp.stdout + "\n" + res_cmp.stderr)
            with open(os.path.join(repo, ".git", ".ai_guard_verified"), "r", encoding="utf-8") as fp:
                receipt_cmp = json.load(fp)
            self.assertFalse(receipt_cmp["ran_tests"])
            self.assertEqual(receipt_cmp.get("fallback_mode"), "targeted-test-compile")

    def test_real_maven_multimodule_fallback_passes_good_test_and_fails_bad_assertion(self):
        """Real Maven + javac integration test (runs when mvn/javac & local m2 cache are available)."""
        if not (shutil.which("mvn") and shutil.which("javac")):
            self.skipTest("mvn or javac not available")
        m2_repo = os.path.expanduser("~/.m2/repository")
        if not (
            os.path.isfile(os.path.join(m2_repo, "junit/junit/4.12/junit-4.12.jar"))
            and os.path.isdir(os.path.join(m2_repo, "org/apache/maven/plugins/maven-surefire-plugin/2.22.2"))
        ):
            self.skipTest("Required local Maven artifacts not cached")

        verify_bin = os.path.join(ROOT, "bin", "agent-verify")
        with tempfile.TemporaryDirectory() as td:
            _init_git_repo(td)
            _write(
                os.path.join(td, "pom.xml"),
                """<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <groupId>com.exp</groupId><artifactId>parent</artifactId><version>1.0-SNAPSHOT</version>
  <packaging>pom</packaging>
  <properties>
    <maven.compiler.source>1.8</maven.compiler.source>
    <maven.compiler.target>1.8</maven.compiler.target>
    <project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>
  </properties>
  <build>
    <pluginManagement>
      <plugins>
        <plugin>
          <groupId>org.apache.maven.plugins</groupId>
          <artifactId>maven-surefire-plugin</artifactId>
          <version>2.22.2</version>
        </plugin>
      </plugins>
    </pluginManagement>
  </build>
  <modules><module>mod-common</module><module>mod-svc</module></modules>
</project>
""",
            )
            _write(
                os.path.join(td, "mod-common/pom.xml"),
                """<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <parent><groupId>com.exp</groupId><artifactId>parent</artifactId><version>1.0-SNAPSHOT</version></parent>
  <artifactId>mod-common</artifactId>
</project>
""",
            )
            _write(
                os.path.join(td, "mod-common/src/main/java/com/exp/MathUtil.java"),
                "package com.exp; public class MathUtil { public static int add(int a, int b) { return a + b; } }\n",
            )
            _write(
                os.path.join(td, "mod-common/src/test/java/com/exp/UpstreamBrokenTest.java"),
                "package com.exp; public class UpstreamBrokenTest { void dup(){} void dup(){} }\n",
            )
            _write(
                os.path.join(td, "mod-svc/pom.xml"),
                """<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <parent><groupId>com.exp</groupId><artifactId>parent</artifactId><version>1.0-SNAPSHOT</version></parent>
  <artifactId>mod-svc</artifactId>
  <dependencies>
    <dependency><groupId>com.exp</groupId><artifactId>mod-common</artifactId><version>1.0-SNAPSHOT</version></dependency>
    <dependency><groupId>junit</groupId><artifactId>junit</artifactId><version>4.12</version><scope>test</scope></dependency>
  </dependencies>
</project>
""",
            )
            _write(
                os.path.join(td, "mod-svc/src/main/java/com/exp/CalcService.java"),
                "package com.exp; public class CalcService { public int run() { return MathUtil.add(2, 3); } }\n",
            )
            _write(
                os.path.join(td, "mod-svc/src/test/java/com/exp/CalcHelper.java"),
                "package com.exp; public class CalcHelper { public static int expected() { return 5; } }\n",
            )
            _write(
                os.path.join(td, "mod-svc/src/test/java/com/exp/BrokenBaselineTest.java"),
                "package com.exp; public class BrokenBaselineTest { void broken() { missingMethod(); } }\n",
            )
            _git(td, "add", ".")
            _git(td, "commit", "-q", "--no-verify", "-m", "init")

            # Add passing behavior test for CalcService (using CalcHelper)
            test_file = os.path.join(td, "mod-svc/src/test/java/com/exp/CalcServiceTest.java")
            _write(
                test_file,
                "package com.exp;\n"
                "import org.junit.Test;\n"
                "import static org.junit.Assert.*;\n"
                "public class CalcServiceTest {\n"
                "    @Test public void calculatesUsingUpstreamAndHelper() {\n"
                "        assertEquals(CalcHelper.expected(), new CalcService().run());\n"
                "    }\n"
                "}\n",
            )

            res_ok = subprocess.run(
                [verify_bin, "--allow-jdk-mismatch", "--changed-tests"],
                cwd=td,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res_ok.returncode, 0, msg=res_ok.stdout + "\n" + res_ok.stderr)
            self.assertIn("自动启用定向测试编译兜底", res_ok.stderr)
            self.assertTrue(os.path.isfile(os.path.join(td, ".git", ".ai_guard_verified")))

            # Now make assertion fail: fallback MUST still fail and NOT issue a fresh passing result
            _write(
                test_file,
                "package com.exp;\n"
                "import org.junit.Test;\n"
                "import static org.junit.Assert.*;\n"
                "public class CalcServiceTest {\n"
                "    @Test public void calculatesUsingUpstreamAndHelper() {\n"
                "        assertEquals(999, new CalcService().run());\n"
                "    }\n"
                "}\n",
            )
            res_fail = subprocess.run(
                [verify_bin, "--allow-jdk-mismatch", "--changed-tests"],
                cwd=td,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res_fail.returncode, 0, msg="Failing assertion must fail even under fallback")


if __name__ == "__main__":
    unittest.main()

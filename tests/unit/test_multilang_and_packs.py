# -*- coding: utf-8 -*-
"""Unit tests for three-tier rule packs (core/java/team), multi-language stack detection, and adaptive agent-verify."""

import json
import os
import subprocess
import tempfile
import unittest

from guard_lib import BASE_DIR
from guard_lib.core.scanner import scan_text
from guard_lib.core.stack_detector import detect_repo_stack, parse_java_major
from guard_lib.packs import parse_pack_selection


class TestMultiLanguageAndPacks(unittest.TestCase):
    def test_three_tier_pack_selection_and_common_alias(self) -> None:
        self.assertEqual(parse_pack_selection("core"), {"core"})
        self.assertEqual(parse_pack_selection("java"), {"java"})
        self.assertEqual(parse_pack_selection("team"), {"team"})
        self.assertEqual(parse_pack_selection("common"), {"core", "java"})
        self.assertEqual(parse_pack_selection("all"), {"core", "java", "team"})

        code = (
            "public class Demo {\n"
            "  void run() {\n"
            "    var x = 1;\n"
            '    String token = "AKIAQWERTYUIOPASDFGH";\n'
            "  }\n"
            "}\n"
        )
        core_ids = {v.rule_id for v in scan_text("src/main/java/Demo.java", code, enabled_packs={"core"})}
        java_ids = {v.rule_id for v in scan_text("src/main/java/Demo.java", code, enabled_packs={"java"})}
        self.assertIn("SECURITY-001-HARDCODED-SECRET", core_ids)
        self.assertNotIn("LEGACY-001-SYNTAX", core_ids)
        self.assertIn("LEGACY-001-SYNTAX", java_ids)
        self.assertNotIn("SECURITY-001-HARDCODED-SECRET", java_ids)

    def test_core_secret_rule_works_on_go_and_python_files(self) -> None:
        go_code = 'package main\nconst token = "ghp_1234567890abcdefghijklmnop"\n'
        vs = scan_text("cmd/server/main.go", go_code, enabled_packs={"core"})
        self.assertEqual([v.rule_id for v in vs], ["SECURITY-001-HARDCODED-SECRET"])

    def test_detect_repo_stack_multilang(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "pyproject.toml"), "w", encoding="utf-8") as fp:
                fp.write("[project]\nname = 'demo'\n")
            with open(os.path.join(td, "package.json"), "w", encoding="utf-8") as fp:
                json.dump({"name": "demo", "devDependencies": {"typescript": "^5.0.0"}}, fp)
            with open(os.path.join(td, "go.mod"), "w", encoding="utf-8") as fp:
                fp.write("module example.com/demo\n")

            stack = detect_repo_stack(td)
            self.assertFalse(stack["is_java_project"])
            self.assertIn("python", stack["languages"])
            self.assertIn("typescript", stack["languages"])
            self.assertIn("go", stack["languages"])

    def test_agent_verify_adapts_to_python_repo_without_jdk8(self) -> None:
        verify_bin = os.path.join(BASE_DIR, "bin", "agent-verify")
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["git", "init", "-q"], cwd=td, check=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=td, check=True)
            subprocess.run(["git", "config", "user.email", "tester@example.com"], cwd=td, check=True)
            with open(os.path.join(td, "pyproject.toml"), "w", encoding="utf-8") as fp:
                fp.write("[project]\nname = 'pydemo'\n")
            os.makedirs(os.path.join(td, "tests"), exist_ok=True)
            with open(os.path.join(td, "tests", "test_sample.py"), "w", encoding="utf-8") as fp:
                fp.write(
                    "import unittest\n"
                    "class T(unittest.TestCase):\n"
                    "    def test_ok(self):\n"
                    "        self.assertEqual(1 + 1, 2)\n"
                )
            subprocess.run(["git", "add", "."], cwd=td, check=True)
            subprocess.run(["git", "commit", "-q", "--no-verify", "-m", "init"], cwd=td, check=True)

            env = dict(os.environ)
            env["JAVA_HOME"] = "/nonexistent-jdk"
            res = subprocess.run([verify_bin, "--changed-tests"], cwd=td, env=env, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, msg=res.stdout + "\n" + res.stderr)

            receipt_path = os.path.join(td, ".git", ".ai_guard_verified")
            self.assertTrue(os.path.isfile(receipt_path))
            with open(receipt_path, "r", encoding="utf-8") as fp:
                receipt = json.load(fp)
            self.assertEqual(receipt["stack"], "python")
            self.assertTrue(receipt["ran_tests"])

    def test_java_version_detection_across_maven_gradle_dotfiles_and_config(self) -> None:
        self.assertEqual(parse_java_major("1.8.0_462"), 8)
        self.assertEqual(parse_java_major("VERSION_1_8"), 8)
        self.assertEqual(parse_java_major("temurin-17.0.9+9"), 17)
        self.assertEqual(parse_java_major('openjdk version "21.0.2"'), 21)
        self.assertIsNone(parse_java_major("${java.version}"))

        # 1. Maven multi-module inheriting ${jdk.version} from parent pom.xml
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "pom.xml"), "w", encoding="utf-8") as fp:
                fp.write(
                    "<project><properties><jdk.version>17</jdk.version>"
                    "<maven.compiler.release>${jdk.version}</maven.compiler.release></properties></project>\n"
                )
            sub = os.path.join(td, "service-a")
            os.makedirs(sub)
            with open(os.path.join(sub, "pom.xml"), "w", encoding="utf-8") as fp:
                fp.write("<project><artifactId>service-a</artifactId></project>\n")
            stack = detect_repo_stack(sub)
            self.assertTrue(stack["is_java_project"])
            self.assertEqual(stack["java_major"], 17)
            self.assertEqual(stack["java_version_source"], "pom.xml")

        # 2. Gradle build.gradle.kts + Spring Boot 3.2.0
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "build.gradle.kts"), "w", encoding="utf-8") as fp:
                fp.write(
                    'plugins { id("org.springframework.boot") version "3.2.0" }\n'
                    "java { toolchain { languageVersion.set(JavaLanguageVersion.of(21)) } }\n"
                )
            stack = detect_repo_stack(td)
            self.assertEqual(stack["java_major"], 21)
            self.assertEqual(stack["boot_major"], 3)
            self.assertIn("gradle", stack["build_tools"])

        # 3. Empty pom.xml -> unknown (not hardcoded to 8); .java-version -> 11; config override -> 1.8
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "pom.xml"), "w", encoding="utf-8") as fp:
                fp.write("<project/>\n")
            s_unknown = detect_repo_stack(td)
            self.assertTrue(s_unknown["is_java_project"])
            self.assertIsNone(s_unknown["java_major"])
            self.assertEqual(s_unknown["java_version_source"], "unknown")

            with open(os.path.join(td, ".java-version"), "w", encoding="utf-8") as fp:
                fp.write("temurin-11.0.21\n")
            s_dotfile = detect_repo_stack(td)
            self.assertEqual(s_dotfile["java_major"], 11)
            self.assertEqual(s_dotfile["java_version_source"], ".java-version")

            os.makedirs(os.path.join(td, ".ai-guard"), exist_ok=True)
            with open(os.path.join(td, ".ai-guard", "config.json"), "w", encoding="utf-8") as fp:
                json.dump({"toolchain": {"java": {"version": "1.8", "strict": True}}}, fp)
            s_cfg = detect_repo_stack(td)
            self.assertEqual(s_cfg["java_major"], 8)
            self.assertEqual(s_cfg["java_version"], "1.8")
            self.assertEqual(s_cfg["java_version_source"], ".ai-guard/config.json")
            self.assertTrue(s_cfg["java_strict"])

    def test_java_syntax_rules_adapt_to_target_jdk_major(self) -> None:
        sample = (
            "import jakarta.servlet.http.HttpServletRequest;\n"
            "import java.util.List;\n"
            "public class Demo {\n"
            "  record Pair(String k, String v) {}\n"
            "  void run(List<String> items) {\n"
            "    var xs = List.of(\"a\");\n"
            "    boolean b = \" \".isBlank();\n"
            "    List<String> out = items.stream().toList();\n"
            "  }\n"
            "}\n"
        )
        # JDK 8: blocks List.of, var, isBlank, record, toList, and jakarta
        vs8 = scan_text(
            "Demo.java",
            sample,
            repo_stack={"is_java_project": True, "java_major": 8, "boot_major": 2, "boot_minor": 1},
            enabled_packs={"java"},
        )
        msgs8 = "\n".join(v.message for v in vs8)
        self.assertIn("List.of", msgs8)
        self.assertIn("'var'", msgs8)
        self.assertIn("record", msgs8.lower())
        self.assertIn("Stream.toList", msgs8)
        self.assertIn("jakarta.*", msgs8)

        # JDK 11: allows List.of / var / isBlank, still blocks Java 14+ record and Java 16+ Stream.toList
        vs11 = scan_text(
            "Demo.java",
            sample,
            repo_stack={"is_java_project": True, "java_major": 11, "boot_major": 2, "boot_minor": 7},
            enabled_packs={"java"},
        )
        msgs11 = "\n".join(v.message for v in vs11)
        self.assertNotIn("List.of", msgs11)
        self.assertNotIn("'var'", msgs11)
        self.assertNotIn("isBlank", msgs11)
        self.assertIn("record", msgs11.lower())
        self.assertIn("Stream.toList", msgs11)

        # JDK 17 + Spring Boot 3: allows all modern Java 17 syntax and jakarta.*
        vs17 = scan_text(
            "Demo.java",
            sample,
            repo_stack={"is_java_project": True, "java_major": 17, "boot_major": 3, "boot_minor": 2},
            enabled_packs={"java"},
        )
        self.assertEqual(vs17, [])

        # Unknown JDK version in a Java repo: fail-open on LEGACY-001-SYNTAX
        vs_unknown = scan_text(
            "Demo.java",
            sample,
            repo_stack={"is_java_project": True, "java_major": None},
            enabled_packs={"java"},
        )
        self.assertNotIn("LEGACY-001-SYNTAX", {v.rule_id for v in vs_unknown})

    def test_auto_pack_selection_and_repo_config_packs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with open(os.path.join(td, "pyproject.toml"), "w", encoding="utf-8") as fp:
                fp.write("[project]\nname = 'pyonly'\n")
            os.makedirs(os.path.join(td, ".ai-guard"), exist_ok=True)
            with open(os.path.join(td, ".ai-guard", "config.json"), "w", encoding="utf-8") as fp:
                json.dump({"packs": "auto"}, fp)
            self.assertEqual(parse_pack_selection(None, repo_path=td), {"core"})

            with open(os.path.join(td, "build.gradle"), "w", encoding="utf-8") as fp:
                fp.write("sourceCompatibility = '17'\n")
            with open(os.path.join(td, ".ai-guard", "config.json"), "w", encoding="utf-8") as fp:
                json.dump({"packs": ["auto", "team"]}, fp)
            self.assertEqual(parse_pack_selection(None, repo_path=td), {"core", "java", "team"})

    def test_agent_verify_dynamic_jdk17_gradle_and_custom_verify_config(self) -> None:
        verify_bin = os.path.join(BASE_DIR, "bin", "agent-verify")

        # 1. Gradle Java 17 project: passes with JDK 17 without --allow-modern-jdk, fails with mismatched JDK 8
        with tempfile.TemporaryDirectory() as td:
            fake_bin = os.path.join(td, "fakebin")
            repo = os.path.join(td, "repo")
            os.makedirs(fake_bin)
            os.makedirs(os.path.join(repo, "src", "main", "java", "com", "a"))
            os.makedirs(os.path.join(repo, "src", "test", "java", "com", "a"))

            gradle_log = os.path.join(td, "gradle.log")
            gradlew = os.path.join(repo, "gradlew")
            with open(gradlew, "w", encoding="utf-8") as fp:
                fp.write(f'#!/usr/bin/env bash\necho "$@" >> "{gradle_log}"\nexit 0\n')
            os.chmod(gradlew, 0o755)

            java_stub = os.path.join(fake_bin, "java")
            with open(java_stub, "w", encoding="utf-8") as fp:
                fp.write('#!/usr/bin/env bash\necho \'openjdk version "17.0.9"\' >&2\nexit 0\n')
            os.chmod(java_stub, 0o755)

            subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=repo, check=True)
            subprocess.run(["git", "config", "user.email", "tester@example.com"], cwd=repo, check=True)
            with open(os.path.join(repo, "build.gradle"), "w", encoding="utf-8") as fp:
                fp.write("sourceCompatibility = JavaVersion.VERSION_17\n")
            with open(os.path.join(repo, "src", "test", "java", "com", "a", "OrderServiceTest.java"), "w", encoding="utf-8") as fp:
                fp.write("public class OrderServiceTest {}\n")
            subprocess.run(["git", "add", "."], cwd=repo, check=True)
            subprocess.run(["git", "commit", "-q", "--no-verify", "-m", "init"], cwd=repo, check=True)

            with open(os.path.join(repo, "src", "main", "java", "com", "a", "OrderService.java"), "w", encoding="utf-8") as fp:
                fp.write("package com.a; public class OrderService {}\n")

            env = dict(os.environ)
            env["PATH"] = fake_bin + ":" + env["PATH"]
            env.pop("JAVA_HOME", None)

            res = subprocess.run([verify_bin, "--changed-tests"], cwd=repo, env=env, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, msg=res.stdout + "\n" + res.stderr)
            with open(gradle_log, "r", encoding="utf-8") as fp:
                logged = fp.read().strip()
            self.assertIn("--tests *OrderServiceTest", logged)

            # Switch fake java to 1.8 and isolate PATH/HOME so no local JDK 17 can be auto-discovered
            with open(java_stub, "w", encoding="utf-8") as fp:
                fp.write('#!/usr/bin/env bash\necho \'openjdk version "1.8.0_462"\' >&2\nexit 0\n')
            os.chmod(java_stub, 0o755)
            # Only assert mismatch when host does not have a real JDK 17 auto-discovered via /usr/libexec/java_home
            has_host_jdk17 = (
                os.path.isfile("/usr/libexec/java_home")
                and subprocess.run(["/usr/libexec/java_home", "-v", "17"], capture_output=True).returncode == 0
            )
            if not has_host_jdk17:
                res_bad = subprocess.run([verify_bin, "--changed-tests"], cwd=repo, env=env, capture_output=True, text=True)
                self.assertNotEqual(res_bad.returncode, 0)

        # 2. Project-custom `verify` commands in .ai-guard/config.json (tool-agnostic)
        with tempfile.TemporaryDirectory() as td:
            subprocess.run(["git", "init", "-q"], cwd=td, check=True)
            subprocess.run(["git", "config", "user.name", "Tester"], cwd=td, check=True)
            subprocess.run(["git", "config", "user.email", "tester@example.com"], cwd=td, check=True)
            marker = os.path.join(td, "ran.txt")
            os.makedirs(os.path.join(td, ".ai-guard"), exist_ok=True)
            with open(os.path.join(td, ".ai-guard", "config.json"), "w", encoding="utf-8") as fp:
                json.dump(
                    {
                        "verify": {
                            "compile": f'echo "compile:{{changed_files_csv}}" > "{marker}"',
                            "changed_tests": f'echo "changed:{{changed_files_csv}}" > "{marker}"',
                            "full": f'echo "full" > "{marker}"',
                        }
                    },
                    fp,
                )
            with open(os.path.join(td, "app.txt"), "w", encoding="utf-8") as fp:
                fp.write("hello\n")
            subprocess.run(["git", "add", "."], cwd=td, check=True)
            subprocess.run(["git", "commit", "-q", "--no-verify", "-m", "init"], cwd=td, check=True)

            with open(os.path.join(td, "app.txt"), "w", encoding="utf-8") as fp:
                fp.write("hello world\n")

            res = subprocess.run([verify_bin, "--changed-tests"], cwd=td, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, msg=res.stdout + "\n" + res.stderr)
            with open(marker, "r", encoding="utf-8") as fp:
                self.assertIn("changed:app.txt", fp.read())
            with open(os.path.join(td, ".git", ".ai_guard_verified"), "r", encoding="utf-8") as fp:
                receipt = json.load(fp)
            self.assertEqual(receipt["verify_source"], "config")
            self.assertTrue(receipt["ran_tests"])


if __name__ == "__main__":
    unittest.main()

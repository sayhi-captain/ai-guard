# -*- coding: utf-8 -*-
"""Unit tests for local-machine language detection and lazy zh/en localization."""

import ast
import os
import pathlib
import string
import subprocess
import tempfile
import unittest

from guard_lib import BASE_DIR
from guard_lib.core import i18n, i18n_zh
from guard_lib.core.models import Violation
from guard_lib.packs import get_active_rules, get_rule_catalog


class TestI18nLocaleAndCatalog(unittest.TestCase):
    """Verify locale precedence, dual-language CLI/Violation rendering, and catalog completeness."""

    def test_detect_lang_precedence_and_neutral_posix_skip(self):
        # Explicit AI_GUARD_LANG overrides POSIX locale vars
        self.assertEqual(
            i18n.detect_lang(env={"AI_GUARD_LANG": "en", "LANG": "zh_CN.UTF-8"}, allow_os_probe=False),
            "en",
        )
        self.assertEqual(
            i18n.detect_lang(env={"AI_GUARD_LANG": "zh_CN", "LANG": "en_US.UTF-8"}, allow_os_probe=False),
            "zh",
        )
        # Neutral POSIX locales (C / POSIX / C.UTF-8) are skipped instead of masking downstream vars
        self.assertEqual(
            i18n.detect_lang(env={"LC_ALL": "C.UTF-8", "LANG": "zh_CN.UTF-8"}, allow_os_probe=False),
            "zh",
        )
        self.assertEqual(
            i18n.detect_lang(env={"LC_ALL": "POSIX", "LANG": "C"}, allow_os_probe=False),
            "en",
        )
        # LANGUAGE colon-separated fallback list
        self.assertEqual(
            i18n.detect_lang(env={"LANGUAGE": "C:zh_Hans:en"}, allow_os_probe=False),
            "zh",
        )

    def test_violation_renders_local_lang_while_to_dict_stays_canonical_english(self):
        v = Violation(
            rule_id="LEGACY-005-SQL-INJECTION",
            severity="ERROR",
            file_path="OrderMapper.xml",
            line_no=12,
            line_content="SELECT id FROM orders WHERE name = '${name}'",
            message="Do not interpolate ${name} inside MyBatis XML statements; use #{} to prevent SQL injection",
            fix_suggestion="Use #{} parameter placeholders; for ORDER BY or table names, enforce a strict whitelist enum.",
        )

        old = os.environ.get("AI_GUARD_LANG")
        try:
            os.environ["AI_GUARD_LANG"] = "en"
            en_str = str(v)
            self.assertIn("Block reason", en_str)
            self.assertIn("Do not interpolate ${name}", en_str)
            self.assertEqual(v.to_dict()["message"], v.message)

            os.environ["AI_GUARD_LANG"] = "zh"
            zh_str = str(v)
            self.assertIn("拦截原因", zh_str)
            self.assertIn("禁止在 MyBatis XML 语句中使用 ${name}", zh_str)
            # Machine-readable JSON dict remains canonical English
            self.assertEqual(v.to_dict()["message"], v.message)
        finally:
            if old is None:
                os.environ.pop("AI_GUARD_LANG", None)
            else:
                os.environ["AI_GUARD_LANG"] = old

    def test_cli_switches_output_language_cleanly_between_en_and_zh(self):
        guard_bin = os.path.join(BASE_DIR, "bin", "ai-guard")
        with tempfile.TemporaryDirectory() as td:
            sample = os.path.join(td, "BadLock.java")
            with open(sample, "w", encoding="utf-8") as fp:
                fp.write("public class BadLock {\n    String sql = \"SELECT id FROM t FOR UPDATE\";\n}\n")

            env_en = dict(os.environ, AI_GUARD_LANG="en")
            r_en = subprocess.run(
                [guard_bin, "--file", sample, "--no-audit"],
                env=env_en,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_en.returncode, 1)
            self.assertIn("Security redline blocked", r_en.stdout)
            self.assertIn("Explicit database lock FOR UPDATE is strictly forbidden", r_en.stdout)

            env_zh = dict(os.environ, AI_GUARD_LANG="zh")
            r_zh = subprocess.run(
                [guard_bin, "--file", sample, "--no-audit"],
                env=env_zh,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_zh.returncode, 1)
            self.assertIn("安全红线阻断", r_zh.stdout)
            self.assertIn("全场景严禁使用显式数据库锁 FOR UPDATE", r_zh.stdout)

            # --list-packs respects AI_GUARD_LANG
            p_en = subprocess.run([guard_bin, "--list-packs"], env=env_en, capture_output=True, text=True, check=True)
            p_zh = subprocess.run([guard_bin, "--list-packs"], env=env_zh, capture_output=True, text=True, check=True)
            self.assertIn("Rule Packs", p_en.stdout)
            self.assertIn("规则分包清单", p_zh.stdout)

    def test_all_t_keys_and_rules_have_complete_zh_translations(self):
        root = pathlib.Path(BASE_DIR)
        fmt = string.Formatter()

        def _placeholders(tmpl: str):
            return sorted(fname for _, fname, _, _ in fmt.parse(tmpl) if fname is not None)

        py_targets = [
            p
            for p in sorted(root.rglob("*.py"))
            if not any(part in p.parts for part in ("tests", ".git", "__pycache__"))
        ]
        for p in sorted((root / "bin").iterdir()):
            if p.is_file():
                first = p.read_text(encoding="utf-8", errors="ignore").splitlines()[:1]
                if first and "python" in first[0]:
                    py_targets.append(p)

        missing_keys = []
        mismatched = []
        for p in py_targets:
            src = p.read_text(encoding="utf-8")
            tree = ast.parse(src, str(p))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    fn = node.func
                    name = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
                    if name in ("t", "translate") and len(node.args) >= 2:
                        if isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                            key = node.args[0].value
                            if key not in i18n_zh.MESSAGES:
                                missing_keys.append(key)
                            elif isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
                                en_ph = _placeholders(node.args[1].value)
                                zh_ph = _placeholders(i18n_zh.MESSAGES[key])
                                if en_ph != zh_ph:
                                    mismatched.append((key, en_ph, zh_ph))

        self.assertEqual(missing_keys, [], f"Missing zh translations for keys: {missing_keys}")
        self.assertEqual(mismatched, [], f"Placeholder mismatches: {mismatched}")

        for rule in get_rule_catalog():
            self.assertIn(rule["id"], i18n_zh.RULE_TEXTS, f"Missing RULE_TEXTS for {rule['id']}")

        for rule in get_active_rules():
            rid = rule["id"]
            fix = rule.get("fix", "")
            for pat in rule.get("patterns", []):
                en_msg = pat[1]
                zh_msg, _ = i18n_zh.localize_violation(rid, en_msg, fix)
                self.assertNotEqual(zh_msg, en_msg, f"Untranslated static message for {rid}: {en_msg}")


if __name__ == "__main__":
    unittest.main()

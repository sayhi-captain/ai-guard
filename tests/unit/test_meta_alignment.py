# -*- coding: utf-8 -*-
"""
Meta-Alignment & Doc-CLI Verification Tests (A1, A2, A3)
--------------------------------------------------------
Machine-enforces the repository invariants:
1. `rules/lessons-lint-mapping.md` matches code metadata (`guard-hygiene docs --check`)
2. Every rule in registry exists in mapping doc, and NO ghost rules exist in mapping doc
3. `LSN-001~0XX` ranges across all core docs match the actual max LSN number in registry
4. Every rule in registry has explicit test coverage in tests/
5. CLI flags documented in README.md / AGENTS.md actually exist in `--help` output
"""

import os
import re
import subprocess
import unittest
from typing import Dict, Set

from guard_lib import BASE_DIR
from guard_lib.packs import get_rule_catalog
from guard_lib.packs.metadata import DESIGN_SIGNAL_METADATA, get_max_lsn_number, sync_rule_docs

_RULE_ID_RE = re.compile(r"`((?:LEGACY|LESSON|AI-HYGIENE|SECURITY|DESIGN)-\d{3}[A-Z0-9-]*)`")
_LSN_RANGE_RE = re.compile(r"LSN-001\s*[~～-]\s*(?:LSN-)?0*(\d+)")
_CLI_TOOLS = [
    "ai-guard",
    "guard-hygiene",
    "guard-review",
    "guard-audit",
    "guard-release",
    "guard-ledger",
    "guard-prompts",
    "guard-ui",
    "guard-agent-hook",
    "agent-verify",
]


class TestMetaAlignment(unittest.TestCase):
    def test_generated_mapping_doc_in_sync(self) -> None:
        res = sync_rule_docs(repo_path=BASE_DIR, check_only=True)
        self.assertTrue(
            res["ok"],
            f"rules/lessons-lint-mapping.md out of sync with code: {res['out_of_sync']}. "
            "Run `./bin/guard-hygiene docs --sync --dir .`",
        )

    def test_registry_and_mapping_doc_bijection(self) -> None:
        catalog = get_rule_catalog()
        registry_ids: Set[str] = {r["id"] for r in catalog}
        design_ids: Set[str] = {d["id"] for d in DESIGN_SIGNAL_METADATA}
        all_known_ids = registry_ids | design_ids

        mapping_path = os.path.join(BASE_DIR, "rules", "lessons-lint-mapping.md")
        with open(mapping_path, "r", encoding="utf-8") as fp:
            doc_text = fp.read()

        doc_ids: Set[str] = set(_RULE_ID_RE.findall(doc_text))
        missing_in_doc = registry_ids - doc_ids
        ghost_in_doc = doc_ids - all_known_ids

        self.assertEqual(missing_in_doc, set(), f"Rules missing from lessons-lint-mapping.md: {sorted(missing_in_doc)}")
        self.assertEqual(ghost_in_doc, set(), f"Ghost rules in lessons-lint-mapping.md not in code: {sorted(ghost_in_doc)}")

    def test_doc_lsn_range_matches_max_registered(self) -> None:
        catalog = get_rule_catalog()
        max_lsn = get_max_lsn_number(catalog)
        self.assertGreaterEqual(max_lsn, 12)

        core_docs = [
            "README.md",
            "AGENTS.md",
            os.path.join("rules", "AGENTS-SYSTEM-PROMPT.md"),
            os.path.join("rules", "team", "INDATA-LESSONS-GUIDE.md"),
        ]
        for rel in core_docs:
            full = os.path.join(BASE_DIR, rel)
            with open(full, "r", encoding="utf-8") as fp:
                text = fp.read()
            for m in _LSN_RANGE_RE.finditer(text):
                doc_upper = int(m.group(1))
                self.assertEqual(
                    doc_upper,
                    max_lsn,
                    f"{rel} mentions '{m.group(0)}' but max registered LSN is {max_lsn:03d}",
                )

    def test_every_rule_has_metadata_and_stage(self) -> None:
        catalog = get_rule_catalog()
        valid_stages = {"experimental", "warn", "error", "frozen"}
        for r in catalog:
            self.assertIn(r["stage"], valid_stages, f"Invalid stage for {r['id']}: {r['stage']}")
            self.assertTrue(r["owner"], f"Missing owner for {r['id']}")
            self.assertTrue(r["fix"], f"Missing fix suggestion for {r['id']}")

    def test_every_rule_has_real_fixture_or_test_coverage(self) -> None:
        """A2: Scan all fixture files and verify every registered rule is actually exercised."""
        from guard_lib.core.scanner import scan_file

        catalog = get_rule_catalog()
        fired_rule_ids: Set[str] = set()

        fixtures_root = os.path.join(BASE_DIR, "tests", "fixtures")
        for dp, _dns, fns in os.walk(fixtures_root):
            for fn in sorted(fns):
                full = os.path.join(dp, fn)
                for v in scan_file(full, ignore_patterns=[], is_commit_mode=True):
                    fired_rule_ids.add(v.rule_id)

        # Also allow rules tested dynamically via synthetic temp files in run-tests.sh / tests/unit
        corpus_parts = []
        with open(os.path.join(BASE_DIR, "tests", "run-tests.sh"), "r", encoding="utf-8", errors="ignore") as fp:
            corpus_parts.append(fp.read())
        unit_dir = os.path.join(BASE_DIR, "tests", "unit")
        for fn in os.listdir(unit_dir):
            full = os.path.join(unit_dir, fn)
            if os.path.isfile(full):
                with open(full, "r", encoding="utf-8", errors="ignore") as fp:
                    corpus_parts.append(fp.read())
        corpus = "\n".join(corpus_parts)

        untested = []
        for r in catalog:
            rid = r["id"]
            if rid not in fired_rule_ids and rid not in corpus:
                untested.append(rid)
        self.assertEqual(untested, [], f"Rules with zero fixture/test coverage: {untested}")

    def test_documented_cli_flags_exist_in_help(self) -> None:
        """A3: Verify CLI --flags cited in README.md and AGENTS.md exist in tool --help outputs."""
        help_cache: Dict[str, str] = {}
        subcommands_by_tool = {
            "ai-guard": ["doctor", "ci"],
            "guard-review": ["diff", "packet", "tests", "reset"],
            "guard-release": ["check", "snapshot", "rollback-plan"],
            "guard-ledger": [
                "branch", "freeze", "proc", "breaker",
                ("branch", "register"), ("branch", "close"), ("branch", "list"), ("branch", "check"),
                ("freeze", "add"), ("freeze", "thaw"), ("freeze", "list"),
                ("proc", "register"), ("proc", "check"), ("proc", "clean"),
                ("breaker", "status"), ("breaker", "reset"),
            ],
            "guard-prompts": ["sync", "stats", "packet", "purge"],
        }

        for tool in _CLI_TOOLS:
            bin_path = os.path.join(BASE_DIR, "bin", tool)
            if not os.path.isfile(bin_path):
                continue
            parts = []
            r = subprocess.run([bin_path, "--help"], capture_output=True, text=True)
            parts.append(r.stdout + "\n" + r.stderr)
            for sc in subcommands_by_tool.get(tool, []):
                cmd = [bin_path] + (list(sc) if isinstance(sc, tuple) else [sc]) + ["--help"]
                r2 = subprocess.run(cmd, capture_output=True, text=True)
                parts.append(r2.stdout + "\n" + r2.stderr)
            help_cache[tool] = "\n".join(parts)

        cmd_re = re.compile(r"`((?:" + "|".join(re.escape(t) for t in _CLI_TOOLS) + r")\b[^`\n]*)`")
        flag_re = re.compile(r"(?:^|\s)(--[a-z][a-z0-9-]*)")

        for rel in ("README.md", "AGENTS.md"):
            with open(os.path.join(BASE_DIR, rel), "r", encoding="utf-8") as fp:
                content = fp.read()
            for m in cmd_re.finditer(content):
                snippet = m.group(1)
                tool = snippet.split()[0]
                if tool not in help_cache:
                    continue
                for fm in flag_re.finditer(snippet):
                    flag = fm.group(1)
                    self.assertIn(
                        flag,
                        help_cache[tool],
                        f"{rel} documents unknown flag '{flag}' for '{tool}' in `{snippet}`",
                    )


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""
Table-driven inline-annotated fixture test runner (C3).
Supports Semgrep-style line annotations inside `tests/fixtures/annotated/`:
  // expect: RULE_ID  -> RULE_ID must fire on this line or the immediately following line
  // ok: RULE_ID      -> RULE_ID must NOT fire on this line or the immediately following line
"""

import os
import re
import unittest
from typing import Dict, List, Set, Tuple

from guard_lib import BASE_DIR
from guard_lib.core.scanner import scan_text

_EXPECT_RE = re.compile(r"(?://|#|--|<!--)\s*expect:\s*([A-Z0-9-]+)")
_OK_RE = re.compile(r"(?://|#|--|<!--)\s*ok:\s*([A-Z0-9-]+)")


def _parse_annotations(content: str) -> Tuple[List[Tuple[int, str]], List[Tuple[int, str]]]:
    expects: List[Tuple[int, str]] = []
    oks: List[Tuple[int, str]] = []
    for idx, line in enumerate(content.splitlines(), 1):
        for m in _EXPECT_RE.finditer(line):
            expects.append((idx, m.group(1)))
        for m in _OK_RE.finditer(line):
            oks.append((idx, m.group(1)))
    return expects, oks


class TestAnnotatedFixtures(unittest.TestCase):
    def test_all_annotated_fixtures(self) -> None:
        ann_dir = os.path.join(BASE_DIR, "tests", "fixtures", "annotated")
        self.assertTrue(os.path.isdir(ann_dir), f"Missing annotated fixtures dir: {ann_dir}")

        files = sorted(
            fn for fn in os.listdir(ann_dir)
            if not fn.startswith(".") and os.path.isfile(os.path.join(ann_dir, fn))
        )
        self.assertTrue(files, "Expected at least one annotated fixture file")

        for fn in files:
            full = os.path.join(ann_dir, fn)
            with open(full, "r", encoding="utf-8") as fp:
                content = fp.read()

            expects, oks = _parse_annotations(content)
            self.assertTrue(expects or oks, f"{fn} has no expect:/ok: annotations")

            violations = scan_text(full, content, is_commit_mode=True)
            by_rule: Dict[str, Set[int]] = {}
            for v in violations:
                by_rule.setdefault(v.rule_id, set()).add(v.line_no)

            for line_no, rule_id in expects:
                hit_lines = by_rule.get(rule_id, set())
                matched = (line_no in hit_lines) or ((line_no + 1) in hit_lines)
                self.assertTrue(
                    matched,
                    f"{fn}:{line_no} expected {rule_id} on line {line_no} or {line_no + 1}, got hits at {sorted(hit_lines)}",
                )

            for line_no, rule_id in oks:
                hit_lines = by_rule.get(rule_id, set())
                unwanted = (line_no in hit_lines) or ((line_no + 1) in hit_lines)
                self.assertFalse(
                    unwanted,
                    f"{fn}:{line_no} expected NO {rule_id} on line {line_no} or {line_no + 1}, got hits at {sorted(hit_lines)}",
                )


if __name__ == "__main__":
    unittest.main()

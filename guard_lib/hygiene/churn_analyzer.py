# -*- coding: utf-8 -*-
"""
Code Churn Hotspot Analyzer (D4)
--------------------------------
Uses `git log --since=<days> --numstat` to identify files repeatedly rewritten
within a short window — ideal candidates for `.ai-guard/critical-paths.json`
and for spotting AI rework / instability hotspots.
"""

from collections import defaultdict
import os
from typing import Any, Dict, List

from guard_lib.core.git_utils import is_git_repo, run_git
from guard_lib.core.i18n import t
from guard_lib.core.safe_mode import fail_open


def analyze_churn(
    repo_path: str,
    days: int = 30,
    min_commits: int = 3,
    top_n: int = 20,
) -> Dict[str, Any]:
    """Analyze git commit churn over the past `days` days and identify rework hotspots."""
    abs_repo = os.path.abspath(repo_path)
    if not is_git_repo(abs_repo):
        return {
            "is_git_repo": False,
            "repo_path": abs_repo,
            "days": days,
            "total_commits": 0,
            "hotspots": [],
            "all_files_count": 0,
            "error": t(
                "hygiene.churn_analyzer.not_git_repo",
                "Target directory is not a Git repository; cannot compute churn hotspots.",
            ),
        }

    try:
        res = run_git(
            abs_repo,
            [
                "log",
                f"--since={days} days ago",
                "--no-merges",
                "--numstat",
                "--format=__COMMIT__%H",
            ],
        )
    except OSError as exc:
        return fail_open(
            "churn_analyzer.git_log",
            exc,
            default={
                "is_git_repo": True,
                "repo_path": abs_repo,
                "days": days,
                "total_commits": 0,
                "hotspots": [],
                "all_files_count": 0,
            },
        )

    if res.returncode != 0:
        return {
            "is_git_repo": True,
            "repo_path": abs_repo,
            "days": days,
            "total_commits": 0,
            "hotspots": [],
            "all_files_count": 0,
        }

    total_commits = 0
    file_stats: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"commits": 0, "added": 0, "deleted": 0}
    )
    seen_in_commit: set = set()

    for line in res.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("__COMMIT__"):
            total_commits += 1
            seen_in_commit = set()
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        added = int(parts[0]) if parts[0].isdigit() else 0
        deleted = int(parts[1]) if parts[1].isdigit() else 0
        fpath = parts[2].strip()
        if not fpath:
            continue
        st = file_stats[fpath]
        if fpath not in seen_in_commit:
            st["commits"] += 1
            seen_in_commit.add(fpath)
        st["added"] += added
        st["deleted"] += deleted

    hotspots: List[Dict[str, Any]] = []
    for fpath, st in file_stats.items():
        commits = st["commits"]
        added = st["added"]
        deleted = st["deleted"]
        total_churn = added + deleted
        rework_ratio = round(deleted / max(1, added), 2)
        is_hotspot = commits >= min_commits and (rework_ratio >= 0.35 or total_churn >= 80)
        if is_hotspot:
            hotspots.append(
                {
                    "file": fpath,
                    "commits": commits,
                    "added": added,
                    "deleted": deleted,
                    "total_churn": total_churn,
                    "rework_ratio": rework_ratio,
                }
            )

    hotspots.sort(key=lambda x: (-x["commits"], -x["total_churn"], x["file"]))
    return {
        "is_git_repo": True,
        "repo_path": abs_repo,
        "days": days,
        "min_commits": min_commits,
        "total_commits": total_commits,
        "all_files_count": len(file_stats),
        "hotspots": hotspots[:top_n],
    }

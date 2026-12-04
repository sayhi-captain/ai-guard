# -*- coding: utf-8 -*-
"""Structured audit log analytics, rule health matrix, lesson promotion, and safe log archiving."""

from collections import Counter, defaultdict
import datetime
import json
import os
import re
import shutil
from typing import Any, Dict, List, Optional, Tuple

from guard_lib import BASE_DIR, VERSION
from guard_lib.core.audit import MAX_LOG_SIZE_BYTES, classify_audit_source, get_audit_dir
from guard_lib.core.i18n import t
from guard_lib.core.safe_mode import fail_open
from guard_lib.packs import get_frozen_rules, get_rule_catalog, get_rule_pack_map, get_unsuppressible_rules

WARN_LOG_SIZE_BYTES = 5 * 1024 * 1024  # 5MB warning threshold


def parse_since(since_str: str) -> Optional[datetime.datetime]:
    """Parse --since argument (supports 30m, 24h, 7d, 2w, YYYY-MM-DD, YYYY-MM-DD HH:MM:SS)."""
    if not since_str:
        return None
    s = since_str.strip().lower()
    if s == "all":
        return None
    now = datetime.datetime.now()

    m = re.match(r"^(\d+)([mhdw])$", s)
    if m:
        val = int(m.group(1))
        unit = m.group(2)
        if unit == "m":
            return now - datetime.timedelta(minutes=val)
        if unit == "h":
            return now - datetime.timedelta(hours=val)
        if unit == "d":
            return now - datetime.timedelta(days=val)
        if unit == "w":
            return now - datetime.timedelta(weeks=val)

    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.datetime.strptime(since_str.strip(), fmt)
        except ValueError:
            pass

    raise ValueError(
        f"Invalid --since format '{since_str}'. Supported: 30m, 24h, 7d, 2w, YYYY-MM-DD"
    )


def load_jsonl(
    file_path: str, since_cutoff: Optional[datetime.datetime] = None
) -> List[Dict[str, Any]]:
    """Load JSONL records with optional timestamp cutoff filtering."""
    if not os.path.isfile(file_path):
        return []
    records: List[Dict[str, Any]] = []
    with open(file_path, "r", encoding="utf-8", errors="ignore") as fp:
        for line in fp:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                if not isinstance(record, dict):
                    continue
                if since_cutoff:
                    ts_str = record.get("timestamp")
                    if ts_str:
                        rec_dt = datetime.datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
                        if rec_dt < since_cutoff:
                            continue
                records.append(record)
            except (ValueError, TypeError) as exc:
                fail_open(f"audit_analytics.load_jsonl:{os.path.basename(file_path)}", exc)
    return records


def resolve_record_source(record: Dict[str, Any]) -> str:
    """Resolve record source ('real' | 'adhoc' | 'test'), inferring from legacy temp repo paths."""
    src = str(record.get("source", "") or "").strip().lower()
    if src in ("real", "adhoc", "test"):
        return src
    rp = str(record.get("repo_path", "") or "")
    fp = str(record.get("file_path", "") or "")
    return classify_audit_source(rp, fp)


def _matches_source(record: Dict[str, Any], include_test: bool) -> bool:
    if include_test:
        return True
    return resolve_record_source(record) != "test"


def compute_hook_latency_stats(agent_hooks: List[Dict[str, Any]], budget_ms: float = 1000.0) -> Dict[str, Any]:
    """Compute PostToolUse / overall Hook p50/p95 latency statistics (F3)."""
    all_ms = sorted(
        float(r["duration_ms"])
        for r in agent_hooks
        if isinstance(r.get("duration_ms"), (int, float))
    )
    post_ms = sorted(
        float(r["duration_ms"])
        for r in agent_hooks
        if r.get("hook_event") == "post-tool-use" and isinstance(r.get("duration_ms"), (int, float))
    )

    def _pct(vals: List[float], p: float) -> float:
        if not vals:
            return 0.0
        import math

        idx = min(len(vals) - 1, max(0, math.ceil(len(vals) * p) - 1))
        return round(vals[idx], 1)

    post_p95 = _pct(post_ms, 0.95)
    return {
        "samples": len(all_ms),
        "p50_ms": _pct(all_ms, 0.50),
        "p95_ms": _pct(all_ms, 0.95),
        "post_tool_samples": len(post_ms),
        "post_tool_p95_ms": post_p95,
        "budget_ms": budget_ms,
        "budget_exceeded": bool(post_ms and post_p95 > budget_ms),
    }


def is_release_branch(branch: Optional[str]) -> bool:
    """Return True if branch name represents a release merge/packaging branch."""
    if not branch:
        return False
    return branch.startswith("release/") or branch.startswith("release-")


def resolve_record_pack(record: Dict[str, Any], rule_pack_map: Dict[str, str]) -> str:
    """Resolve pack ('core'/'java'/'team'/'unknown') with legacy JSONL fallback."""
    rid = str(record.get("rule_id", "") or "")
    if rid and rid in rule_pack_map:
        return rule_pack_map[rid]
    pack = record.get("pack")
    if pack in ("core", "java", "team"):
        return str(pack)
    if pack == "common":
        return "core"
    return "unknown"


def classify_bypass_kind(reason: Optional[str]) -> str:
    """Classify bypass_reason into structured categories."""
    r = (reason or "").strip()
    if r.startswith("INLINE_SUPPRESSION"):
        return "INLINE_SUPPRESSION"
    if r == "GIT_NO_VERIFY":
        return "GIT_NO_VERIFY"
    if r.startswith("SKIP_GUARD"):
        return "SKIP_GUARD"
    return "OTHER"


def _is_release_noise(record: Dict[str, Any]) -> bool:
    return record.get("bypass_reason") == "GIT_NO_VERIFY" and is_release_branch(
        record.get("branch")
    )


def _pack_filter_matches(value: str, pack_filter: str) -> bool:
    if pack_filter == "common":
        return value in ("core", "java", "common")
    return value == pack_filter


def _matches_pack(
    record: Dict[str, Any], pack_filter: Optional[str], rule_pack_map: Dict[str, str]
) -> bool:
    if not pack_filter or pack_filter == "all":
        return True
    if "rule_id" in record and record.get("rule_id"):
        return _pack_filter_matches(resolve_record_pack(record, rule_pack_map), pack_filter)
    if "scope" in record:
        return _pack_filter_matches(str(record.get("scope") or ""), pack_filter)
    rule_ids = record.get("rule_ids")
    if isinstance(rule_ids, list) and rule_ids:
        return any(_pack_filter_matches(rule_pack_map.get(rid, "unknown"), pack_filter) for rid in rule_ids)
    return True


def _matches_repo(record: Dict[str, Any], repo_filter: Optional[str]) -> bool:
    if not repo_filter:
        return True
    return os.path.abspath(record.get("repo_path", "") or "") == os.path.abspath(repo_filter)


def compute_repeated_clusters(
    interceptions: List[Dict[str, Any]],
    bypasses: List[Dict[str, Any]],
    lessons: List[Dict[str, Any]],
    rule_pack_map: Dict[str, str],
) -> Dict[str, Any]:
    """Aggregate repeated pitfalls (>= 2 occurrences) across automated scans and manual lessons."""
    rule_events = interceptions + bypasses
    rule_counts: Counter = Counter(r.get("rule_id", "UNKNOWN") for r in rule_events)
    rule_repos: Dict[str, set] = defaultdict(set)
    for r in rule_events:
        rid = r.get("rule_id", "UNKNOWN")
        repo = os.path.basename(r.get("repo_path", "") or "")
        if repo:
            rule_repos[rid].add(repo)

    repeated_rules = []
    for rid, cnt in rule_counts.most_common():
        if cnt >= 2:
            repeated_rules.append(
                {
                    "rule_id": rid,
                    "pack": rule_pack_map.get(rid, "unknown"),
                    "count": cnt,
                    "repos": sorted(rule_repos[rid]),
                }
            )

    lesson_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for ls in lessons:
        if ls.get("status", "active") == "superseded":
            continue
        tag = ls.get("tag", "UNTAGGED")
        lesson_groups[tag].append(ls)

    repeated_lessons = []
    for tag, items in sorted(lesson_groups.items(), key=lambda kv: -len(kv[1])):
        if len(items) >= 2:
            repeated_lessons.append(
                {
                    "tag": tag,
                    "scope": items[-1].get("scope", "team"),
                    "count": len(items),
                    "latest_summary": items[-1].get("summary", ""),
                    "summaries": [i.get("summary", "") for i in items],
                }
            )

    return {
        "repeated_rules": repeated_rules,
        "repeated_lessons": repeated_lessons,
    }


def get_audit_log_stats(audit_dir: Optional[str] = None) -> Dict[str, Any]:
    """Return size and archive metadata for audit JSONL files."""
    target_dir = audit_dir or get_audit_dir()
    files: List[Dict[str, Any]] = []
    large_logs: List[str] = []

    for filename, label in [
        ("interceptions.jsonl", t("core.audit.log_label_interceptions", "Interceptions")),
        ("bypasses.jsonl", t("core.audit.log_label_bypasses", "Bypasses / Suppressions")),
        ("lessons.jsonl", t("core.audit.log_label_lessons", "Manual Lessons")),
        ("agent_hooks.jsonl", t("core.audit.log_label_agent_hooks", "Agent Edit Hooks")),
    ]:
        full = os.path.join(target_dir, filename)
        exists = os.path.isfile(full)
        size = os.path.getsize(full) if exists else 0
        line_count = 0
        if exists and size > 0:
            try:
                with open(full, "r", encoding="utf-8", errors="ignore") as fp:
                    line_count = sum(1 for ln in fp if ln.strip())
            except Exception:
                line_count = 0
        warn_pct = round(min(100.0, (size / WARN_LOG_SIZE_BYTES) * 100.0), 1)
        rotate_pct = round(min(100.0, (size / MAX_LOG_SIZE_BYTES) * 100.0), 1)
        is_warn = size >= WARN_LOG_SIZE_BYTES
        if is_warn:
            large_logs.append(f"{filename} ({size / (1024 * 1024):.1f} MB)")
        files.append(
            {
                "name": filename,
                "label": label,
                "path": full,
                "exists": exists,
                "size_bytes": size,
                "line_count": line_count,
                "warn_threshold_bytes": WARN_LOG_SIZE_BYTES,
                "rotate_threshold_bytes": MAX_LOG_SIZE_BYTES,
                "warn_pct": warn_pct,
                "rotate_pct": rotate_pct,
                "needs_archive": is_warn,
            }
        )

    archive_dir = os.path.join(target_dir, "archive")
    archives: List[Dict[str, Any]] = []
    if os.path.isdir(archive_dir):
        for fn in sorted(os.listdir(archive_dir), reverse=True):
            if fn.startswith(".") or not fn.endswith(".jsonl"):
                continue
            full = os.path.join(archive_dir, fn)
            if not os.path.isfile(full):
                continue
            st = os.stat(full)
            archives.append(
                {
                    "name": fn,
                    "size_bytes": st.st_size,
                    "modified": datetime.datetime.fromtimestamp(st.st_mtime).strftime(
                        "%Y-%m-%d %H:%M:%S"
                    ),
                }
            )

    return {
        "audit_dir": target_dir,
        "files": files,
        "large_logs": large_logs,
        "archives": archives[:30],
    }


def _collect_discovered_repos(
    interceptions: List[Dict[str, Any]],
    bypasses: List[Dict[str, Any]],
    lessons: List[Dict[str, Any]],
    agent_hooks: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    counts: Counter = Counter()
    last_ts: Dict[str, str] = {}
    for rec in interceptions + bypasses + lessons + agent_hooks:
        rp = rec.get("repo_path")
        if not rp or not isinstance(rp, str):
            continue
        norm = os.path.abspath(rp)
        counts[norm] += 1
        ts = str(rec.get("timestamp", "") or "")
        if ts > last_ts.get(norm, ""):
            last_ts[norm] = ts

    repos = []
    for rp, cnt in counts.most_common():
        repos.append(
            {
                "repo_path": rp,
                "name": os.path.basename(rp) or rp,
                "exists": os.path.isdir(rp),
                "event_count": cnt,
                "last_seen": last_ts.get(rp, ""),
            }
        )
    return repos


def analyze_audit(
    since_str: Optional[str] = None,
    repo_filter: Optional[str] = None,
    pack_filter: Optional[str] = None,
    hide_release_noise: bool = False,
    audit_dir: Optional[str] = None,
    include_test: bool = False,
) -> Dict[str, Any]:
    """Build structured audit analytics payload for both CLI and UI."""
    target_dir = audit_dir or get_audit_dir()
    since_cutoff = parse_since(since_str) if since_str else None

    raw_interceptions = load_jsonl(os.path.join(target_dir, "interceptions.jsonl"), since_cutoff=since_cutoff)
    raw_bypasses = load_jsonl(os.path.join(target_dir, "bypasses.jsonl"), since_cutoff=since_cutoff)
    raw_lessons = load_jsonl(os.path.join(target_dir, "lessons.jsonl"), since_cutoff=since_cutoff)
    raw_agent_hooks = load_jsonl(os.path.join(target_dir, "agent_hooks.jsonl"), since_cutoff=since_cutoff)

    filtered_test_count = 0
    if not include_test:
        for grp in (raw_interceptions, raw_bypasses, raw_lessons, raw_agent_hooks):
            filtered_test_count += sum(1 for r in grp if not _matches_source(r, include_test=False))

    scoped_interceptions = [r for r in raw_interceptions if _matches_source(r, include_test)]
    scoped_bypasses = [r for r in raw_bypasses if _matches_source(r, include_test)]
    scoped_lessons = [r for r in raw_lessons if _matches_source(r, include_test)]
    scoped_agent_hooks = [r for r in raw_agent_hooks if _matches_source(r, include_test)]

    discovered_repos = _collect_discovered_repos(
        scoped_interceptions, scoped_bypasses, scoped_lessons, scoped_agent_hooks
    )

    rule_pack_map = get_rule_pack_map()
    frozen_rules = get_frozen_rules()
    unsuppressible_rules = get_unsuppressible_rules()
    catalog_by_id = {c["id"]: c for c in get_rule_catalog()}

    interceptions = [
        r
        for r in scoped_interceptions
        if _matches_repo(r, repo_filter) and _matches_pack(r, pack_filter, rule_pack_map)
    ]
    bypasses_all = [
        r
        for r in scoped_bypasses
        if _matches_repo(r, repo_filter) and _matches_pack(r, pack_filter, rule_pack_map)
    ]
    lessons = [
        r
        for r in scoped_lessons
        if _matches_repo(r, repo_filter) and _matches_pack(r, pack_filter, rule_pack_map)
    ]
    agent_hooks = [
        r
        for r in scoped_agent_hooks
        if _matches_repo(r, repo_filter) and _matches_pack(r, pack_filter, rule_pack_map)
    ]

    release_no_verify = [b for b in bypasses_all if _is_release_noise(b)]
    dev_bypasses = [b for b in bypasses_all if not _is_release_noise(b)]
    effective_bypasses = dev_bypasses if hide_release_noise else bypasses_all

    rule_intercept_count = Counter(r.get("rule_id", "UNKNOWN") for r in interceptions)
    dev_bypass_count = Counter(r.get("rule_id", "UNKNOWN") for r in dev_bypasses)
    release_bypass_count = Counter(r.get("rule_id", "UNKNOWN") for r in release_no_verify)

    last_seen_map: Dict[str, str] = {}
    for rec in interceptions + bypasses_all:
        rid = rec.get("rule_id", "UNKNOWN")
        ts = str(rec.get("timestamp", "") or "")
        if ts > last_seen_map.get(rid, ""):
            last_seen_map[rid] = ts

    all_rule_ids = sorted(
        set(rule_intercept_count.keys())
        | set(dev_bypass_count.keys())
        | (set() if hide_release_noise else set(release_bypass_count.keys()))
    )

    rule_matrix: List[Dict[str, Any]] = []
    frozen_bypass_alerts: List[Dict[str, Any]] = []
    overly_strict_candidates: List[Dict[str, Any]] = []

    status_priority = {
        "frozen_bypass": 0,
        "overly_strict": 1,
        "occasional_bypass": 2,
        "healthy": 3,
        "release_only": 4,
    }

    for rule_id in all_rule_ids:
        ic = rule_intercept_count.get(rule_id, 0)
        dev_bc = dev_bypass_count.get(rule_id, 0)
        rel_bc = 0 if hide_release_noise else release_bypass_count.get(rule_id, 0)
        pack_name = rule_pack_map.get(rule_id, "unknown")
        total = ic + dev_bc
        ratio = round((dev_bc / total * 100.0), 1) if total > 0 else 0.0
        is_frozen = rule_id in frozen_rules
        is_unsup = rule_id in unsuppressible_rules

        status_code = "healthy"
        status_label = t("core.audit.status_healthy", "Healthy")
        if dev_bc > 0:
            if is_frozen:
                status_code = "frozen_bypass"
                status_label = t("core.audit.status_frozen_bypass", "⚠️ Core redline bypassed")
                frozen_bypass_alerts.append(
                    {"rule_id": rule_id, "pack": pack_name, "count": dev_bc}
                )
            elif ratio >= 30.0:
                status_code = "overly_strict"
                status_label = t(
                    "core.audit.status_overly_strict", "🚨 Potentially overly strict / high FP"
                )
                overly_strict_candidates.append(
                    {"rule_id": rule_id, "pack": pack_name, "count": dev_bc, "ratio": ratio}
                )
            else:
                status_code = "occasional_bypass"
                status_label = t("core.audit.status_occasional_bypass", "⚡ Occasional bypass")
        elif rel_bc > 0 and ic == 0:
            status_code = "release_only"
            status_label = t("core.audit.status_release_only", "ℹ️ Release merge only")

        cat_entry = catalog_by_id.get(rule_id, {})
        rule_matrix.append(
            {
                "rule_id": rule_id,
                "pack": pack_name,
                "stage": cat_entry.get("stage", "frozen" if is_frozen else "warn"),
                "owner": cat_entry.get("owner", pack_name),
                "intercepts": ic,
                "dev_bypasses": dev_bc,
                "release_bypasses": rel_bc,
                "dev_bypass_rate": ratio,
                "is_frozen": is_frozen,
                "is_unsuppressible": is_unsup,
                "status_code": status_code,
                "status_label": status_label,
                "last_seen": last_seen_map.get(rule_id, ""),
            }
        )

    rule_matrix.sort(
        key=lambda x: (
            status_priority.get(x["status_code"], 9),
            -(x["intercepts"] + x["dev_bypasses"]),
            x["rule_id"],
        )
    )

    # Daily timeline buckets
    daily: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {
            "interceptions": 0,
            "dev_bypasses": 0,
            "release_bypasses": 0,
            "agent_hooks": 0,
        }
    )
    for rec in interceptions:
        day = str(rec.get("timestamp", ""))[:10]
        if len(day) == 10:
            daily[day]["interceptions"] += 1
    for rec in dev_bypasses:
        day = str(rec.get("timestamp", ""))[:10]
        if len(day) == 10:
            daily[day]["dev_bypasses"] += 1
    if not hide_release_noise:
        for rec in release_no_verify:
            day = str(rec.get("timestamp", ""))[:10]
            if len(day) == 10:
                daily[day]["release_bypasses"] += 1
    for rec in agent_hooks:
        day = str(rec.get("timestamp", ""))[:10]
        if len(day) == 10:
            daily[day]["agent_hooks"] += 1

    timeline = [{"date": d, **daily[d]} for d in sorted(daily.keys())]

    # Agent hook summary
    client_counts: Counter = Counter(r.get("client", "unknown") for r in agent_hooks)
    event_counts: Counter = Counter(r.get("hook_event", "unknown") for r in agent_hooks)
    agent_denies = sum(1 for r in agent_hooks if r.get("decision") == "deny")
    agent_warns = sum(1 for r in agent_hooks if r.get("decision") != "deny")
    agent_hooks_summary = {
        "total": len(agent_hooks),
        "denies": agent_denies,
        "warns": agent_warns,
        "by_client": dict(client_counts),
        "by_event": dict(event_counts),
        "latency": compute_hook_latency_stats(agent_hooks),
    }

    clusters = compute_repeated_clusters(interceptions, effective_bypasses, lessons, rule_pack_map)

    intercept_errors = sum(1 for r in interceptions if r.get("severity") == "ERROR")
    intercept_warns = len(interceptions) - intercept_errors
    total_dev_events = len(interceptions) + len(dev_bypasses)
    overall_dev_bypass_rate = (
        round((len(dev_bypasses) / total_dev_events) * 100.0, 1) if total_dev_events > 0 else 0.0
    )

    return {
        "version": VERSION,
        "since": since_str,
        "cutoff": since_cutoff.strftime("%Y-%m-%d %H:%M:%S") if since_cutoff else None,
        "filters": {
            "repo": repo_filter or "",
            "pack": pack_filter or "all",
            "hide_release_noise": hide_release_noise,
            "include_test": include_test,
        },
        "repos": discovered_repos,
        "summary": {
            "interceptions_total": len(interceptions),
            "interceptions_error": intercept_errors,
            "interceptions_warn": intercept_warns,
            "bypasses_total": len(bypasses_all),
            "bypasses_dev": len(dev_bypasses),
            "bypasses_release_noise": len(release_no_verify),
            "dev_bypass_rate": overall_dev_bypass_rate,
            "lessons_total": len(lessons),
            "agent_hooks_total": len(agent_hooks),
            "filtered_test_count": filtered_test_count,
            "frozen_bypass_count": sum(item["count"] for item in frozen_bypass_alerts),
            "overly_strict_count": len(overly_strict_candidates),
            "pending_clusters_count": len(clusters["repeated_rules"]) + len(clusters["repeated_lessons"]),
        },
        "rule_matrix": rule_matrix,
        "frozen_bypass_alerts": frozen_bypass_alerts,
        "overly_strict_candidates": overly_strict_candidates,
        "repeated_clusters": clusters,
        "timeline": timeline,
        "agent_hooks_summary": agent_hooks_summary,
        "lessons": list(reversed(lessons)),
        "log_files": get_audit_log_stats(target_dir),
    }


def query_audit_events(
    event_group: str = "interceptions",
    since_str: Optional[str] = None,
    repo_filter: Optional[str] = None,
    pack_filter: Optional[str] = None,
    rule_id: Optional[str] = None,
    hide_release_noise: bool = True,
    query: Optional[str] = None,
    limit: int = 100,
    audit_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Query filtered, normalized audit events sorted newest-first."""
    if event_group not in ("interceptions", "bypasses", "agent_hooks"):
        raise ValueError(f"Unsupported event_group '{event_group}'")

    target_dir = audit_dir or get_audit_dir()
    since_cutoff = parse_since(since_str) if since_str else None
    rule_pack_map = get_rule_pack_map()
    capped_limit = max(1, min(int(limit or 100), 500))
    q_lower = (query or "").strip().lower()

    raw_items = load_jsonl(os.path.join(target_dir, f"{event_group}.jsonl"), since_cutoff=since_cutoff)
    filtered: List[Dict[str, Any]] = []

    for rec in reversed(raw_items):
        if not _matches_repo(rec, repo_filter):
            continue
        if not _matches_pack(rec, pack_filter, rule_pack_map):
            continue

        release_noise = _is_release_noise(rec) if event_group == "bypasses" else False
        if hide_release_noise and release_noise:
            continue

        if rule_id:
            if event_group == "agent_hooks":
                if rule_id not in (rec.get("rule_ids") or []):
                    continue
            elif rec.get("rule_id") != rule_id:
                continue

        if q_lower:
            haystack = " ".join(
                str(rec.get(k, "") or "")
                for k in (
                    "rule_id",
                    "file_path",
                    "target",
                    "branch",
                    "line_content",
                    "message",
                    "reason",
                    "bypass_reason",
                    "commit_user",
                    "client",
                )
            ).lower()
            if q_lower not in haystack and not any(
                q_lower in str(rid).lower() for rid in (rec.get("rule_ids") or [])
            ):
                continue

        item = dict(rec)
        if event_group == "agent_hooks":
            rids = item.get("rule_ids") or []
            item["pack"] = (
                rule_pack_map.get(rids[0], "unknown") if rids else "core"
            )
        else:
            item["pack"] = resolve_record_pack(item, rule_pack_map)
        if event_group == "bypasses":
            item["is_release_noise"] = release_noise
            item["bypass_kind"] = classify_bypass_kind(item.get("bypass_reason"))
        filtered.append(item)

    return {
        "event_group": event_group,
        "total": len(filtered),
        "items": filtered[:capped_limit],
    }


def build_promote_lesson(
    tag: str, audit_dir: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """Build Markdown + Python rule skeleton promotion artifacts for a lesson tag."""
    target_dir = audit_dir or get_audit_dir()
    lesson_log = os.path.join(target_dir, "lessons.jsonl")
    lessons = load_jsonl(lesson_log)
    matched = [ls for ls in lessons if ls.get("tag") == tag]
    if not matched:
        return None

    latest = matched[-1]
    scope = latest.get("scope", "team")
    if scope in ("core", "common"):
        target_pack_dir = "guard_lib/packs/core"
        target_rule_doc = "rules/core/WORKFLOW-GOVERNANCE.md"
    elif scope == "java":
        target_pack_dir = "guard_lib/packs/languages/java"
        target_rule_doc = "rules/languages/java/JAVA8-LEGACY-GUIDE.md"
    else:
        target_pack_dir = "guard_lib/packs/team"
        target_rule_doc = "rules/team/INDATA-LESSONS-GUIDE.md"
    rule_id_slug = re.sub(r"[^A-Z0-9]+", "-", tag.upper()).strip("-") or "CUSTOM"
    rule_id = f"LESSON-CUSTOM-{rule_id_slug}"
    summaries = [m.get("summary", "") for m in matched if m.get("summary")]

    md_lines = [f"- **{tag} (`{rule_id}`)**: {latest.get('summary', '')}"]
    if len(summaries) > 1:
        md_lines.append(
            t(
                "core.audit.promote_history",
                "  - Recurrence history ({count} times): {summaries}",
                count=len(summaries),
                summaries=" | ".join(summaries[-3:]),
            )
        )
    markdown_snippet = "\n".join(md_lines)

    escaped_summary = latest.get("summary", "").replace('"', '\\"')
    python_snippet = "\n".join(
        [
            "{",
            f'    "id": "{rule_id}",',
            f'    "name": "{tag} guard rule",',
            '    "severity": "WARN",  # Upgrade to "ERROR" after verifying stability',
            '    "file_types": [".java"],',
            '    "patterns": [',
            f'        (r"<replace-with-precise-regex>", "[Auto-promoted rule] {escaped_summary}"),',
            "    ],",
            '    "fix": "Fix per engineering guidelines and add positive/negative tests in tests/run-tests.sh.",',
            "},",
        ]
    )

    local_pack_json = json.dumps(
        {
            "name": rule_id_slug.lower(),
            "description": f"Repository local rule: {tag}",
            "rules": [
                {
                    "id": rule_id,
                    "name": f"{tag} guard rule",
                    "severity": "WARN",
                    "strict_upgrade": False,
                    "file_types": [".java"],
                    "patterns": [["<replace-with-precise-regex>", f"[Auto-promoted rule] {latest.get('summary', '')}"]],
                    "fix": "Fix per engineering guidelines and add repository test coverage.",
                    "stage": "experimental",
                }
            ],
        },
        indent=2,
        ensure_ascii=False,
    )

    full_lines = [
        t(
            "core.audit.promote_title",
            "# 🚀 Rule Promotion Template: `{tag}` ({count} occurrences, scope={scope})",
            tag=tag,
            count=len(matched),
            scope=scope,
        ),
        "",
        t(
            "core.audit.promote_step1",
            "## 1. Add to engineering rules (`AGENTS.md` / `{doc}` / `rules/core/REVIEW-CHECKLIST.md`)",
            doc=target_rule_doc,
        ),
        "```markdown",
        markdown_snippet,
        "```",
        "",
        t(
            "core.audit.promote_step2",
            "## 2. Recommended: Add as repository local rule pack (`.ai-guard/packs/{slug}.json`, no core changes needed)",
            slug=rule_id_slug.lower(),
        ),
        "```json",
        local_pack_json,
        "```",
        "",
        t(
            "core.audit.promote_step3",
            "## 3. Or promote into global static rule pack (`{pack_dir}/`)",
            pack_dir=target_pack_dir,
        ),
        "```python",
        python_snippet,
        "```",
    ]

    return {
        "tag": tag,
        "count": len(matched),
        "scope": scope,
        "rule_id": rule_id,
        "target_pack_dir": target_pack_dir,
        "target_rule_doc": target_rule_doc,
        "latest_summary": latest.get("summary", ""),
        "summaries": summaries,
        "markdown_snippet": markdown_snippet,
        "python_snippet": python_snippet,
        "local_pack_json": local_pack_json,
        "full_markdown": "\n".join(full_lines),
    }


def evaluate_lesson_staleness(
    lessons: List[Dict[str, Any]],
    repo_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Enrich lesson records with `effective_status` (`active` | `needs_review` | `superseded`)
    by checking whether files declared in `applies_to` changed in git after the recorded `commit`.
    """
    from guard_lib.core.git_utils import is_git_repo, run_git
    from guard_lib.hygiene.critical_paths import glob_match_path

    diff_cache: Dict[Tuple[str, str], List[str]] = {}
    enriched: List[Dict[str, Any]] = []

    for ls in lessons:
        item = dict(ls)
        base_status = str(item.get("status") or "active")
        item["status"] = base_status
        item["effective_status"] = base_status
        item["stale_changed_files"] = []

        applies = [str(p).strip() for p in (item.get("applies_to") or []) if str(p).strip()]
        commit = str(item.get("commit") or "").strip()
        target_repo = os.path.abspath(repo_path) if repo_path else str(item.get("repo_path") or "").strip()

        if base_status == "active" and applies and commit and target_repo and os.path.isdir(target_repo):
            cache_key = (target_repo, commit)
            if cache_key not in diff_cache:
                if is_git_repo(target_repo):
                    r = run_git(target_repo, ["diff", "--name-only", f"{commit}..HEAD"])
                    diff_cache[cache_key] = (
                        [ln.strip().replace("\\", "/") for ln in r.stdout.splitlines() if ln.strip()]
                        if r.returncode == 0
                        else []
                    )
                else:
                    diff_cache[cache_key] = []
            changed_since = diff_cache[cache_key]
            matched_files = [
                f for f in changed_since if any(glob_match_path(f, pat) for pat in applies)
            ]
            if matched_files:
                item["effective_status"] = "needs_review"
                item["stale_changed_files"] = matched_files[:10]
                item["stale_reason"] = t(
                    "core.audit.lesson_stale_reason",
                    "Related source files changed since `{commit}` ({files}); verify whether this lesson still applies",
                    commit=commit[:8],
                    files=", ".join(matched_files[:3]),
                )
        enriched.append(item)
    return enriched


def search_lessons(
    query: str = "",
    file_path: str = "",
    include_superseded: bool = False,
    audit_dir: Optional[str] = None,
    repo_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    On-demand progressive lesson retrieval ranked by status & relevance:
    `active` > `needs_review` > `superseded` (superseded excluded by default).
    """
    from guard_lib.hygiene.critical_paths import glob_match_path

    target_dir = audit_dir or get_audit_dir()
    raw = load_jsonl(os.path.join(target_dir, "lessons.jsonl"))
    lessons = evaluate_lesson_staleness(raw, repo_path=repo_path)

    terms = [t.lower() for t in re.split(r"[\s,]+", (query or "").strip()) if t]
    norm_file = (file_path or "").strip().replace("\\", "/").lstrip("./")

    status_rank = {"active": 0, "needs_review": 1, "superseded": 2}
    scored: List[Tuple[int, int, str, Dict[str, Any]]] = []

    for item in lessons:
        eff = item.get("effective_status", "active")
        if eff == "superseded" and not include_superseded:
            continue

        applies = [str(p).strip() for p in (item.get("applies_to") or []) if str(p).strip()]
        file_hit = False
        if norm_file:
            file_hit = any(glob_match_path(norm_file, pat) for pat in applies)
            if not file_hit and not terms:
                continue

        haystack = " ".join(
            [
                str(item.get("id") or ""),
                str(item.get("tag") or ""),
                str(item.get("summary") or ""),
                str(item.get("scope") or ""),
                " ".join(applies),
            ]
        ).lower()

        term_hits = sum(1 for t in terms if t in haystack)
        if terms and term_hits == 0 and not file_hit:
            continue

        score = term_hits * 10 + (15 if file_hit else 0)
        scored.append(
            (
                status_rank.get(eff, 1),
                -score,
                str(item.get("timestamp") or ""),
                item,
            )
        )

    scored.sort(key=lambda tup: (tup[0], tup[1], tup[2]))
    return [tup[3] for tup in scored]


def compute_review_convergence_stats(review_runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute Review cycles-to-pass statistics from review_runs.jsonl."""
    total_runs = len(review_runs)
    converged_rounds = [
        int(r.get("round", 1))
        for r in review_runs
        if r.get("converged") is True and isinstance(r.get("round"), int)
    ]
    all_rounds = [int(r.get("round", 1)) for r in review_runs if isinstance(r.get("round"), int)]
    over_limit = sum(1 for r in review_runs if int(r.get("round", 0) or 0) >= 3 and not r.get("converged"))
    avg_cycles = round(sum(converged_rounds) / len(converged_rounds), 2) if converged_rounds else 0.0
    max_round = max(all_rounds) if all_rounds else 0
    return {
        "total_runs": total_runs,
        "converged_cycles": len(converged_rounds),
        "avg_cycles_to_pass": avg_cycles,
        "max_round": max_round,
        "over_limit_runs": over_limit,
    }


def compute_feedback_noise_stats(feedbacks: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Summarize human disposition distribution (fixed/rejected/intentional/ignored) by rule."""
    counts: Counter = Counter()
    by_rule: Dict[str, Counter] = defaultdict(Counter)
    for rec in feedbacks:
        disp = str(rec.get("disposition") or "").strip().lower()
        rid = str(rec.get("rule_id") or "").strip() or "UNKNOWN"
        if not disp:
            continue
        counts[disp] += 1
        by_rule[rid][disp] += 1

    total = sum(counts.values())
    noise_cnt = counts.get("rejected", 0) + counts.get("ignored", 0)
    noise_rate = round(noise_cnt / total * 100.0, 1) if total else 0.0
    rule_rows = []
    for rid, c in sorted(by_rule.items()):
        rtot = sum(c.values())
        rnoise = c.get("rejected", 0) + c.get("ignored", 0)
        rule_rows.append(
            {
                "rule_id": rid,
                "total": rtot,
                "fixed": c.get("fixed", 0),
                "rejected": c.get("rejected", 0),
                "intentional": c.get("intentional", 0),
                "ignored": c.get("ignored", 0),
                "noise_rate_pct": round(rnoise / rtot * 100.0, 1) if rtot else 0.0,
            }
        )
    rule_rows.sort(key=lambda x: (-x["noise_rate_pct"], -x["total"], x["rule_id"]))
    return {
        "total": total,
        "counts": dict(counts),
        "noise_rate_pct": noise_rate,
        "by_rule": rule_rows,
    }


def archive_audit_logs(audit_dir: Optional[str] = None) -> List[str]:
    """Safely archive non-empty audit JSONL logs into audit/archive/ and remove empty ones."""
    target_dir = audit_dir or get_audit_dir()
    archive_dir = os.path.join(target_dir, "archive")
    os.makedirs(archive_dir, exist_ok=True)
    timestamp_suffix = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    archived_files: List[str] = []

    for prefix in ("interceptions", "bypasses", "lessons", "agent_hooks", "review_runs", "review_feedback"):
        log_path = os.path.join(target_dir, f"{prefix}.jsonl")
        if os.path.exists(log_path) and os.path.getsize(log_path) > 0:
            dest_path = os.path.join(archive_dir, f"{prefix}_{timestamp_suffix}.jsonl")
            shutil.move(log_path, dest_path)
            archived_files.append(dest_path)
        elif os.path.exists(log_path):
            os.remove(log_path)

    return archived_files


def generate_markdown_report(
    since_cutoff: Optional[datetime.datetime] = None,
    since_str: Optional[str] = None,
    audit_dir: Optional[str] = None,
    include_test: bool = False,
) -> str:
    """Generate the classic Markdown health & audit report for guard-audit CLI."""
    target_dir = audit_dir or get_audit_dir()
    intercept_log = os.path.join(target_dir, "interceptions.jsonl")
    bypass_log = os.path.join(target_dir, "bypasses.jsonl")
    lesson_log = os.path.join(target_dir, "lessons.jsonl")

    raw_interceptions = load_jsonl(intercept_log, since_cutoff=since_cutoff)
    raw_bypasses = load_jsonl(bypass_log, since_cutoff=since_cutoff)
    raw_lessons = load_jsonl(lesson_log, since_cutoff=since_cutoff)

    filtered_test = 0
    if not include_test:
        for grp in (raw_interceptions, raw_bypasses, raw_lessons):
            filtered_test += sum(1 for r in grp if not _matches_source(r, include_test=False))

    interceptions = [r for r in raw_interceptions if _matches_source(r, include_test)]
    bypasses = [r for r in raw_bypasses if _matches_source(r, include_test)]
    lessons = [r for r in raw_lessons if _matches_source(r, include_test)]
    review_runs = [
        r
        for r in load_jsonl(os.path.join(target_dir, "review_runs.jsonl"), since_cutoff=since_cutoff)
        if _matches_source(r, include_test)
    ]
    feedbacks = [
        r
        for r in load_jsonl(os.path.join(target_dir, "review_feedback.jsonl"), since_cutoff=since_cutoff)
        if _matches_source(r, include_test)
    ]

    frozen_rules = get_frozen_rules()
    rule_pack_map = get_rule_pack_map()

    release_no_verify = [b for b in bypasses if _is_release_noise(b)]
    dev_bypasses = [b for b in bypasses if not _is_release_noise(b)]

    lines: List[str] = []

    def p(text: str = "") -> None:
        lines.append(text)

    p(
        t(
            "core.audit.report_title",
            "# 🛡️ AI Local Guard Audit & Rule Health Report (v{version})",
            version=VERSION,
        )
    )
    p()
    p(
        t(
            "core.audit.report_base_dir",
            "- **Base directory**: `{base_dir}` (audit dir: `{audit_dir}`)",
            base_dir=BASE_DIR,
            audit_dir=target_dir,
        )
    )
    if since_str and since_cutoff:
        p(
            t(
                "core.audit.report_since",
                "- **Time window**: `--since {since}` (cutoff: `{cutoff}`)",
                since=since_str,
                cutoff=since_cutoff.strftime("%Y-%m-%d %H:%M:%S"),
            )
        )
    p(
        t(
            "core.audit.report_interceptions",
            "- **Total interceptions**: {count}",
            count=len(interceptions),
        )
    )
    p(
        t(
            "core.audit.report_bypasses",
            "- **Manual bypasses**: {total} (feature branches: {dev} / release merges: {release})",
            total=len(bypasses),
            dev=len(dev_bypasses),
            release=len(release_no_verify),
        )
    )
    p(
        t(
            "core.audit.report_lessons",
            "- **Manual review lessons**: {count}",
            count=len(lessons),
        )
    )
    if filtered_test > 0:
        p(
            t(
                "core.audit.report_filtered_test",
                "- **Auto-filtered test/temp noise**: {count} (`source=test`; pass `--include-test` to inspect)",
                count=filtered_test,
            )
        )
    p()

    large_logs = get_audit_log_stats(target_dir)["large_logs"]
    if large_logs:
        p(
            t(
                "core.audit.report_large_logs",
                "> ⚠️ **Log size notice**: Large audit logs detected: {logs}. Run `guard-audit --clear-logs` to archive safely.",
                logs=", ".join(large_logs),
            )
        )
        p()

    if not interceptions and not bypasses and not lessons and not review_runs and not feedbacks:
        if since_str:
            p(
                t(
                    "core.audit.report_empty_since",
                    "ℹ️ No interceptions, bypasses, or lessons recorded within `--since {since}`.",
                    since=since_str,
                )
            )
        else:
            p(
                t(
                    "core.audit.report_empty_all",
                    "ℹ️ No interception or bypass logs yet (no violations recorded or freshly deployed).",
                )
            )
        return "\n".join(lines)

    rule_intercept_count = Counter([r.get("rule_id", "UNKNOWN") for r in interceptions])
    dev_bypass_count = Counter([r.get("rule_id", "UNKNOWN") for r in dev_bypasses])
    release_bypass_count = Counter([r.get("rule_id", "UNKNOWN") for r in release_no_verify])
    all_rules = sorted(
        list(
            set(rule_intercept_count.keys())
            | set(dev_bypass_count.keys())
            | set(release_bypass_count.keys())
        )
    )

    overly_strict_candidates: List[Tuple[str, int, float]] = []
    frozen_bypass_alerts: List[Tuple[str, int]] = []

    if all_rules:
        p(t("core.audit.report_sec1", "## 1. Rule Execution Matrix"))
        p()
        p(
            t(
                "core.audit.report_matrix_header",
                "| Rule ID | Pack | Intercepts | Dev Bypasses | Release Merges | Dev Bypass Rate | Health Status |",
            )
        )
        p("| :--- | :---: | :---: | :---: | :---: | :---: | :--- |")

        for rule_id in all_rules:
            ic = rule_intercept_count.get(rule_id, 0)
            dev_bc = dev_bypass_count.get(rule_id, 0)
            rel_bc = release_bypass_count.get(rule_id, 0)
            pack_name = rule_pack_map.get(rule_id, "unknown")
            total = ic + dev_bc
            ratio = (dev_bc / total * 100) if total > 0 else 0.0

            status = t("core.audit.status_healthy", "Healthy")
            if dev_bc > 0:
                if rule_id in frozen_rules:
                    status = t("core.audit.status_frozen_bypass", "⚠️ Core redline bypassed")
                    frozen_bypass_alerts.append((rule_id, dev_bc))
                elif ratio >= 30:
                    status = t(
                        "core.audit.status_overly_strict", "🚨 Potentially overly strict / high FP"
                    )
                    overly_strict_candidates.append((rule_id, dev_bc, ratio))
                else:
                    status = t("core.audit.status_occasional_bypass", "⚡ Occasional bypass")
            elif rel_bc > 0:
                status = t("core.audit.status_release_only", "ℹ️ Release merge only")

            p(f"| `{rule_id}` | `{pack_name}` | {ic} | {dev_bc} | {rel_bc} | {ratio:.1f}% | {status} |")
        p()

    if bypasses:
        p(t("core.audit.report_sec2", "## 2. Recent Manual Bypass Details"))
        p()
        p(
            t(
                "core.audit.report_sec2_intro",
                "Manual bypasses usually indicate **special cases, potential rule false positives, or legacy code compatibility.**",
            )
        )
        p()
        release_noise_tag = t(
            "core.audit.report_release_noise_tag", " [release merge carry-over]"
        )
        for idx, b in enumerate(bypasses[-5:], 1):
            branch = b.get("branch")
            noise_tag = release_noise_tag if b in release_no_verify else ""
            p(
                t(
                    "core.audit.report_bypass_item_header",
                    "### {idx}. Rule `{rule_id}` (bypassed at: {ts}){noise_tag}",
                    idx=idx,
                    rule_id=b.get("rule_id"),
                    ts=b.get("timestamp"),
                    noise_tag=noise_tag,
                )
            )
            p(
                t(
                    "core.audit.report_bypass_repo",
                    "- **Repository**: `{repo}` (branch: `{branch}`)",
                    repo=b.get("repo_path"),
                    branch=branch,
                )
            )
            p(
                t(
                    "core.audit.report_bypass_file",
                    "- **Target file**: `{file_path}:{line_no}`",
                    file_path=b.get("file_path"),
                    line_no=b.get("line_no"),
                )
            )
            p(
                t(
                    "core.audit.report_bypass_code",
                    "- **Allowed code**: `{code}`",
                    code=b.get("line_content"),
                )
            )
            p(
                t(
                    "core.audit.report_bypass_reason",
                    "- **Bypass reason**: `{reason}`",
                    reason=b.get("bypass_reason"),
                )
            )
            p()

    p(t("core.audit.report_sec3", "## 3. Rule Optimization & Risk Recommendations"))
    p()
    if frozen_bypass_alerts:
        p(t("core.audit.report_frozen_heading", "### 🚫 Core Redline Alerts (Do Not Relax)"))
        for rule_id, count in frozen_bypass_alerts:
            p(
                t(
                    "core.audit.report_frozen_item",
                    "- ⚠️ **Rule `{rule_id}` was manually bypassed {count} time(s)!**",
                    rule_id=rule_id,
                    count=count,
                )
            )
            p(
                t(
                    "core.audit.report_frozen_guidance",
                    "  > **Guidance**: This rule is a core security redline. **Never weaken it**; review the bypassed code manually.",
                )
            )
        p()

    if overly_strict_candidates:
        p(
            t(
                "core.audit.report_strict_heading",
                "### 🛠️ Candidate Rules to Tune (Potentially Overly Strict)",
            )
        )
        for rule_id, count, ratio in overly_strict_candidates:
            p(
                t(
                    "core.audit.report_strict_item",
                    "- 🔧 **Rule `{rule_id}` has a {ratio:.1f}% bypass rate ({count} bypasses)**",
                    rule_id=rule_id,
                    ratio=ratio,
                    count=count,
                )
            )
            p(
                t(
                    "core.audit.report_strict_guidance",
                    "  > **Suggestion**: Inspect bypassed lines for tests, comments, or valid idioms, refine rule boundaries, and run `tests/run-tests.sh`.",
                )
            )
        p()

    if not frozen_bypass_alerts and not overly_strict_candidates:
        p(
            t(
                "core.audit.report_all_healthy",
                "✅ **All rules are operating healthily**; no overly strict rules or core redline bypasses detected.",
            )
        )
        p()

    clusters = compute_repeated_clusters(interceptions, bypasses, lessons, rule_pack_map)
    p(
        t(
            "core.audit.report_sec4",
            "## 4. Repeated Pitfall Clusters (>=2 Occurrences Promotion Candidates)",
        )
    )
    p()
    if not clusters["repeated_rules"] and not clusters["repeated_lessons"]:
        p(
            t(
                "core.audit.report_no_clusters",
                "ℹ️ No repeated pitfall clusters (>= 2 occurrences) in the current window.",
            )
        )
    else:
        if clusters["repeated_rules"]:
            p(
                t(
                    "core.audit.report_repeated_rules_heading",
                    "### 1. Recurring Static Rule Triggers",
                )
            )
            for item in clusters["repeated_rules"]:
                repos_str = ", ".join(item["repos"]) if item["repos"] else "-"
                if item["pack"] in ("core", "common"):
                    target_doc = "rules/core/"
                elif item["pack"] == "java":
                    target_doc = "rules/languages/java/"
                else:
                    target_doc = "rules/team/"
                p(
                    t(
                        "core.audit.report_repeated_rule_item",
                        "- 🔥 **`{rule_id}`** (`{pack}`) triggered **{count}** times (repos: `{repos}`)",
                        rule_id=item["rule_id"],
                        pack=item["pack"],
                        count=item["count"],
                        repos=repos_str,
                    )
                )
                p(
                    t(
                        "core.audit.report_repeated_rule_action",
                        "  > **Action**: Reinforce this constraint in the repo's `AGENTS.md` and `{target_doc}`, and verify `guard-agent-hook` is enabled during edits.",
                        target_doc=target_doc,
                    )
                )
            p()
        if clusters["repeated_lessons"]:
            p(
                t(
                    "core.audit.report_repeated_lessons_heading",
                    "### 2. Manual/Review Lessons Reaching Promotion Threshold (>=2 -> Hard Rule)",
                )
            )
            for item in clusters["repeated_lessons"]:
                if item["scope"] in ("core", "common"):
                    target_dir = "guard_lib/packs/core/"
                    target_rules_dir = "rules/core/"
                elif item["scope"] == "java":
                    target_dir = "guard_lib/packs/languages/java/"
                    target_rules_dir = "rules/languages/java/"
                else:
                    target_dir = "guard_lib/packs/team/"
                    target_rules_dir = "rules/team/"
                p(
                    t(
                        "core.audit.report_repeated_lesson_item",
                        "- 📌 Tag **`{tag}`** (`scope={scope}`) recurred **{count}** times! Latest summary: {summary}",
                        tag=item["tag"],
                        scope=item["scope"],
                        count=item["count"],
                        summary=item["latest_summary"],
                    )
                )
                p(
                    t(
                        "core.audit.report_repeated_lesson_action",
                        "  > **Action**: Per the >=2x promotion rule, codify this into `{target_dir}` or add it to `{target_rules_dir}` and `REVIEW-CHECKLIST.md`.",
                        target_dir=target_dir,
                        target_rules_dir=target_rules_dir,
                    )
                )
            p()

    if review_runs or feedbacks:
        p(t("core.audit.report_sec5", "## 5. Review Convergence & Human Disposition Noise"))
        p()
        if review_runs:
            rc = compute_review_convergence_stats(review_runs)
            p(
                t(
                    "core.audit.report_review_runs",
                    "- **Review rounds**: **{total_runs}** total | **{converged_cycles}** converged | avg `cycles-to-pass`: **{avg_cycles}** | max round: **{max_round}** | over-limit (>=3): **{over_limit}**",
                    total_runs=rc["total_runs"],
                    converged_cycles=rc["converged_cycles"],
                    avg_cycles=rc["avg_cycles_to_pass"],
                    max_round=rc["max_round"],
                    over_limit=rc["over_limit_runs"],
                )
            )
        if feedbacks:
            fb = compute_feedback_noise_stats(feedbacks)
            c = fb["counts"]
            p(
                t(
                    "core.audit.report_feedback_summary",
                    "- **Human dispositions** (**{total}** total, noise rate `{noise_rate}%`): `fixed={fixed}` | `intentional={intentional}` | `rejected={rejected}` | `ignored={ignored}`",
                    total=fb["total"],
                    noise_rate=fb["noise_rate_pct"],
                    fixed=c.get("fixed", 0),
                    intentional=c.get("intentional", 0),
                    rejected=c.get("rejected", 0),
                    ignored=c.get("ignored", 0),
                )
            )
            for row in fb["by_rule"][:8]:
                p(
                    t(
                        "core.audit.report_feedback_rule_row",
                        "  - `{rule_id}`: fixed={fixed}, intentional={intentional}, rejected={rejected}, ignored={ignored} (noise rate `{noise_rate}%`)",
                        rule_id=row["rule_id"],
                        fixed=row["fixed"],
                        intentional=row["intentional"],
                        rejected=row["rejected"],
                        ignored=row["ignored"],
                        noise_rate=row["noise_rate_pct"],
                    )
                )
        p()

    p("---")
    p(
        t(
            "core.audit.report_footer",
            "*💡 Generated by `guard-audit`. Record lessons with `guard-audit --record-lesson <tag> <summary> --scope common|team`.*",
        )
    )
    return "\n".join(lines)

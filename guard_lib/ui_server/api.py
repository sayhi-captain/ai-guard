# -*- coding: utf-8 -*-
"""REST API handlers for the Local Governance UI."""

import os
from typing import Any, Dict, List, Optional, Tuple

from guard_lib import VERSION
from guard_lib.core.audit import get_audit_dir, record_manual_lesson
from guard_lib.core.audit_analytics import (
    analyze_audit,
    archive_audit_logs,
    build_promote_lesson,
    load_jsonl,
    query_audit_events,
)
from guard_lib.core.doctor import collect_doctor_status, inspect_repo_guard_status
from guard_lib.packs import get_rule_catalog, list_packs


def _first_param(query: Dict[str, List[str]], key: str, default: str = "") -> str:
    vals = query.get(key)
    if not vals:
        return default
    return str(vals[0] or "").strip()


def _parse_bool(val: str, default: bool = False) -> bool:
    if not val:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def handle_get(
    path: str,
    query: Dict[str, List[str]],
    initial_repo: Optional[str] = None,
) -> Tuple[int, Dict[str, Any]]:
    """Dispatch GET /api/* requests and return (status_code, json_payload)."""
    if path == "/api/health":
        return 200, {"ok": True, "version": VERSION}

    if path == "/api/status":
        doctor = collect_doctor_status()
        audit_overview = analyze_audit(since_str=None)
        discovered = audit_overview.get("repos", [])
        repo_paths: List[str] = []
        seen = set()

        if initial_repo and os.path.isdir(initial_repo):
            abs_init = os.path.abspath(initial_repo)
            seen.add(abs_init)
            repo_paths.append(abs_init)

        for item in discovered:
            rp = item.get("repo_path", "")
            if rp and rp not in seen:
                seen.add(rp)
                repo_paths.append(rp)

        repos_status: List[Dict[str, Any]] = []
        event_count_map = {item["repo_path"]: item["event_count"] for item in discovered}
        last_seen_map = {item["repo_path"]: item["last_seen"] for item in discovered}
        for rp in repo_paths[:20]:
            st = inspect_repo_guard_status(rp)
            st["event_count"] = event_count_map.get(rp, 0)
            st["last_seen"] = last_seen_map.get(rp, "")
            repos_status.append(st)

        recent_hooks = query_audit_events(
            event_group="agent_hooks",
            hide_release_noise=False,
            limit=20,
        )
        return 200, {
            "version": VERSION,
            "doctor": doctor,
            "repos": repos_status,
            "agent_hooks": {
                "summary": audit_overview.get("agent_hooks_summary", {}),
                "recent": recent_hooks.get("items", []),
            },
        }

    if path == "/api/audit":
        since = _first_param(query, "since") or None
        repo = _first_param(query, "repo") or None
        pack = _first_param(query, "pack") or None
        hide_release = _parse_bool(_first_param(query, "hide_release"), default=False)
        include_test = _parse_bool(_first_param(query, "include_test"), default=False)
        if pack == "all":
            pack = None
        if pack and pack not in ("core", "java", "team", "common"):
            return 400, {"error": f"Invalid pack '{pack}'. Expected core, java, team, common, or all."}
        try:
            payload = analyze_audit(
                since_str=since,
                repo_filter=repo,
                pack_filter=pack,
                hide_release_noise=hide_release,
                include_test=include_test,
            )
            return 200, payload
        except ValueError as exc:
            return 400, {"error": str(exc)}

    if path == "/api/audit/events":
        event_type = _first_param(query, "type", "interceptions")
        since = _first_param(query, "since") or None
        repo = _first_param(query, "repo") or None
        pack = _first_param(query, "pack") or None
        rule_id = _first_param(query, "rule_id") or None
        hide_release = _parse_bool(_first_param(query, "hide_release"), default=True)
        q = _first_param(query, "q") or None
        limit_raw = _first_param(query, "limit", "100")
        if pack == "all":
            pack = None
        if pack and pack not in ("core", "java", "team", "common"):
            return 400, {"error": f"Invalid pack '{pack}'."}
        try:
            limit_val = int(limit_raw)
        except ValueError:
            return 400, {"error": f"Invalid limit '{limit_raw}'."}
        try:
            payload = query_audit_events(
                event_group=event_type,
                since_str=since,
                repo_filter=repo,
                pack_filter=pack,
                rule_id=rule_id,
                hide_release_noise=hide_release,
                query=q,
                limit=limit_val,
            )
            return 200, payload
        except ValueError as exc:
            return 400, {"error": str(exc)}

    if path == "/api/rules":
        since = _first_param(query, "since", "30d")
        if since == "all":
            since_opt: Optional[str] = None
        else:
            since_opt = since or "30d"
        repo = _first_param(query, "repo") or None
        pack = _first_param(query, "pack") or None
        if pack == "all":
            pack = None
        if pack and pack not in ("core", "java", "team", "common"):
            return 400, {"error": f"Invalid pack '{pack}'."}
        try:
            audit_data = analyze_audit(
                since_str=since_opt,
                repo_filter=repo,
                pack_filter=pack,
                hide_release_noise=False,
            )
        except ValueError as exc:
            return 400, {"error": str(exc)}

        matrix_by_id = {m["rule_id"]: m for m in audit_data.get("rule_matrix", [])}
        catalog = get_rule_catalog()
        enriched: List[Dict[str, Any]] = []
        for rule in catalog:
            if pack:
                if pack == "common":
                    if rule["pack"] not in ("core", "java"):
                        continue
                elif rule["pack"] != pack:
                    continue
            m = matrix_by_id.get(rule["id"])
            item = dict(rule)
            if m:
                item["metrics"] = {
                    "intercepts": m["intercepts"],
                    "dev_bypasses": m["dev_bypasses"],
                    "release_bypasses": m["release_bypasses"],
                    "dev_bypass_rate": m["dev_bypass_rate"],
                    "status_code": m["status_code"],
                    "status_label": m["status_label"],
                    "last_seen": m["last_seen"],
                }
            else:
                item["metrics"] = {
                    "intercepts": 0,
                    "dev_bypasses": 0,
                    "release_bypasses": 0,
                    "dev_bypass_rate": 0.0,
                    "status_code": "idle",
                    "status_label": "窗口内未触发",
                    "last_seen": "",
                }
            enriched.append(item)

        return 200, {
            "version": VERSION,
            "since": since_opt or "all",
            "packs": list_packs(),
            "repos": audit_data.get("repos", []),
            "total": len(enriched),
            "rules": enriched,
        }

    if path == "/api/lessons/promote":
        tag = _first_param(query, "tag")
        if not tag:
            return 400, {"error": "Missing required query parameter 'tag'."}
        promo = build_promote_lesson(tag)
        if not promo:
            return 404, {"error": f"No recorded lessons found for tag '{tag}'."}
        return 200, promo

    return 404, {"error": "Not found"}


def handle_post(path: str, body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    """Dispatch POST /api/* requests and return (status_code, json_payload)."""
    if path == "/api/lessons":
        raw_tag = body.get("tag")
        raw_summary = body.get("summary")
        raw_scope = body.get("scope", "team")
        raw_repo = body.get("repo_path")

        tag = str(raw_tag).strip() if isinstance(raw_tag, str) else ""
        summary = str(raw_summary).strip() if isinstance(raw_summary, str) else ""
        scope = str(raw_scope).strip() if isinstance(raw_scope, str) else ""
        repo_path: Optional[str] = None
        if isinstance(raw_repo, str) and raw_repo.strip():
            cand = os.path.abspath(raw_repo.strip())
            if not os.path.isdir(cand):
                return 400, {"error": f"repo_path does not exist: {raw_repo}"}
            repo_path = cand

        if not tag or len(tag) > 64:
            return 400, {"error": "tag must be 1..64 characters."}
        if not summary or len(summary) > 500:
            return 400, {"error": "summary must be 1..500 characters."}
        if scope not in ("core", "java", "team", "common"):
            return 400, {"error": "scope must be 'core', 'java', 'team', or 'common'."}

        rec = record_manual_lesson(tag, summary, scope=scope, repo_path=repo_path)
        lesson_log = os.path.join(get_audit_dir(), "lessons.jsonl")
        all_lessons = load_jsonl(lesson_log)
        tag_count = sum(1 for item in all_lessons if item.get("tag") == rec["tag"])
        return 201, {
            "record": rec,
            "tag_count": tag_count,
            "promotion_ready": tag_count >= 2,
        }

    if path == "/api/audit/archive":
        if body.get("confirm") is not True:
            return 400, {"error": "Archiving requires explicit {\"confirm\": true}."}
        archived_files = archive_audit_logs()
        return 200, {
            "archived_files": archived_files,
            "count": len(archived_files),
        }

    return 404, {"error": "Not found"}

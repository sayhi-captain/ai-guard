# -*- coding: utf-8 -*-
"""
Local Dev/Test Process Ledger
-----------------------------
Registers locally spawned test services (e.g. `mvn spring-boot:run`, `npm run dev`)
with PID, port, start timestamp, and HEAD SHA so verification can confirm we are not
testing against a stale or zombie process, and cleanup can reap leftovers.
"""

import datetime
import os
import signal
import socket
import time
from typing import Any, Dict, List, Optional

from guard_lib.core.git_utils import is_git_repo, run_git
from guard_lib.core.i18n import t
from guard_lib.core.safe_mode import fail_open
from guard_lib.core.state_store import guard_state_dir, read_json, update_json

_LEDGER_FILENAME = "process_ledger.json"


def _ledger_path(repo_path: str) -> str:
    return os.path.join(guard_state_dir(repo_path), _LEDGER_FILENAME)


def _current_head_and_branch(repo_path: str) -> Dict[str, str]:
    if not is_git_repo(repo_path):
        return {"head_sha": "", "branch": ""}
    sha = run_git(repo_path, ["rev-parse", "-q", "--verify", "HEAD"]).stdout.strip()
    br = run_git(repo_path, ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    return {"head_sha": sha, "branch": br}


def _is_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _is_port_open(port: int) -> Optional[bool]:
    if port <= 0:
        return None
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.2):
            return True
    except OSError:
        return False


def _latest_dirty_mtime(repo_path: str) -> float:
    """Return latest mtime among modified/untracked files in repo_path (cheap git status check)."""
    if not is_git_repo(repo_path):
        return 0.0
    res = run_git(repo_path, ["status", "--porcelain"])
    if res.returncode != 0:
        return 0.0
    latest = 0.0
    for ln in res.stdout.splitlines():
        if len(ln) < 4:
            continue
        rel = ln[3:].strip().split(" -> ")[-1].strip('"')
        full = os.path.join(repo_path, rel)
        try:
            if os.path.isfile(full):
                mt = os.path.getmtime(full)
                if mt > latest:
                    latest = mt
        except OSError:
            continue
    return latest


def register_process(
    repo_path: str,
    proc_id: str,
    pid: int,
    port: int = 0,
    command: str = "",
) -> Dict[str, Any]:
    """Register a local dev/test process in the repo process ledger."""
    abs_repo = os.path.abspath(repo_path)
    git_meta = _current_head_and_branch(abs_repo)
    now_epoch = time.time()
    entry = {
        "id": proc_id.strip(),
        "pid": int(pid),
        "port": int(port or 0),
        "command": command.strip(),
        "started_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "started_epoch": now_epoch,
        "head_sha": git_meta["head_sha"],
        "branch": git_meta["branch"],
    }

    def mutate(state: Dict[str, Any]) -> Dict[str, Any]:
        procs = state.setdefault("processes", {})
        procs[entry["id"]] = entry
        return state

    update_json(_ledger_path(abs_repo), {"processes": {}}, mutate)
    return entry


def unregister_process(repo_path: str, proc_id: str) -> bool:
    abs_repo = os.path.abspath(repo_path)
    path = _ledger_path(abs_repo)
    existing = (read_json(path, {"processes": {}}).get("processes") or {})
    if proc_id not in existing:
        return False

    def mutate(state: Dict[str, Any]) -> Dict[str, Any]:
        (state.setdefault("processes", {})).pop(proc_id, None)
        return state

    update_json(path, {"processes": {}}, mutate)
    return True


def check_processes(repo_path: str) -> Dict[str, Any]:
    """Inspect all registered processes for liveness, port status, and code staleness."""
    abs_repo = os.path.abspath(repo_path)
    state = read_json(_ledger_path(abs_repo), {"processes": {}})
    raw_procs = state.get("processes") or {}
    git_meta = _current_head_and_branch(abs_repo)
    dirty_mtime = _latest_dirty_mtime(abs_repo)

    results: List[Dict[str, Any]] = []
    alive_count = 0
    dead_count = 0
    stale_count = 0

    for proc_id in sorted(raw_procs):
        item = raw_procs[proc_id]
        if not isinstance(item, dict):
            continue
        pid = int(item.get("pid", 0) or 0)
        port = int(item.get("port", 0) or 0)
        alive = _is_pid_alive(pid)
        port_open = _is_port_open(port) if port > 0 else None

        stale_reasons: List[str] = []
        if alive:
            alive_count += 1
            rec_head = str(item.get("head_sha") or "")
            if rec_head and git_meta["head_sha"] and rec_head != git_meta["head_sha"]:
                stale_reasons.append(
                    t(
                        "hygiene.process_ledger.head_changed",
                        "HEAD changed ({old_sha} -> {new_sha})",
                        old_sha=rec_head[:8],
                        new_sha=git_meta["head_sha"][:8],
                    )
                )
            started_epoch = float(item.get("started_epoch", 0) or 0)
            if started_epoch > 0 and dirty_mtime > started_epoch + 1.0:
                stale_reasons.append(
                    t(
                        "hygiene.process_ledger.source_modified",
                        "Working tree has source edits newer than process start time; tests may be hitting a stale process",
                    )
                )
            if port > 0 and port_open is False:
                stale_reasons.append(
                    t(
                        "hygiene.process_ledger.port_not_listening",
                        "Port {port} is not listening",
                        port=port,
                    )
                )
        else:
            dead_count += 1

        is_stale = bool(stale_reasons)
        if is_stale:
            stale_count += 1

        enriched = dict(item)
        enriched["alive"] = alive
        enriched["port_open"] = port_open
        enriched["stale"] = is_stale
        enriched["stale_reasons"] = stale_reasons
        results.append(enriched)

    return {
        "repo_path": abs_repo,
        "processes": results,
        "alive_count": alive_count,
        "dead_count": dead_count,
        "stale_count": stale_count,
        "ok": dead_count == 0 and stale_count == 0,
    }


def clean_processes(repo_path: str, kill_stale: bool = False) -> Dict[str, Any]:
    """Prune dead ledger entries and optionally terminate stale alive processes."""
    abs_repo = os.path.abspath(repo_path)
    report = check_processes(abs_repo)
    removed_dead: List[str] = []
    killed_stale: List[str] = []
    failed_kills: List[str] = []

    to_remove = set()
    for p in report["processes"]:
        pid = int(p.get("pid", 0) or 0)
        proc_id = str(p.get("id", ""))
        if not p["alive"]:
            to_remove.add(proc_id)
            removed_dead.append(proc_id)
        elif kill_stale and p["stale"] and pid > 0:
            try:
                os.kill(pid, signal.SIGTERM)
                to_remove.add(proc_id)
                killed_stale.append(proc_id)
            except OSError as exc:
                fail_open(f"process_ledger.kill:{proc_id}", exc)
                failed_kills.append(proc_id)

    if to_remove:
        def mutate(state: Dict[str, Any]) -> Dict[str, Any]:
            procs = state.setdefault("processes", {})
            for proc_id in to_remove:
                procs.pop(proc_id, None)
            return state

        update_json(_ledger_path(abs_repo), {"processes": {}}, mutate)

    return {
        "removed_dead": removed_dead,
        "killed_stale": killed_stale,
        "failed_kills": failed_kills,
    }

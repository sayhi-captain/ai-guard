# -*- coding: utf-8 -*-
"""Structured environment & multi-agent guardrail diagnostics (doctor)."""

import json
import os
import re
import subprocess
import sys
from typing import Any, Dict, List

from guard_lib import BASE_DIR, VERSION
from guard_lib.core.audit import get_audit_dir
from guard_lib.core.audit_analytics import compute_hook_latency_stats, load_jsonl
from guard_lib.core.config import load_repo_config
from guard_lib.core.git_utils import detect_repo_stack, is_git_repo, run_git
from guard_lib.core.i18n import t
from guard_lib.core.safe_mode import fail_open
from guard_lib.core.stack_detector import parse_java_major
from guard_lib.packs import list_packs
from guard_lib.prompts.store import get_prompt_store_stats

_TEMP_BRANCH_RE = re.compile(r"^(temp|tmp|test)[-_/]|.*-(temp|tmp)$", re.IGNORECASE)

_CLI_TOOLS = [
    "ai-guard",
    "guard-audit",
    "guard-prompts",
    "agent-verify",
    "guard-agent-hook",
    "guard-hygiene",
    "guard-review",
    "guard-release",
    "guard-ledger",
    "guard-ui",
]


def _check_agent_file(label: str, cfg_path: str, marker: str) -> Dict[str, Any]:
    """Check whether an AI agent config file exists and contains ai-guard integration."""
    exists = os.path.isfile(cfg_path)
    active = False
    status = "INFO"
    detail = t(
        "core.doctor.agent_unconfigured_default",
        "{path} (run ./install.sh --setup-agents)",
        path=cfg_path,
    )

    if exists:
        try:
            with open(cfg_path, "r", encoding="utf-8", errors="ignore") as fp:
                if marker in fp.read():
                    active = True
                    status = "OK"
                    detail = cfg_path
                else:
                    status = "INFO"
                    detail = t(
                        "core.doctor.agent_exists_not_wired",
                        "Exists but not integrated with ai-guard: {path} (run ./install.sh --setup-agents)",
                        path=cfg_path,
                    )
        except Exception:
            status = "WARN"
            detail = t("core.doctor.agent_read_failed", "Failed to read: {path}", path=cfg_path)
    else:
        detail = t(
            "core.doctor.agent_not_configured",
            "Not configured: {path} (run ./install.sh --setup-agents)",
            path=cfg_path,
        )

    return {
        "label": label,
        "path": cfg_path,
        "exists": exists,
        "active": active,
        "status": status,
        "detail": detail,
    }


def collect_doctor_status() -> Dict[str, Any]:
    """Collect structured runtime, Git shim, rule pack, and AI agent integration diagnostics."""
    all_ok = True
    checks: List[Dict[str, Any]] = []

    def add_check(check_id: str, group: str, status: str, label: str, detail: str) -> None:
        checks.append(
            {
                "id": check_id,
                "group": group,
                "status": status,
                "label": label,
                "detail": detail,
            }
        )

    # 1. Python version
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    py_ok = sys.version_info >= (3, 7)
    py_status = "OK" if py_ok else "FAIL"
    if not py_ok:
        all_ok = False
    python_info = {"status": py_status, "version": py_ver, "min_version": "3.7"}
    add_check(
        "python",
        "runtime",
        py_status,
        t("core.doctor.label_python", "Python runtime"),
        f"{py_ver} (>= 3.7)"
        if py_ok
        else t("core.doctor.python_need_upgrade", "{version} (requires >= 3.7)", version=py_ver),
    )

    # 2. Git binary
    git_status = "FAIL"
    git_version = ""
    try:
        r = subprocess.run(["git", "--version"], capture_output=True, text=True)
        if r.returncode == 0:
            git_status = "OK"
            git_version = r.stdout.strip()
            add_check("git", "runtime", "OK", t("core.doctor.label_git", "Git environment"), git_version)
        else:
            all_ok = False
            git_version = r.stderr.strip()
            add_check(
                "git",
                "runtime",
                "FAIL",
                t("core.doctor.label_git_error", "Git execution error"),
                git_version,
            )
    except Exception as e:
        all_ok = False
        git_version = str(e)
        add_check(
            "git",
            "runtime",
            "FAIL",
            t("core.doctor.label_git_missing", "Git not detected"),
            git_version,
        )
    git_info = {"status": git_status, "version": git_version}

    # 3. Global core.hooksPath
    expected_hooks = os.path.join(BASE_DIR, "hooks")
    current_hooks = ""
    hooks_locked = False
    hooks_path_status = "WARN"
    try:
        r = subprocess.run(
            ["git", "config", "--global", "core.hooksPath"],
            capture_output=True,
            text=True,
        )
        current_hooks = r.stdout.strip()
        if current_hooks == expected_hooks:
            hooks_locked = True
            hooks_path_status = "OK"
            add_check(
                "hooks_path",
                "git_hooks",
                "OK",
                t("core.doctor.label_hooks_path_ok", "Global core.hooksPath locked"),
                current_hooks,
            )
        else:
            add_check(
                "hooks_path",
                "git_hooks",
                "WARN",
                t("core.doctor.label_hooks_path", "Global core.hooksPath"),
                t(
                    "core.doctor.hooks_path_mismatch",
                    "Current: '{current}', recommended: '{expected}'",
                    current=current_hooks,
                    expected=expected_hooks,
                ),
            )
    except Exception as e:
        add_check(
            "hooks_path",
            "git_hooks",
            "WARN",
            t("core.doctor.label_hooks_path", "Global core.hooksPath"),
            t("core.doctor.hooks_path_read_err", "Unable to read global Git config: {err}", err=e),
        )
    hooks_path_info = {
        "status": hooks_path_status,
        "current": current_hooks,
        "expected": expected_hooks,
        "locked": hooks_locked,
    }

    # 4. Hooks directory shims
    hooks_dir = os.path.join(BASE_DIR, "hooks")
    hook_names: List[str] = []
    exec_count = 0
    shims_status = "FAIL"
    if os.path.isdir(hooks_dir):
        hook_names = sorted(f for f in os.listdir(hooks_dir) if not f.startswith("."))
        exec_count = sum(1 for f in hook_names if os.access(os.path.join(hooks_dir, f), os.X_OK))
        shims_status = "OK" if exec_count == len(hook_names) and hook_names else "WARN"
        add_check(
            "hooks_shims",
            "git_hooks",
            shims_status,
            t("core.doctor.label_hooks_shims_ok", "Hook forwarding shims"),
            t(
                "core.doctor.hooks_shims_detail",
                "{executable}/{total} hooks executable",
                executable=exec_count,
                total=len(hook_names),
            ),
        )
    else:
        all_ok = False
        add_check(
            "hooks_shims",
            "git_hooks",
            "FAIL",
            t("core.doctor.label_hooks_dir_missing", "Hooks directory missing"),
            hooks_dir,
        )
    hooks_shims_info = {
        "status": shims_status,
        "hooks_dir": hooks_dir,
        "total": len(hook_names),
        "executable": exec_count,
        "names": hook_names,
    }

    # 5. Rule packs
    packs = list_packs()
    for p in packs:
        add_check(
            f"pack_{p['name']}",
            "packs",
            "OK",
            t("core.doctor.label_pack_loaded", "Rule pack loaded: {name}", name=p["name"]),
            t(
                "core.doctor.pack_detail",
                "[{scope}] ({count} rules)",
                scope=p["scope"],
                count=p["rule_count"],
            ),
        )

    # 6. CLI tools
    bin_dir = os.path.join(BASE_DIR, "bin")
    cli_tools: List[Dict[str, Any]] = []
    for tool in _CLI_TOOLS:
        tp = os.path.join(bin_dir, tool)
        exists = os.path.isfile(tp)
        executable = exists and os.access(tp, os.X_OK)
        if executable:
            t_status = "OK"
            t_detail = tp
        elif exists:
            t_status = "WARN"
            t_detail = t(
                "core.doctor.cli_no_exec", "Missing executable permission: {path}", path=tp
            )
        else:
            t_status = "INFO"
            t_detail = t("core.doctor.cli_not_deployed", "Not deployed: {name}", name=tool)
        cli_tools.append(
            {
                "name": tool,
                "path": tp,
                "exists": exists,
                "executable": executable,
                "status": t_status,
            }
        )
        add_check(f"cli_{tool}", "cli", t_status, f"CLI: {tool}", t_detail)

    # 7. AI Agents (Antigravity / Claude Code / Codex)
    home = os.path.expanduser("~")
    agent_specs = [
        (
            "antigravity",
            "Antigravity",
            ("Antigravity Hooks", os.path.join(home, ".gemini", "config", "hooks.json"), "guard-agent-hook"),
            ("Antigravity Rules", os.path.join(home, ".gemini", "config", "AGENTS.md"), "AGENTS-SYSTEM-PROMPT.md"),
        ),
        (
            "claude",
            "Claude Code",
            ("Claude Code Hooks", os.path.join(home, ".claude", "settings.json"), "guard-agent-hook"),
            ("Claude Code Rules", os.path.join(home, ".claude", "CLAUDE.md"), "AGENTS-SYSTEM-PROMPT.md"),
        ),
        (
            "codex",
            "Codex",
            ("Codex Hooks", os.path.join(home, ".codex", "hooks.json"), "guard-agent-hook"),
            ("Codex Rules", os.path.join(home, ".codex", "AGENTS.md"), "AGENTS-SYSTEM-PROMPT.md"),
        ),
    ]
    agents: List[Dict[str, Any]] = []
    for agent_id, display_name, hook_spec, rule_spec in agent_specs:
        hook_info = _check_agent_file(*hook_spec)
        rule_info = _check_agent_file(*rule_spec)
        armed = bool(hook_info["active"] and rule_info["active"])
        partial = bool(hook_info["active"] or rule_info["active"])
        agents.append(
            {
                "id": agent_id,
                "name": display_name,
                "armed": armed,
                "partial": partial and not armed,
                "hooks": hook_info,
                "rules": rule_info,
            }
        )
        add_check(f"agent_{agent_id}_hooks", "agents", hook_info["status"], hook_info["label"], hook_info["detail"])
        add_check(f"agent_{agent_id}_rules", "agents", rule_info["status"], rule_info["label"], rule_info["detail"])

    # 8. pre-push verifyGate policy
    gate_mode = os.environ.get("AI_GUARD_VERIFY_GATE", "").strip() or "warn"
    gate_source = "default"
    if os.environ.get("AI_GUARD_VERIFY_GATE", "").strip():
        gate_source = "env"
    try:
        vg = subprocess.run(
            ["git", "config", "--get", "ai-guard.verifyGate"],
            capture_output=True,
            text=True,
        )
        if vg.stdout.strip():
            gate_mode = vg.stdout.strip()
            gate_source = "git_config"
    except OSError as exc:
        fail_open("doctor.verify_gate_config", exc)
    verify_gate_info = {"mode": gate_mode, "source": gate_source}
    add_check(
        "verify_gate",
        "git_hooks",
        "INFO",
        t("core.doctor.label_verify_gate", "pre-push local verify gate"),
        t("core.doctor.verify_gate_detail", "{mode} (options: warn / error / off)", mode=gate_mode),
    )

    # 8b. pre-commit WARN gate policy
    pc_warn_mode = os.environ.get("AI_GUARD_PRECOMMIT_WARN_GATE", "").strip() or "warn"
    pc_warn_source = "env" if os.environ.get("AI_GUARD_PRECOMMIT_WARN_GATE", "").strip() else "default"
    try:
        pwg = subprocess.run(
            ["git", "config", "--get", "ai-guard.preCommitWarnGate"],
            capture_output=True,
            text=True,
        )
        if pwg.stdout.strip():
            pc_warn_mode = pwg.stdout.strip()
            pc_warn_source = "git_config"
    except OSError as exc:
        fail_open("doctor.precommit_warn_config", exc)
    precommit_warn_info = {"mode": pc_warn_mode, "source": pc_warn_source}
    add_check(
        "precommit_warn_gate",
        "git_hooks",
        "INFO",
        t("core.doctor.label_precommit_warn_gate", "pre-commit WARN gate policy"),
        t(
            "core.doctor.precommit_warn_gate_detail",
            "{mode} (default warn=warn-only / error=block WARN until fixed or confirmed)",
            mode=pc_warn_mode,
        ),
    )

    # 9. Audit directory
    audit_dir = get_audit_dir()
    audit_writable = False
    try:
        os.makedirs(audit_dir, exist_ok=True)
        audit_writable = os.access(audit_dir, os.W_OK)
    except OSError as exc:
        audit_writable = bool(fail_open("doctor.audit_dir", exc, default=False))
    audit_status = "OK" if audit_writable else "FAIL"
    if not audit_writable:
        all_ok = False
    audit_dir_info = {"path": audit_dir, "writable": audit_writable, "status": audit_status}
    add_check(
        "audit_dir",
        "audit",
        audit_status,
        t("core.doctor.label_audit_dir", "Audit log directory"),
        t("core.doctor.audit_dir_writable", "Ready (writable): {path}", path=audit_dir)
        if audit_writable
        else t("core.doctor.audit_dir_unwritable", "Not writable: {path}", path=audit_dir),
    )

    # 9a. Hook latency budget (F3)
    repo_cfg = load_repo_config(os.getcwd())
    budget_ms = float(repo_cfg.get("thresholds", {}).get("hook_p95_budget_ms", 1000))
    hook_records = load_jsonl(os.path.join(audit_dir, "agent_hooks.jsonl"))
    hook_latency = compute_hook_latency_stats(hook_records, budget_ms=budget_ms)
    if hook_latency["budget_exceeded"]:
        hl_status = "WARN"
        hl_detail = t(
            "core.doctor.hook_latency_exceeded",
            "PostToolUse p95={p95}ms > {budget}ms budget ({samples} samples)",
            p95=hook_latency["post_tool_p95_ms"],
            budget=int(budget_ms),
            samples=hook_latency["post_tool_samples"],
        )
    elif hook_latency["samples"] > 0:
        hl_status = "OK"
        hl_detail = t(
            "core.doctor.hook_latency_ok",
            "p50={p50}ms / p95={p95}ms (PostToolUse p95={post_p95}ms <= {budget}ms, {samples} samples)",
            p50=hook_latency["p50_ms"],
            p95=hook_latency["p95_ms"],
            post_p95=hook_latency["post_tool_p95_ms"],
            budget=int(budget_ms),
            samples=hook_latency["samples"],
        )
    else:
        hl_status = "INFO"
        hl_detail = t(
            "core.doctor.hook_latency_empty",
            "No hook latency samples yet (PostToolUse budget <= {budget}ms)",
            budget=int(budget_ms),
        )
    add_check(
        "hook_latency",
        "audit",
        hl_status,
        t("core.doctor.label_hook_latency", "Hook latency budget (p95)"),
        hl_detail,
    )

    # 9c. Effective repo config (E3)
    cfg_sources = repo_cfg.get("sources") or ["defaults"]
    verify_modes = sorted(k for k, v in (repo_cfg.get("verify") or {}).items() if isinstance(v, str) and v.strip())
    toolchain_cfg = repo_cfg.get("toolchain") or {}
    effective_config = {
        "repo_path": repo_cfg["repo_path"],
        "packs": repo_cfg["packs"],
        "toolchain": toolchain_cfg,
        "verify_modes": verify_modes,
        "critical_paths_count": len(repo_cfg.get("critical_paths", [])),
        "thresholds": repo_cfg.get("thresholds", {}),
        "sources": cfg_sources,
    }
    cfg_parts = [
        f"packs={','.join(repo_cfg['packs'])}",
        f"critical_paths={len(repo_cfg.get('critical_paths', []))}",
    ]
    if verify_modes:
        cfg_parts.append(f"verify={','.join(verify_modes)}")
    if toolchain_cfg:
        cfg_parts.append(f"toolchain={','.join(sorted(toolchain_cfg.keys()))}")
    cfg_parts.append(
        t("core.doctor.config_sources", "sources: {sources}", sources=", ".join(cfg_sources))
    )
    add_check(
        "effective_config",
        "config",
        "INFO",
        t("core.doctor.label_effective_config", "Effective repository config"),
        " | ".join(cfg_parts),
    )

    # 9b. Offline prompt habit store (Antigravity + Codex)
    prompt_store = get_prompt_store_stats()
    if prompt_store["exists"] and prompt_store["total_records"] > 0:
        ps_status = "OK"
        ps_detail = t(
            "core.doctor.prompt_store_ready",
            "{total} prompts (retention {days}d · {path})",
            total=prompt_store["total_records"],
            days=prompt_store["retention_days"],
            path=prompt_store["prompts_dir"],
        )
    else:
        ps_status = "INFO"
        ps_detail = t(
            "core.doctor.prompt_store_empty",
            "Not synced yet (run guard-prompts sync · retention {days}d · {path})",
            days=prompt_store["retention_days"],
            path=prompt_store["prompts_dir"],
        )
    add_check(
        "prompt_store",
        "audit",
        ps_status,
        t("core.doctor.label_prompt_store", "User prompt archive index"),
        ps_detail,
    )

    # 10. JDK version (project-aware instead of hardcoded Java 8)
    cwd_stack = detect_repo_stack(os.getcwd())
    expected_java_major = cwd_stack.get("java_major") if cwd_stack.get("is_java_project") else None
    expected_java_ver = cwd_stack.get("java_version") if cwd_stack.get("is_java_project") else None
    expected_java_src = cwd_stack.get("java_version_source") or "unknown"

    no_java_label = t("core.doctor.java_not_detected", "java command not detected")
    jdk_status = "INFO"
    jdk_raw = no_java_label
    jdk_available = False
    detected_major = None
    is_java8 = False
    matches_project = None
    try:
        r = subprocess.run(["java", "-version"], capture_output=True, text=True)
        out = r.stdout + r.stderr
        first_line = out.splitlines()[0] if out.splitlines() else "Unknown"
        jdk_raw = first_line
        jdk_available = True
        detected_major = parse_java_major(first_line)
        is_java8 = detected_major == 8

        if expected_java_major is not None:
            matches_project = detected_major == expected_java_major
            if matches_project:
                jdk_status = "OK"
                add_check(
                    "jdk",
                    "runtime",
                    "OK",
                    t("core.doctor.label_jdk_current", "Current JDK version"),
                    t(
                        "core.doctor.jdk_match_detail",
                        "{version} (matches project JDK {expected}, source: {source})",
                        version=first_line,
                        expected=expected_java_ver or expected_java_major,
                        source=expected_java_src,
                    ),
                )
            else:
                add_check(
                    "jdk",
                    "runtime",
                    "INFO",
                    t("core.doctor.label_jdk_default", "System default JDK"),
                    t(
                        "core.doctor.jdk_mismatch_detail",
                        "{version} (project expects JDK {expected} [source: {source}]; agent-verify will auto-locate)",
                        version=first_line,
                        expected=expected_java_ver or expected_java_major,
                        source=expected_java_src,
                    ),
                )
        else:
            jdk_status = "OK" if detected_major is not None else "INFO"
            add_check(
                "jdk",
                "runtime",
                jdk_status,
                t("core.doctor.label_jdk_default", "System default JDK"),
                first_line,
            )
    except Exception:
        add_check(
            "jdk",
            "runtime",
            "INFO",
            t("core.doctor.label_jdk_env", "JDK environment"),
            no_java_label,
        )
    jdk_info = {
        "status": jdk_status,
        "available": jdk_available,
        "raw_version": jdk_raw,
        "detected_major": detected_major,
        "expected_version": expected_java_ver,
        "expected_major": expected_java_major,
        "expected_source": expected_java_src if expected_java_major is not None else None,
        "matches_project": matches_project,
        "is_java8": is_java8,
    }

    summary_counts = {"ok": 0, "warn": 0, "fail": 0, "info": 0}
    for chk in checks:
        key = chk["status"].lower()
        if key in summary_counts:
            summary_counts[key] += 1

    return {
        "version": VERSION,
        "base_dir": BASE_DIR,
        "all_ok": all_ok,
        "summary": summary_counts,
        "python": python_info,
        "git": git_info,
        "hooks_path": hooks_path_info,
        "hooks_shims": hooks_shims_info,
        "packs": packs,
        "cli_tools": cli_tools,
        "agents": agents,
        "verify_gate": verify_gate_info,
        "precommit_warn_gate": precommit_warn_info,
        "audit_dir": audit_dir_info,
        "hook_latency": hook_latency,
        "effective_config": effective_config,
        "prompt_store": prompt_store,
        "jdk": jdk_info,
        "checks": checks,
    }


def format_doctor_text(report: Dict[str, Any]) -> str:
    """Format doctor diagnostics into the standard terminal output."""
    lines: List[str] = [
        "======================================================================",
        t(
            "core.doctor.header",
            "  🏥 AI Local Guard (ai-guard v{version}) Environment Health Diagnostics",
            version=report["version"],
        ),
        "======================================================================",
    ]

    py = report["python"]
    if py["status"] == "OK":
        lines.append(
            t("core.doctor.fmt_python_ok", "  [OK] Python runtime: {version} (>= 3.7)", version=py["version"])
        )
    else:
        lines.append(
            t(
                "core.doctor.fmt_python_fail",
                "  [FAIL] Python runtime: {version} (requires >= 3.7)",
                version=py["version"],
            )
        )

    git_info = report["git"]
    if git_info["status"] == "OK":
        lines.append(
            t("core.doctor.fmt_git_ok", "  [OK] Git environment: {version}", version=git_info["version"])
        )
    else:
        lines.append(
            t(
                "core.doctor.fmt_git_fail",
                "  [FAIL] Git environment error: {version}",
                version=git_info["version"],
            )
        )

    hp = report["hooks_path"]
    if hp["locked"]:
        lines.append(
            t(
                "core.doctor.fmt_hooks_path_ok",
                "  [OK] Global core.hooksPath locked: {current}",
                current=hp["current"],
            )
        )
    else:
        lines.append(
            t(
                "core.doctor.fmt_hooks_path_warn",
                "  [WARN] Global core.hooksPath is '{current}', recommended: '{expected}'",
                current=hp["current"],
                expected=hp["expected"],
            )
        )

    hs = report["hooks_shims"]
    if hs["status"] != "FAIL":
        lines.append(
            t(
                "core.doctor.fmt_hooks_shims_ok",
                "  [OK] Hook forwarding shims complete: {executable}/{total} hooks executable",
                executable=hs["executable"],
                total=hs["total"],
            )
        )
    else:
        lines.append(
            t("core.doctor.fmt_hooks_dir_fail", "  [FAIL] Hooks directory missing: {path}", path=hs["hooks_dir"])
        )

    for p in report["packs"]:
        lines.append(
            t(
                "core.doctor.fmt_pack_ok",
                "  [OK] Rule pack loaded: {name} [{scope}] ({count} rules)",
                name=p["name"],
                scope=p["scope"],
                count=p["rule_count"],
            )
        )

    for tool in report["cli_tools"]:
        if tool["executable"]:
            lines.append(t("core.doctor.fmt_cli_ok", "  [OK] CLI ready: {name}", name=tool["name"]))
        elif tool["exists"]:
            lines.append(
                t(
                    "core.doctor.fmt_cli_warn",
                    "  [WARN] CLI missing executable permission: {path}",
                    path=tool["path"],
                )
            )
        else:
            lines.append(
                t("core.doctor.fmt_cli_info", "  [INFO] CLI not deployed: {name}", name=tool["name"])
            )

    for ag in report["agents"]:
        for item in (ag["hooks"], ag["rules"]):
            lines.append(f"  [{item['status']}] {item['label']}: {item['detail']}")

    vg = report["verify_gate"]
    lines.append(
        t(
            "core.doctor.fmt_verify_gate",
            "  [INFO] pre-push local verify gate: {mode} (options: warn / error / off)",
            mode=vg["mode"],
        )
    )

    pwg = report.get("precommit_warn_gate")
    if pwg:
        lines.append(
            t(
                "core.doctor.fmt_precommit_warn_gate",
                "  [INFO] pre-commit WARN gate policy: {mode} (default warn=warn-only / error=block WARN until fixed or confirmed)",
                mode=pwg["mode"],
            )
        )

    ad = report["audit_dir"]
    if ad["writable"]:
        lines.append(
            t(
                "core.doctor.fmt_audit_dir_ok",
                "  [OK] Audit log directory ready (writable): {path}",
                path=ad["path"],
            )
        )
    else:
        lines.append(
            t(
                "core.doctor.fmt_audit_dir_fail",
                "  [FAIL] Audit log directory not writable: {path}",
                path=ad["path"],
            )
        )

    ps = report.get("prompt_store")
    if ps:
        if ps.get("exists") and ps.get("total_records", 0) > 0:
            lines.append(
                t(
                    "core.doctor.fmt_prompt_store_ok",
                    "  [OK] User prompt archive index: {total} records (retention {days}d · {path})",
                    total=ps["total_records"],
                    days=ps["retention_days"],
                    path=ps["prompts_dir"],
                )
            )
        else:
            lines.append(
                t(
                    "core.doctor.fmt_prompt_store_info",
                    "  [INFO] User prompt archive index: not synced (run guard-prompts sync · {path})",
                    path=ps["prompts_dir"],
                )
            )

    hl = report.get("hook_latency")
    if hl:
        if hl.get("budget_exceeded"):
            lines.append(
                t(
                    "core.doctor.fmt_hook_latency_warn",
                    "  [WARN] Hook latency budget exceeded: PostToolUse p95={p95}ms > {budget}ms",
                    p95=hl["post_tool_p95_ms"],
                    budget=int(hl["budget_ms"]),
                )
            )
        elif hl.get("samples", 0) > 0:
            lines.append(
                t(
                    "core.doctor.fmt_hook_latency_ok",
                    "  [OK] Hook latency budget: p50={p50}ms / p95={p95}ms ({samples} samples)",
                    p50=hl["p50_ms"],
                    p95=hl["p95_ms"],
                    samples=hl["samples"],
                )
            )

    ec = report.get("effective_config")
    if ec:
        ec_parts = [
            f"packs={','.join(ec.get('packs', []))}",
            f"critical_paths={ec.get('critical_paths_count', 0)}",
        ]
        if ec.get("verify_modes"):
            ec_parts.append(f"verify={','.join(ec['verify_modes'])}")
        if ec.get("toolchain"):
            ec_parts.append(f"toolchain={','.join(sorted(ec['toolchain'].keys()))}")
        ec_parts.append(
            t(
                "core.doctor.config_sources",
                "sources: {sources}",
                sources=", ".join(ec.get("sources", ["defaults"])),
            )
        )
        lines.append(
            t(
                "core.doctor.fmt_effective_config",
                "  [INFO] Effective config: {summary}",
                summary=" | ".join(ec_parts),
            )
        )

    jdk = report["jdk"]
    no_java_label = t("core.doctor.java_not_detected", "java command not detected")
    jdk_has_java = jdk.get(
        "available",
        bool(jdk.get("raw_version")) and jdk.get("raw_version") != no_java_label,
    )
    if jdk.get("expected_major") is not None:
        exp_label = jdk.get("expected_version") or str(jdk["expected_major"])
        exp_src = jdk.get("expected_source") or "detected"
        if jdk.get("matches_project"):
            lines.append(
                t(
                    "core.doctor.fmt_jdk_ok_match",
                    "  [OK] Current JDK version: {version} (matches project JDK {expected}, source: {source})",
                    version=jdk["raw_version"],
                    expected=exp_label,
                    source=exp_src,
                )
            )
        elif jdk_has_java:
            lines.append(
                t(
                    "core.doctor.fmt_jdk_info_mismatch",
                    "  [INFO] System default JDK: {version} (project expects JDK {expected} [source: {source}]; agent-verify will auto-locate)",
                    version=jdk["raw_version"],
                    expected=exp_label,
                    source=exp_src,
                )
            )
        else:
            lines.append(
                t(
                    "core.doctor.fmt_jdk_info_missing_expected",
                    "  [INFO] java command not detected (project expects JDK {expected} [source: {source}])",
                    expected=exp_label,
                    source=exp_src,
                )
            )
    elif jdk_has_java:
        lines.append(
            t(
                "core.doctor.fmt_jdk_ok_default",
                "  [OK] System default JDK: {version}",
                version=jdk["raw_version"],
            )
        )
    else:
        lines.append(t("core.doctor.fmt_jdk_info_missing", "  [INFO] java command not detected"))

    lines.append("======================================================================")
    if report["all_ok"]:
        lines.append(
            t(
                "core.doctor.footer_all_ok",
                "  🎉 All core health checks passed! AI Local Guard is operating normally.",
            )
        )
    else:
        lines.append(
            t(
                "core.doctor.footer_has_issues",
                "  ⚠️ Issues detected; please review the items above.",
            )
        )
    return "\n".join(lines)


def inspect_repo_guard_status(repo_path: str) -> Dict[str, Any]:
    """Inspect read-only guard posture for a discovered or target repository."""
    abs_repo = os.path.abspath(repo_path)
    name = os.path.basename(abs_repo) or abs_repo
    exists = os.path.isdir(abs_repo)
    expected_hooks = os.path.join(BASE_DIR, "hooks")

    base_res: Dict[str, Any] = {
        "repo_path": abs_repo,
        "name": name,
        "exists": exists,
        "is_git_repo": False,
        "branch": "unknown",
        "is_temp_branch": False,
        "local_hooks_override": None,
        "verify_receipt": {"present": False, "matches_head": False},
        "stack": {"is_java_project": False},
    }
    if not exists:
        return base_res

    base_res["stack"] = detect_repo_stack(abs_repo)

    if not is_git_repo(abs_repo):
        return base_res

    base_res["is_git_repo"] = True

    try:
        br = run_git(abs_repo, ["rev-parse", "--abbrev-ref", "HEAD"])
        if br.returncode == 0 and br.stdout.strip():
            branch = br.stdout.strip()
            base_res["branch"] = branch
            if branch != "HEAD" and _TEMP_BRANCH_RE.match(branch):
                base_res["is_temp_branch"] = True
    except OSError as exc:
        fail_open("doctor.inspect_repo_branch", exc)

    try:
        lh = run_git(abs_repo, ["config", "--local", "core.hooksPath"])
        local_hp = lh.stdout.strip()
        if local_hp and os.path.abspath(local_hp) != os.path.abspath(expected_hooks):
            base_res["local_hooks_override"] = local_hp
    except OSError as exc:
        fail_open("doctor.inspect_repo_hooks_override", exc)

    try:
        gd = run_git(abs_repo, ["rev-parse", "--git-dir"])
        git_dir = gd.stdout.strip()
        if git_dir:
            if not os.path.isabs(git_dir):
                git_dir = os.path.join(abs_repo, git_dir)
            receipt_path = os.path.join(git_dir, ".ai_guard_verified")
            if os.path.isfile(receipt_path):
                with open(receipt_path, "r", encoding="utf-8") as fp:
                    data = json.load(fp)
                head_sha = run_git(abs_repo, ["rev-parse", "-q", "--verify", "HEAD"]).stdout.strip()
                head_tree = run_git(abs_repo, ["rev-parse", "-q", "--verify", "HEAD^{tree}"]).stdout.strip()
                matches = bool(
                    (head_tree and data.get("tree") == head_tree)
                    or (head_tree and data.get("worktree_tree") == head_tree)
                    or (head_sha and data.get("head") == head_sha)
                )
                base_res["verify_receipt"] = {
                    "present": True,
                    "matches_head": matches,
                    "mode": data.get("mode", ""),
                    "timestamp": data.get("timestamp", ""),
                    "test_classes": data.get("test_classes", []),
                    "executed_test_files": data.get("executed_test_files", []),
                }
    except (OSError, ValueError) as exc:
        fail_open("doctor.inspect_repo_receipt", exc)

    return base_res

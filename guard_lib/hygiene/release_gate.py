# -*- coding: utf-8 -*-
"""
Programmatic Release Gate, Rollback Snapshots & Safe Mode Checker (v3.1)
------------------------------------------------------------------------
Implements Notebook Dimension #8:
- Programmatic pre-release verification (git clean, verify receipt, version sync, static gate, safe mode)
- Automatic config snapshot retention for fast rollback
- Deterministic rollback plan generation
"""

import datetime
import hashlib
import json
import os
import re
from typing import Any, Dict, List, Optional, Set

from guard_lib.core.config import load_repo_config
from guard_lib.core.git_utils import is_git_repo, load_guardignore, run_git
from guard_lib.core.safe_mode import fail_open
from guard_lib.core.scanner import scan_directory
from guard_lib.hygiene.branch_ledger import check_branch_baseline

_CONFIG_FILENAME = ".ai-guard-release.json"
_MAX_SNAPSHOTS = 10
_MAX_SNAPSHOT_FILE_BYTES = 256 * 1024


def _get_release_store_dir(repo_path: str) -> str:
    if is_git_repo(repo_path):
        r = run_git(repo_path, ["rev-parse", "--git-dir"])
        git_dir = r.stdout.strip()
        if git_dir:
            if not os.path.isabs(git_dir):
                git_dir = os.path.join(repo_path, git_dir)
            return os.path.join(git_dir, ".ai_guard_releases")
    return os.path.join(repo_path, ".ai_guard_releases")


def load_release_config(repo_path: str) -> Dict[str, Any]:
    """Load merged release config from .ai-guard/config.json and legacy .ai-guard-release.json."""
    merged = load_repo_config(repo_path).get("release")
    return dict(merged) if isinstance(merged, dict) else {}


def detect_project_version(repo_path: str) -> Optional[str]:
    """Auto-detect project version from guard_lib/__init__.py, package.json, or root pom.xml."""
    init_py = os.path.join(repo_path, "guard_lib", "__init__.py")
    if os.path.isfile(init_py):
        try:
            with open(init_py, "r", encoding="utf-8", errors="ignore") as fp:
                m = re.search(r"""VERSION\s*=\s*["']([^"']+)["']""", fp.read())
                if m:
                    return m.group(1).strip()
        except OSError as exc:
            fail_open("release_gate.detect_version_init_py", exc)

    pkg_json = os.path.join(repo_path, "package.json")
    if os.path.isfile(pkg_json):
        try:
            with open(pkg_json, "r", encoding="utf-8", errors="ignore") as fp:
                data = json.load(fp)
            if isinstance(data, dict) and isinstance(data.get("version"), str):
                return data["version"].strip()
        except (OSError, ValueError) as exc:
            fail_open("release_gate.detect_version_pkg_json", exc)

    pom_xml = os.path.join(repo_path, "pom.xml")
    if os.path.isfile(pom_xml):
        try:
            with open(pom_xml, "r", encoding="utf-8", errors="ignore") as fp:
                raw = fp.read()
            no_parent = re.sub(r"<parent>[\s\S]*?</parent>", "", raw)
            no_deps = re.sub(r"<dependencies>[\s\S]*?</dependencies>", "", no_parent)
            m = re.search(r"<version>\s*([^<\s]+)\s*</version>", no_deps)
            if m:
                return m.group(1).strip()
        except OSError as exc:
            fail_open("release_gate.detect_version_pom_xml", exc)

    return None


def _list_snapshots(repo_path: str) -> List[Dict[str, Any]]:
    store = _get_release_store_dir(repo_path)
    if not os.path.isdir(store):
        return []
    files = sorted(
        f for f in os.listdir(store) if f.endswith(".json") and not f.startswith(".")
    )
    items: List[Dict[str, Any]] = []
    for fn in files:
        full = os.path.join(store, fn)
        try:
            with open(full, "r", encoding="utf-8") as fp:
                data = json.load(fp)
            data["_path"] = full
            items.append(data)
        except (OSError, ValueError) as exc:
            fail_open(f"release_gate.read_snapshot:{fn}", exc)
    return items


def save_release_snapshot(repo_path: str, label: Optional[str] = None) -> Dict[str, Any]:
    """Save current commit, version, and configured snapshot files for rollback."""
    abs_repo = os.path.abspath(repo_path)
    cfg = load_release_config(abs_repo)
    store = _get_release_store_dir(abs_repo)
    os.makedirs(store, exist_ok=True)

    is_git = is_git_repo(abs_repo)
    sha = run_git(abs_repo, ["rev-parse", "HEAD"]).stdout.strip() if is_git else ""
    branch = run_git(abs_repo, ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip() if is_git else ""
    version = detect_project_version(abs_repo) or ""
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_label = re.sub(r"[^a-zA-Z0-9._-]+", "-", (label or version or "snapshot")).strip("-") or "snapshot"

    snapshot_targets = cfg.get("snapshot_files") or []
    if not snapshot_targets:
        for default_f in ("pom.xml", "package.json", "guard_lib/__init__.py", ".ai-guard-release.json"):
            if os.path.isfile(os.path.join(abs_repo, default_f)):
                snapshot_targets.append(default_f)

    captured_files: Dict[str, Dict[str, Any]] = {}
    for rel_f in snapshot_targets:
        full_f = os.path.join(abs_repo, rel_f)
        if not os.path.isfile(full_f):
            continue
        try:
            with open(full_f, "rb") as fp:
                raw_bytes = fp.read()
            digest = hashlib.sha256(raw_bytes).hexdigest()
            entry: Dict[str, Any] = {"sha256": digest, "size": len(raw_bytes)}
            if len(raw_bytes) <= _MAX_SNAPSHOT_FILE_BYTES:
                entry["content"] = raw_bytes.decode("utf-8", errors="replace")
            captured_files[rel_f] = entry
        except OSError as exc:
            fail_open(f"release_gate.snapshot_file:{rel_f}", exc)

    snapshot = {
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "label": safe_label,
        "version": version,
        "sha": sha,
        "branch": branch,
        "files": captured_files,
    }
    snap_path = os.path.join(store, f"{ts}_{safe_label}.json")
    with open(snap_path, "w", encoding="utf-8") as fp:
        json.dump(snapshot, fp, indent=2, ensure_ascii=False)

    # Prune old snapshots beyond _MAX_SNAPSHOTS
    existing = sorted(
        f for f in os.listdir(store) if f.endswith(".json") and not f.startswith(".")
    )
    if len(existing) > _MAX_SNAPSHOTS:
        for old_fn in existing[: len(existing) - _MAX_SNAPSHOTS]:
            try:
                os.remove(os.path.join(store, old_fn))
            except OSError as exc:
                fail_open(f"release_gate.prune_snapshot:{old_fn}", exc)

    snapshot["_path"] = snap_path
    return snapshot


def generate_rollback_plan(repo_path: str) -> Dict[str, Any]:
    """Generate deterministic rollback instructions from saved snapshots."""
    abs_repo = os.path.abspath(repo_path)
    snaps = _list_snapshots(abs_repo)
    if not snaps:
        return {
            "has_snapshot": False,
            "message": "暂无已保存的发布快照。请先在发版前执行 `guard-release snapshot --dir .`。",
        }

    latest = snaps[-1]
    prev = snaps[-2] if len(snaps) >= 2 else None
    target = prev or latest

    changed_config_files: List[str] = []
    if prev:
        prev_files = prev.get("files", {})
        curr_files = latest.get("files", {})
        for fname in sorted(set(prev_files.keys()) | set(curr_files.keys())):
            if prev_files.get(fname, {}).get("sha256") != curr_files.get(fname, {}).get("sha256"):
                changed_config_files.append(fname)

    commands = []
    if target.get("sha"):
        commands.append(f"git revert --no-edit {latest.get('sha')}  # 或查看差异: git diff {target['sha']}..HEAD")
        if changed_config_files:
            files_arg = " ".join(changed_config_files)
            commands.append(f"git checkout {target['sha']} -- {files_arg}")

    return {
        "has_snapshot": True,
        "latest": {k: v for k, v in latest.items() if k != "files" and k != "_path"},
        "rollback_target": {k: v for k, v in target.items() if k != "files" and k != "_path"},
        "changed_config_files": changed_config_files,
        "commands": commands,
    }


def run_release_checks(
    repo_path: str,
    expected_version: Optional[str] = None,
    strict: bool = True,
    enabled_packs: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """Run programmatic pre-release checks and return structured check results."""
    abs_repo = os.path.abspath(repo_path)
    cfg = load_release_config(abs_repo)
    is_git = is_git_repo(abs_repo)
    checks: List[Dict[str, Any]] = []

    def add_check(name: str, passed: bool, status: str, detail: str) -> None:
        checks.append(
            {"name": name, "passed": passed, "status": status, "detail": detail}
        )

    # 1. git_clean
    if is_git:
        st = run_git(abs_repo, ["status", "--porcelain"])
        dirty = [ln for ln in st.stdout.splitlines() if ln.strip()]
        if dirty:
            add_check("git_clean", False, "FAIL", f"工作区存在 {len(dirty)} 处未提交改动，发版前必须提交干净。")
        else:
            add_check("git_clean", True, "PASS", "工作区干净，无未提交改动。")
    else:
        add_check("git_clean", True, "SKIP", "当前目录非 Git 仓库，跳过工作区洁净检查。")

    # 2. verify_receipt
    has_pom = os.path.isfile(os.path.join(abs_repo, "pom.xml"))
    req_modes = cfg.get("require_verify_mode")
    if is_git and (has_pom or req_modes):
        r = run_git(abs_repo, ["rev-parse", "--git-dir"])
        git_dir = r.stdout.strip()
        if git_dir and not os.path.isabs(git_dir):
            git_dir = os.path.join(abs_repo, git_dir)
        receipt_path = os.path.join(git_dir, ".ai_guard_verified") if git_dir else ""
        head_sha = run_git(abs_repo, ["rev-parse", "-q", "--verify", "HEAD"]).stdout.strip()
        head_tree = run_git(abs_repo, ["rev-parse", "-q", "--verify", "HEAD^{tree}"]).stdout.strip()

        if not receipt_path or not os.path.isfile(receipt_path):
            add_check(
                "verify_receipt",
                False,
                "FAIL",
                "缺少本地验证凭证 (.git/.ai_guard_verified)，请先执行 `agent-verify --full-verify`（或 `--changed-tests`）。",
            )
        else:
            try:
                with open(receipt_path, "r", encoding="utf-8") as fp:
                    data = json.load(fp)
                tree_ok = bool(
                    (head_tree and data.get("tree") == head_tree)
                    or (head_tree and data.get("worktree_tree") == head_tree)
                    or (head_sha and data.get("head") == head_sha)
                )
                mode = data.get("mode", "")
                allowed_modes = req_modes or ["changed-tests", "full"]
                mode_ok = mode in allowed_modes
                if not tree_ok:
                    add_check(
                        "verify_receipt",
                        False,
                        "FAIL",
                        "本地验证凭证已过期（与当前 HEAD 代码树不匹配），请重新运行 `agent-verify`。",
                    )
                elif not mode_ok:
                    add_check(
                        "verify_receipt",
                        False,
                        "FAIL",
                        f"验证模式 '{mode}' 不满足发布要求 {allowed_modes}，请运行测试验证。",
                    )
                else:
                    add_check(
                        "verify_receipt",
                        True,
                        "PASS",
                        f"本地验证凭证有效 (mode={mode}, timestamp={data.get('timestamp', '-')})。",
                    )
            except Exception as e:
                add_check("verify_receipt", False, "FAIL", f"读取验证凭证失败: {e}")
    else:
        add_check("verify_receipt", True, "SKIP", "未配置强验证要求且非 Maven 仓库，跳过验证凭证核验。")

    # 3. version_sync
    detected_ver = detect_project_version(abs_repo)
    target_ver = expected_version or detected_ver
    version_files = list(cfg.get("version_files") or [])
    changelog = cfg.get("changelog_file")
    if changelog and changelog not in version_files:
        version_files.append(changelog)

    if target_ver and (version_files or expected_version):
        missing_in: List[str] = []
        for vf in version_files:
            full_vf = os.path.join(abs_repo, vf)
            if not os.path.isfile(full_vf):
                missing_in.append(f"{vf}(不存在)")
                continue
            try:
                with open(full_vf, "r", encoding="utf-8", errors="replace") as fp:
                    if target_ver not in fp.read():
                        missing_in.append(vf)
            except Exception:
                missing_in.append(vf)

        snaps = _list_snapshots(abs_repo)
        bump_failed = False
        if snaps and is_git:
            last_snap = snaps[-1]
            curr_sha = run_git(abs_repo, ["rev-parse", "-q", "--verify", "HEAD"]).stdout.strip()
            if (
                last_snap.get("version") == target_ver
                and last_snap.get("sha")
                and curr_sha
                and last_snap.get("sha") != curr_sha
            ):
                bump_failed = True

        if missing_in:
            add_check(
                "version_sync",
                False,
                "FAIL",
                f"目标版本 `{target_ver}` 未同步更新至以下文件: {', '.join(missing_in)}",
            )
        elif bump_failed:
            add_check(
                "version_sync",
                False,
                "FAIL",
                f"版本号 `{target_ver}` 与上次发版快照相同但提交已变化，请递增版本号后再发布。",
            )
        else:
            add_check(
                "version_sync",
                True,
                "PASS",
                f"版本号 `{target_ver}` 在所有声明文件与历史快照校验中保持一致。",
            )
    else:
        add_check("version_sync", True, "SKIP", "未指定 --version 且无 .ai-guard-release.json 版本文件清单。")

    # 4. static_scan
    ignore_patterns = load_guardignore(abs_repo)
    violations = scan_directory(
        abs_repo,
        ignore_patterns=ignore_patterns,
        enabled_packs=enabled_packs,
    )
    if strict:
        blocking = [v for v in violations if v.severity == "ERROR" or v.strict_upgrade]
    else:
        blocking = [v for v in violations if v.severity == "ERROR"]

    if blocking:
        sample = "; ".join(f"{v.rule_id}@{v.file_path}:{v.line_no}" for v in blocking[:3])
        add_check(
            "static_scan",
            False,
            "FAIL",
            f"静态扫描发现 {len(blocking)} 处阻断项 (如: {sample})。",
        )
    else:
        add_check("static_scan", True, "PASS", f"静态扫描通过 (告警 {len(violations)} 处非阻断)。")

    # 5. safe_mode_check
    safe_markers = cfg.get("safe_mode_markers") or []
    if safe_markers:
        missing_markers: List[str] = []
        for marker in safe_markers:
            if ":" in marker:
                rel_f, sym = marker.split(":", 1)
                full_f = os.path.join(abs_repo, rel_f)
                if not os.path.isfile(full_f):
                    missing_markers.append(marker)
                else:
                    try:
                        with open(full_f, "r", encoding="utf-8", errors="replace") as fp:
                            if sym not in fp.read():
                                missing_markers.append(marker)
                    except Exception:
                        missing_markers.append(marker)
            else:
                if not os.path.exists(os.path.join(abs_repo, marker)):
                    missing_markers.append(marker)
        if missing_markers:
            add_check(
                "safe_mode_check",
                False,
                "FAIL",
                f"兜底安全模式 / 灰度降级开关缺失: {', '.join(missing_markers)}",
            )
        else:
            add_check(
                "safe_mode_check",
                True,
                "PASS",
                f"已验证 {len(safe_markers)} 项安全模式/降级兜底标记完整存在。",
            )
    else:
        add_check("safe_mode_check", True, "SKIP", "未配置 safe_mode_markers 兜底标记清单。")

    # 6. branch_baseline (LSN-008: verify branch ledger parent baseline when tracked or enforced)
    if is_git:
        bl_res = check_branch_baseline(abs_repo)
        require_bl = bool(cfg.get("require_branch_baseline", False))
        if bl_res.get("disallowed_parent"):
            add_check("branch_baseline", False, "FAIL", str(bl_res.get("detail", "")))
        elif bl_res.get("ok"):
            add_check("branch_baseline", True, str(bl_res.get("status", "PASS")), str(bl_res.get("detail", "")))
        elif require_bl:
            add_check("branch_baseline", False, "FAIL", str(bl_res.get("detail", "")))
        else:
            add_check("branch_baseline", True, "SKIP", str(bl_res.get("detail", "")))
    else:
        add_check("branch_baseline", True, "SKIP", "当前目录非 Git 仓库，跳过分支基线检查。")

    overall_passed = all(c["passed"] for c in checks)
    return {
        "repo_path": abs_repo,
        "detected_version": detected_ver,
        "target_version": target_ver,
        "passed": overall_passed,
        "checks": checks,
    }

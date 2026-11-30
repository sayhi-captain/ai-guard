# -*- coding: utf-8 -*-
"""Git context, Java stack detection, and .guardignore path matching."""

import fnmatch
import os
import re
import subprocess
import sys
from typing import Any, Dict, List, Optional, Set, Tuple

from guard_lib import BASE_DIR
from guard_lib.core.safe_mode import fail_open

GLOBAL_TOOL_DIRS: Set[str] = {
    ".git", ".idea", ".vscode", "node_modules", ".gradle"
}

ROOT_BUILD_DIRS: Set[str] = {
    "target", "dist", "audit", "build", "out"
}

EMPTY_TREE_SHA = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"

_GIT_CONTEXT_CACHE: Dict[str, Dict[str, str]] = {}


def run_git(repo_path: str, args: List[str], text: bool = True) -> subprocess.CompletedProcess:
    """Run a git command scoped to repo_path via `git -C`."""
    return subprocess.run(
        ["git", "-C", repo_path] + args,
        capture_output=True,
        text=text,
    )


def is_git_repo(repo_path: str) -> bool:
    """Return True if repo_path is inside a Git work tree."""
    try:
        r = run_git(repo_path, ["rev-parse", "--is-inside-work-tree"], text=True)
        return r.returncode == 0 and r.stdout.strip() == "true"
    except OSError as exc:
        return bool(fail_open("git_utils.is_git_repo", exc, default=False))


def git_last_commit_ts(repo_path: str, rel_path: str = "") -> int:
    """Return UNIX timestamp of last git commit for repo or specific path, or 0 if unavailable."""
    args = ["log", "-1", "--format=%ct"]
    if rel_path:
        args.extend(["--", rel_path])
    try:
        res = run_git(repo_path, args, text=True)
        if res.returncode == 0 and res.stdout.strip().isdigit():
            return int(res.stdout.strip())
    except OSError as exc:
        return int(fail_open("git_utils.git_last_commit_ts", exc, default=0))
    return 0


def parse_unified_diff_hunks(diff_text: str) -> List[Dict[str, Any]]:
    """Parse unified diff text (-U0/-U3/...) into structured hunks with added/removed/context lines."""
    hunks: List[Dict[str, Any]] = []
    cur: Optional[Dict[str, Any]] = None
    new_ln = 0

    for raw in diff_text.splitlines():
        if raw.startswith("@@"):
            m = re.search(r"\+(\d+)(?:,(\d+))?", raw)
            if not m:
                cur = None
                continue
            new_ln = int(m.group(1))
            count = int(m.group(2)) if m.group(2) is not None else 1
            cur = {"start_new": new_ln, "count_new": count, "added": [], "removed": [], "context": []}
            hunks.append(cur)
            continue
        if cur is None:
            continue
        if raw.startswith("+++") or raw.startswith("---"):
            continue
        if raw.startswith("+"):
            cur["added"].append((new_ln, raw[1:]))
            new_ln += 1
        elif raw.startswith("-"):
            cur["removed"].append(raw[1:])
        elif raw.startswith(" "):
            cur["context"].append((new_ln, raw[1:]))
            new_ln += 1
    return hunks


def extract_diff_added_lines(diff_text: str) -> Set[int]:
    """Extract 1-based line numbers of added lines from unified diff (-U0/-U3/...)."""
    added: Set[int] = set()
    for h in parse_unified_diff_hunks(diff_text):
        if h["added"]:
            for ln, _txt in h["added"]:
                added.add(ln)
        elif h.get("count_new", 1) == 0 and h.get("start_new", 0) > 0:
            added.add(int(h["start_new"]))
    return added


def is_guard_fixture_path(path: str) -> bool:
    """Return True if path points inside java-ai-guard's own tests/fixtures directory."""
    if not path:
        return False
    guard_fixtures_dir = os.path.abspath(os.path.join(BASE_DIR, "tests", "fixtures"))
    try:
        abs_p = os.path.abspath(path)
        return abs_p == guard_fixtures_dir or abs_p.startswith(guard_fixtures_dir + os.sep)
    except (OSError, ValueError) as exc:
        return bool(fail_open("git_utils.is_guard_fixture_path", exc, default=False))


def get_git_context(repo_path: Optional[str] = None) -> Dict[str, str]:
    """获取指定 Git 仓库上下文 (带进程内缓存，使用 git -C 精准获取目标仓库信息)"""
    target_repo = os.path.abspath(repo_path) if repo_path else os.getcwd()
    if target_repo in _GIT_CONTEXT_CACHE:
        return _GIT_CONTEXT_CACHE[target_repo]

    ctx = {
        "repo_path": target_repo,
        "branch": "unknown",
        "commit_user": "unknown",
    }
    try:
        r = subprocess.run(
            ["git", "-C", target_repo, "rev-parse", "--show-toplevel"],
            capture_output=True,
        )
        if r.returncode == 0 and r.stdout.strip():
            ctx["repo_path"] = r.stdout.decode("utf-8", errors="replace").strip()
        b = subprocess.run(
            ["git", "-C", target_repo, "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
        )
        if b.returncode == 0 and b.stdout.strip():
            ctx["branch"] = b.stdout.decode("utf-8", errors="replace").strip()
        u = subprocess.run(
            ["git", "-C", target_repo, "config", "user.name"],
            capture_output=True,
        )
        if u.returncode == 0 and u.stdout.strip():
            ctx["commit_user"] = u.stdout.decode("utf-8", errors="replace").strip()
    except OSError as exc:
        fail_open("git_utils.get_git_context", exc)

    _GIT_CONTEXT_CACHE[target_repo] = ctx
    return ctx


def detect_git_conflict_state(repo_path: Optional[str] = None) -> Optional[str]:
    """
    实时检测当前 Git 工作区是否处于冲突解决或分支集成状态（不使用缓存，兼容 git worktree）。
    返回状态标识（如 MERGE_HEAD / REBASE_HEAD / REBASE / CHERRY_PICK_HEAD / REVERT_HEAD / UNMERGED_CONFLICT），
    若为正常状态则返回 None。
    """
    try:
        if repo_path:
            abs_p = os.path.abspath(repo_path)
            target_dir = os.path.dirname(abs_p) if os.path.isfile(abs_p) else abs_p
        else:
            target_dir = os.getcwd()

        r = subprocess.run(
            ["git", "-C", target_dir, "rev-parse", "--git-dir"],
            capture_output=True,
        )
        if r.returncode != 0 or not r.stdout.strip():
            return None

        git_dir_raw = r.stdout.decode("utf-8", errors="replace").strip()
        abs_git_dir = (
            git_dir_raw
            if os.path.isabs(git_dir_raw)
            else os.path.abspath(os.path.join(target_dir, git_dir_raw))
        )

        state_markers = (
            ("MERGE_HEAD", "MERGE_HEAD"),
            ("REBASE_HEAD", "REBASE_HEAD"),
            ("rebase-merge", "REBASE"),
            ("rebase-apply", "REBASE"),
            ("CHERRY_PICK_HEAD", "CHERRY_PICK_HEAD"),
            ("REVERT_HEAD", "REVERT_HEAD"),
        )
        for marker_name, state_label in state_markers:
            if os.path.exists(os.path.join(abs_git_dir, marker_name)):
                return state_label

        unmerged = subprocess.run(
            ["git", "-C", target_dir, "ls-files", "-u"],
            capture_output=True,
        )
        if unmerged.returncode == 0 and unmerged.stdout.strip():
            return "UNMERGED_CONFLICT"
    except OSError as exc:
        return fail_open("git_utils.detect_git_conflict_state", exc, default=None)
    return None


def is_merge_commit(commit_ref: str = "HEAD", repo_path: Optional[str] = None) -> bool:
    """判断指定提交是否为包含 2 个及以上父提交的合并提交。"""
    try:
        cmd_prefix = ["git"]
        if repo_path:
            abs_p = os.path.abspath(repo_path)
            target_dir = os.path.dirname(abs_p) if os.path.isfile(abs_p) else abs_p
            cmd_prefix.extend(["-C", target_dir])
        r = subprocess.run(
            cmd_prefix + ["rev-list", "--parents", "-n", "1", commit_ref],
            capture_output=True,
        )
        if r.returncode != 0:
            return False
        parts = r.stdout.decode("utf-8", errors="replace").strip().split()
        return len(parts) >= 3
    except OSError as exc:
        return bool(fail_open("git_utils.is_merge_commit", exc, default=False))


def parse_version_tuple(v_str: Optional[str]) -> Tuple[int, ...]:
    """将版本号文本解析为可比较的整型元组 (如 '2.1.7' -> (2, 1, 7))"""
    if not v_str:
        return ()
    parts = re.findall(r"\d+", v_str)
    return tuple(int(p) for p in parts)


def detect_repo_java_stack(repo_path: Optional[str] = None) -> Dict[str, Any]:
    """
    检测当前仓库的 Java 栈配置 (支持多模块向上查找 pom.xml，解析 JDK, Spring Boot, MP, Dubbo 版本)
    """
    info: Dict[str, Any] = {
        "is_java_project": False,
        "java_version": "1.8",
        "java_major": 8,
        "mybatis_plus_version": None,
        "mp_tuple": (3, 2, 0),
        "spring_boot_version": None,
        "boot_major": 2,
        "boot_minor": 1,
        "dubbo_version": None,
        "dubbo_tuple": (2, 7, 3),
    }
    target_dir = repo_path or os.getcwd()

    pom_file = os.path.join(target_dir, "pom.xml")
    if not os.path.isfile(pom_file):
        curr = target_dir
        for _ in range(4):
            parent = os.path.dirname(curr)
            if parent == curr:
                break
            cand = os.path.join(parent, "pom.xml")
            if os.path.isfile(cand):
                pom_file = cand
                break
            curr = parent

    if not os.path.isfile(pom_file):
        return info

    info["is_java_project"] = True
    try:
        with open(pom_file, "r", encoding="utf-8", errors="ignore") as fp:
            pom_content = fp.read()

        m_jv = re.search(
            r"<(?:java\.version|maven\.compiler\.source)>\s*([0-9\.]+)\s*<",
            pom_content,
        )
        if m_jv:
            jv_str = m_jv.group(1).strip()
            info["java_version"] = jv_str
            if jv_str.startswith("1."):
                info["java_major"] = int(jv_str.split(".")[1])
            else:
                try:
                    info["java_major"] = int(re.findall(r"\d+", jv_str)[0])
                except (ValueError, IndexError) as exc:
                    info["java_major"] = int(fail_open("git_utils.detect_java_major", exc, default=8))

        m_mp = re.search(
            r"<mybatis-plus(?:-boot-starter)?\.version>\s*([0-9\.]+)\s*<",
            pom_content,
        )
        if not m_mp:
            m_mp = re.search(
                r"<artifactId>mybatis-plus(?:-boot-starter)?</artifactId>\s*<version>\s*([0-9\.]+)\s*<",
                pom_content,
            )
        if m_mp:
            mp_str = m_mp.group(1).strip()
            info["mybatis_plus_version"] = mp_str
            info["mp_tuple"] = parse_version_tuple(mp_str)

        m_sb = re.search(r"<spring-boot\.version>\s*([0-9\.]+)\s*<", pom_content)
        if not m_sb:
            m_sb = re.search(
                r"<artifactId>spring-boot-starter-parent</artifactId>\s*<version>\s*([0-9\.]+)\s*<",
                pom_content,
            )
        if m_sb:
            sb_str = m_sb.group(1).strip()
            info["spring_boot_version"] = sb_str
            sb_t = parse_version_tuple(sb_str)
            if len(sb_t) >= 1:
                info["boot_major"] = sb_t[0]
            if len(sb_t) >= 2:
                info["boot_minor"] = sb_t[1]

        m_db = re.search(r"<dubbo\.version>\s*([0-9\.]+)\s*<", pom_content)
        if not m_db:
            m_db = re.search(
                r"<artifactId>dubbo</artifactId>\s*<version>\s*([0-9\.]+)\s*<",
                pom_content,
            )
        if m_db:
            db_str = m_db.group(1).strip()
            info["dubbo_version"] = db_str
            info["dubbo_tuple"] = parse_version_tuple(db_str)
    except OSError as exc:
        fail_open("git_utils.detect_repo_java_stack", exc)

    return info


def load_guardignore(repo_path: Optional[str] = None) -> List[str]:
    """
    加载 .guardignore 排除规则。
    1. 仓库级配置仅从 Git HEAD:.guardignore 读取，未跟踪文件不生效；
    2. 严格拦截并剔除 '*'、'**'、'*.*' 等全量通配排除规则。
    """
    raw_patterns = []
    global_ignore = os.path.join(BASE_DIR, ".guardignore")
    if os.path.isfile(global_ignore):
        try:
            with open(global_ignore, "r", encoding="utf-8", errors="ignore") as fp:
                for line in fp:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        raw_patterns.append(line)
        except OSError as exc:
            fail_open("git_utils.load_global_guardignore", exc)

    target_repo = repo_path or os.getcwd()
    try:
        r = subprocess.run(
            ["git", "-C", target_repo, "show", "HEAD:.guardignore"],
            capture_output=True,
        )
        if r.returncode == 0:
            content = r.stdout.decode("utf-8", errors="replace")
            for line in content.splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    raw_patterns.append(line)
        else:
            local_ignore = os.path.join(target_repo, ".guardignore")
            if os.path.isfile(local_ignore) and os.path.abspath(local_ignore) != os.path.abspath(global_ignore):
                print(
                    "[java-guard] ⚠️  [安全提示] 检测到未跟踪的仓库级 .guardignore 文件。为防范越权绕过，未提交至 Git 的规则不生效。",
                    file=sys.stderr,
                )
    except OSError as exc:
        fail_open("git_utils.load_repo_guardignore", exc)

    patterns = []
    for pat in raw_patterns:
        pat_clean = pat.strip()
        if pat_clean in {"*", "**", "*.*", "/*", "/**"}:
            print(
                f"[java-guard] ⚠️  [安全拦截] .guardignore 中严禁使用 '{pat_clean}' 通配符全量排除仓库文件，该规则已被自动作废。",
                file=sys.stderr,
            )
            continue
        patterns.append(pat)

    return patterns


def is_ignored(file_path: str, ignore_patterns: List[str], repo_root: Optional[str] = None) -> bool:
    """
    判断文件路径是否被 .guardignore 规则排除。
    支持以 '/' 开头锚定仓库根目录，避免误伤深层同名包或文件。
    """
    if not ignore_patterns:
        return False

    norm_path = file_path.replace("\\", "/")
    if repo_root:
        try:
            rel = os.path.relpath(file_path, repo_root).replace("\\", "/")
            if not rel.startswith("../"):
                norm_path = rel
        except ValueError as exc:
            fail_open("git_utils.is_ignored_relpath", exc)

    if norm_path.startswith("./"):
        norm_path = norm_path[2:]
    norm_path = norm_path.lstrip("/")
    root_rel = "/" + norm_path
    basename = os.path.basename(norm_path)

    for pat in ignore_patterns:
        pat = pat.replace("\\", "/").strip()
        if not pat or pat.startswith("#"):
            continue

        if pat in {"*", "**", "*.*", "/*", "/**"}:
            continue

        if pat.startswith("/"):
            if pat.endswith("/"):
                if root_rel.startswith(pat) or root_rel == pat.rstrip("/"):
                    return True
            else:
                if fnmatch.fnmatch(root_rel, pat) or root_rel == pat:
                    return True
        else:
            if pat.endswith("/"):
                dir_name = pat.rstrip("/")
                if f"/{dir_name}/" in f"/{norm_path}/" or norm_path == dir_name or norm_path.startswith(pat):
                    return True
            else:
                if fnmatch.fnmatch(basename, pat) or fnmatch.fnmatch(norm_path, pat):
                    return True

    return False

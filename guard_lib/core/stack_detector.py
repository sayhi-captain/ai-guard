# -*- coding: utf-8 -*-
"""
Multi-Language Repository Stack Detector
----------------------------------------
Automatically detects repository languages, build tools, runtime versions, and
framework metadata (Java/Maven/Gradle, Node/TypeScript, Python, Go, Rust) with
project-level overrides from `.ai-guard/config.json` (`toolchain`).

Priority order:
  1. Explicit project config (`.ai-guard/config.json` -> `toolchain`)
  2. Project build manifests (`pom.xml`, `build.gradle(.kts)`, `package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`)
  3. Runtime version dotfiles (`.java-version`, `.sdkmanrc`, `.tool-versions`, `.nvmrc`, `.python-version`, `rust-toolchain.toml`)
  4. Unknown (`None`) — never blindly assumes JDK 1.8 for modern projects
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from guard_lib.core.config import UNIFIED_CONFIG_REL, load_repo_config
from guard_lib.core.safe_mode import fail_open


def parse_version_tuple(v_str: Optional[str]) -> Tuple[int, ...]:
    """Parse a version string into a comparable integer tuple (e.g. '2.1.7' -> (2, 1, 7))."""
    if not v_str:
        return ()
    parts = re.findall(r"\d+", str(v_str))
    return tuple(int(p) for p in parts)


def parse_java_major(raw: Optional[str]) -> Optional[int]:
    """
    Parse a Java/JDK version string into its major integer version.
    Examples:
      '1.8', '1.8.0_462', 'VERSION_1_8' -> 8
      '8', '8.0.392-tem', 'openjdk-8'   -> 8
      '11.0.21', 'temurin-17.0.9+9'     -> 11 / 17
      'openjdk version "21.0.2"'        -> 21
      '${java.version}'                 -> None
    """
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or "${" in text:
        return None

    # Quoted version inside `java -version` output: e.g. openjdk version "1.8.0_462" or "17.0.9"
    quoted = re.search(r'"([^"]+)"', text)
    if quoted:
        text = quoted.group(1).strip()

    # Gradle JavaVersion enum: VERSION_1_8 / VERSION_17
    m_enum = re.search(r"VERSION_(\d+)(?:_(\d+))?", text, re.IGNORECASE)
    if m_enum:
        first = int(m_enum.group(1))
        second = int(m_enum.group(2)) if m_enum.group(2) else None
        if first == 1 and second is not None:
            return second
        return first

    # Legacy 1.x format: 1.8, 1.8.0_462, 1.7
    m_legacy = re.search(r"(?:^|[^0-9])1\.(\d+)(?:[._\-+]|$)", text)
    if m_legacy:
        return int(m_legacy.group(1))

    # Modern major format: 8, 11, 17.0.9, temurin-21.0.2+13
    m_modern = re.search(r"(?:^|[^0-9])(\d{1,2})(?:[._\-+]|$)", text)
    if m_modern:
        val = int(m_modern.group(1))
        if val >= 5:
            return val
    return None


def _collect_upward_files(
    start_dir: str,
    filenames: Sequence[str],
    max_levels: int = 4,
) -> List[str]:
    """Collect matching files starting at `start_dir` and walking upward up to `max_levels`."""
    found: List[str] = []
    seen = set()
    curr = os.path.abspath(start_dir)
    for level in range(max_levels + 1):
        for fn in filenames:
            cand = os.path.join(curr, fn)
            if os.path.isfile(cand) and cand not in seen:
                seen.add(cand)
                found.append(cand)
        if level == max_levels:
            break
        parent = os.path.dirname(curr)
        if parent == curr:
            break
        curr = parent
    return found


def _read_text(path: str, ctx: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fp:
            return fp.read()
    except OSError as exc:
        fail_open(ctx, exc)
        return ""


def _resolve_maven_prop(value: str, props: Dict[str, str]) -> str:
    """Resolve simple `${prop}` references against collected `<properties>`."""
    curr = value.strip()
    for _ in range(4):
        m = re.fullmatch(r"\$\{([A-Za-z0-9_.\-]+)\}", curr)
        if not m:
            break
        ref = props.get(m.group(1))
        if not ref:
            break
        curr = ref.strip()
    return curr


def _extract_maven_metadata(pom_files: List[str]) -> Dict[str, Any]:
    """Parse Java, Spring Boot, Dubbo, and MyBatis-Plus versions across a POM hierarchy."""
    contents: List[Tuple[str, str]] = []
    props: Dict[str, str] = {}

    # Walk parent -> child so child properties override parent properties
    for pom_path in reversed(pom_files):
        raw = _read_text(pom_path, "stack_detector.read_pom")
        if not raw:
            continue
        cleaned = re.sub(r"<!--[\s\S]*?-->", "", raw)
        contents.append((pom_path, cleaned))
        for pm in re.finditer(r"<properties\b[^>]*>([\s\S]*?)</properties>", cleaned):
            block = pm.group(1)
            for kv in re.finditer(r"<([A-Za-z0-9_.\-]+)>\s*([^<\s][^<]*?)\s*</\1>", block):
                props[kv.group(1).strip()] = kv.group(2).strip()

    # Check child -> parent so module-specific declarations win over root parent
    contents.reverse()

    result: Dict[str, Any] = {
        "java_version": None,
        "java_major": None,
        "java_source": None,
        "spring_boot_version": None,
        "dubbo_version": None,
        "mybatis_plus_version": None,
    }

    java_prop_keys = (
        "maven.compiler.release",
        "java.version",
        "maven.compiler.source",
        "maven.compiler.target",
        "jdk.version",
    )

    for pom_path, cleaned in contents:
        if result["java_major"] is None:
            for key in java_prop_keys:
                m = re.search(rf"<{re.escape(key)}>\s*([^<\s]+)\s*</{re.escape(key)}>", cleaned)
                if m:
                    resolved = _resolve_maven_prop(m.group(1), props)
                    major = parse_java_major(resolved)
                    if major is not None:
                        result["java_version"] = resolved
                        result["java_major"] = major
                        result["java_source"] = os.path.basename(pom_path)
                        break

        if result["java_major"] is None:
            for plugin_m in re.finditer(
                r"<artifactId>\s*maven-compiler-plugin\s*</artifactId>[\s\S]{0,1200}?<configuration>([\s\S]{0,800}?)</configuration>",
                cleaned,
            ):
                cfg_block = plugin_m.group(1)
                for tag in ("release", "source", "target"):
                    tm = re.search(rf"<{tag}>\s*([^<\s]+)\s*</{tag}>", cfg_block)
                    if tm:
                        resolved = _resolve_maven_prop(tm.group(1), props)
                        major = parse_java_major(resolved)
                        if major is not None:
                            result["java_version"] = resolved
                            result["java_major"] = major
                            result["java_source"] = os.path.basename(pom_path)
                            break
                if result["java_major"] is not None:
                    break

        if result["spring_boot_version"] is None:
            m_sb = re.search(r"<spring-boot\.version>\s*([^<\s]+)\s*</spring-boot\.version>", cleaned)
            if not m_sb:
                m_sb = re.search(
                    r"<artifactId>\s*spring-boot-(?:starter-parent|dependencies)\s*</artifactId>\s*<version>\s*([^<\s]+)\s*</version>",
                    cleaned,
                )
            if m_sb:
                resolved = _resolve_maven_prop(m_sb.group(1), props)
                if parse_version_tuple(resolved):
                    result["spring_boot_version"] = resolved

        if result["dubbo_version"] is None:
            m_db = re.search(r"<dubbo\.version>\s*([^<\s]+)\s*</dubbo\.version>", cleaned)
            if not m_db:
                m_db = re.search(
                    r"<artifactId>\s*dubbo(?:-spring-boot-starter)?\s*</artifactId>\s*<version>\s*([^<\s]+)\s*</version>",
                    cleaned,
                )
            if m_db:
                resolved = _resolve_maven_prop(m_db.group(1), props)
                if parse_version_tuple(resolved):
                    result["dubbo_version"] = resolved

        if result["mybatis_plus_version"] is None:
            m_mp = re.search(
                r"<mybatis-plus(?:-boot-starter)?\.version>\s*([^<\s]+)\s*</mybatis-plus(?:-boot-starter)?\.version>",
                cleaned,
            )
            if not m_mp:
                m_mp = re.search(
                    r"<artifactId>\s*mybatis-plus(?:-boot-starter)?\s*</artifactId>\s*<version>\s*([^<\s]+)\s*</version>",
                    cleaned,
                )
            if m_mp:
                resolved = _resolve_maven_prop(m_mp.group(1), props)
                if parse_version_tuple(resolved):
                    result["mybatis_plus_version"] = resolved

    return result


def _extract_gradle_metadata(gradle_files: List[str]) -> Dict[str, Any]:
    """Parse Java and Spring Boot / Dubbo / MyBatis-Plus versions from Gradle build scripts."""
    result: Dict[str, Any] = {
        "java_version": None,
        "java_major": None,
        "java_source": None,
        "spring_boot_version": None,
        "dubbo_version": None,
        "mybatis_plus_version": None,
    }

    java_patterns = (
        r"JavaLanguageVersion\.of\(\s*['\"]?([0-9._]+)['\"]?\s*\)",
        r"jvmToolchain\(\s*['\"]?([0-9._]+)['\"]?\s*\)",
        r"options\.release(?:\.set)?\s*(?:=|\()\s*([0-9]+)",
        r"(?:sourceCompatibility|targetCompatibility)\s*=?\s*(?:JavaVersion\.)?([A-Za-z0-9_.'\"]+)",
    )

    for gpath in gradle_files:
        raw = _read_text(gpath, "stack_detector.read_gradle")
        if not raw:
            continue
        cleaned = re.sub(r"/\*[\s\S]*?\*/", "", raw)
        cleaned = re.sub(r"//[^\n]*", "", cleaned)

        if result["java_major"] is None:
            for pat in java_patterns:
                m = re.search(pat, cleaned)
                if m:
                    candidate = m.group(1).strip().strip("'\"")
                    major = parse_java_major(candidate)
                    if major is not None:
                        result["java_version"] = "1.8" if candidate.upper() == "VERSION_1_8" else (
                            str(major) if candidate.upper().startswith("VERSION_") else candidate
                        )
                        result["java_major"] = major
                        result["java_source"] = os.path.basename(gpath)
                        break

        if result["spring_boot_version"] is None:
            m_sb = re.search(
                r"""org\.springframework\.boot['"]\s*\)?\s*version\s*['"]([0-9.]+)['"]""",
                cleaned,
            )
            if not m_sb:
                m_sb = re.search(
                    r"""org\.springframework\.boot:spring-boot[^:'"]*:([0-9.]+)""",
                    cleaned,
                )
            if m_sb:
                result["spring_boot_version"] = m_sb.group(1)

        if result["dubbo_version"] is None:
            m_db = re.search(r"""org\.apache\.dubbo:dubbo[^:'"]*:([0-9.]+)""", cleaned)
            if m_db:
                result["dubbo_version"] = m_db.group(1)

        if result["mybatis_plus_version"] is None:
            m_mp = re.search(r"""com\.baomidou:mybatis-plus[^:'"]*:([0-9.]+)""", cleaned)
            if m_mp:
                result["mybatis_plus_version"] = m_mp.group(1)

    return result


def _extract_tool_version_from_dotfiles(
    start_dir: str,
    tool_key: str,
    dedicated_files: Sequence[str],
) -> Tuple[Optional[str], Optional[str]]:
    """Read runtime version from dedicated dotfiles, `.sdkmanrc`, or `.tool-versions`."""
    for path in _collect_upward_files(start_dir, dedicated_files, max_levels=3):
        raw = _read_text(path, f"stack_detector.read_{tool_key}_dotfile").strip()
        for ln in raw.splitlines():
            line = ln.strip()
            if line and not line.startswith("#"):
                return line, os.path.basename(path)

    if tool_key == "java":
        for path in _collect_upward_files(start_dir, (".sdkmanrc",), max_levels=3):
            raw = _read_text(path, "stack_detector.read_sdkmanrc")
            m = re.search(r"^\s*java\s*=\s*([^\s#]+)", raw, re.MULTILINE)
            if m:
                return m.group(1).strip(), ".sdkmanrc"

    for path in _collect_upward_files(start_dir, (".tool-versions",), max_levels=3):
        raw = _read_text(path, "stack_detector.read_tool_versions")
        m = re.search(rf"^\s*{re.escape(tool_key)}\s+([^\s#]+)", raw, re.MULTILINE)
        if m:
            return m.group(1).strip(), ".tool-versions"

    return None, None


def _apply_java_framework_versions(
    info: Dict[str, Any],
    spring_boot: Optional[str] = None,
    dubbo: Optional[str] = None,
    mybatis_plus: Optional[str] = None,
) -> None:
    if spring_boot:
        sb_t = parse_version_tuple(spring_boot)
        if sb_t:
            info["spring_boot_version"] = str(spring_boot).strip()
            info["boot_major"] = sb_t[0]
            if len(sb_t) >= 2:
                info["boot_minor"] = sb_t[1]
    if dubbo:
        db_t = parse_version_tuple(dubbo)
        if db_t:
            info["dubbo_version"] = str(dubbo).strip()
            info["dubbo_tuple"] = db_t
    if mybatis_plus:
        mp_t = parse_version_tuple(mybatis_plus)
        if mp_t:
            info["mybatis_plus_version"] = str(mybatis_plus).strip()
            info["mp_tuple"] = mp_t


def detect_repo_stack(repo_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Detect languages, build tools, runtime versions, and framework metadata for a repository.
    Explicit overrides in `.ai-guard/config.json` (`toolchain`) always take highest priority.
    """
    target_dir = os.path.abspath(repo_path or os.getcwd())
    languages: List[str] = []
    build_tools: List[str] = []
    toolchain_sources: Dict[str, str] = {}

    info: Dict[str, Any] = {
        "languages": languages,
        "primary_language": "unknown",
        "build_tools": build_tools,
        "is_java_project": False,
        "java_version": None,
        "java_major": None,
        "java_version_source": "unknown",
        "java_strict": None,
        "mybatis_plus_version": None,
        "mp_tuple": None,
        "spring_boot_version": None,
        "boot_major": None,
        "boot_minor": None,
        "dubbo_version": None,
        "dubbo_tuple": None,
        "node_version": None,
        "node_package_manager": None,
        "python_version": None,
        "python_test_runner": None,
        "go_version": None,
        "rust_version": None,
        "toolchain_sources": toolchain_sources,
    }

    if not os.path.isdir(target_dir):
        return info

    # 1. Java (Maven / Gradle / Version dotfiles)
    pom_files = _collect_upward_files(target_dir, ("pom.xml",), max_levels=4)
    gradle_files = _collect_upward_files(
        target_dir,
        ("build.gradle", "build.gradle.kts"),
        max_levels=4,
    )
    has_gradle_settings = any(
        os.path.isfile(os.path.join(target_dir, fn))
        for fn in ("settings.gradle", "settings.gradle.kts")
    )
    has_gradle = bool(gradle_files) or has_gradle_settings

    if pom_files or has_gradle:
        info["is_java_project"] = True
        languages.append("java")
        if pom_files:
            build_tools.append("maven")
        if has_gradle:
            build_tools.append("gradle")

    if pom_files:
        mv = _extract_maven_metadata(pom_files)
        if mv["java_major"] is not None:
            info["java_version"] = mv["java_version"]
            info["java_major"] = mv["java_major"]
            info["java_version_source"] = mv["java_source"] or "pom.xml"
            toolchain_sources["java"] = info["java_version_source"]
        _apply_java_framework_versions(
            info,
            spring_boot=mv["spring_boot_version"],
            dubbo=mv["dubbo_version"],
            mybatis_plus=mv["mybatis_plus_version"],
        )

    if gradle_files:
        gv = _extract_gradle_metadata(gradle_files)
        if info["java_major"] is None and gv["java_major"] is not None:
            info["java_version"] = gv["java_version"]
            info["java_major"] = gv["java_major"]
            info["java_version_source"] = gv["java_source"] or "build.gradle"
            toolchain_sources["java"] = info["java_version_source"]
        _apply_java_framework_versions(
            info,
            spring_boot=None if info["spring_boot_version"] else gv["spring_boot_version"],
            dubbo=None if info["dubbo_version"] else gv["dubbo_version"],
            mybatis_plus=None if info["mybatis_plus_version"] else gv["mybatis_plus_version"],
        )

    if info["is_java_project"] and info["java_major"] is None:
        raw_df, df_src = _extract_tool_version_from_dotfiles(target_dir, "java", (".java-version",))
        if raw_df:
            major = parse_java_major(raw_df)
            if major is not None:
                info["java_version"] = raw_df
                info["java_major"] = major
                info["java_version_source"] = df_src or ".java-version"
                toolchain_sources["java"] = info["java_version_source"]

    # 2. Node / TypeScript / JavaScript
    pkg_json = os.path.join(target_dir, "package.json")
    has_tsconfig = os.path.isfile(os.path.join(target_dir, "tsconfig.json"))
    if os.path.isfile(pkg_json) or has_tsconfig:
        is_ts = has_tsconfig
        pkg_pm: Optional[str] = None
        if os.path.isfile(pkg_json):
            try:
                with open(pkg_json, "r", encoding="utf-8", errors="ignore") as fp:
                    pkg = json.load(fp)
                if isinstance(pkg, dict):
                    deps = {}
                    deps.update(pkg.get("dependencies") or {})
                    deps.update(pkg.get("devDependencies") or {})
                    if "typescript" in deps:
                        is_ts = True
                    engines = pkg.get("engines")
                    if isinstance(engines, dict) and isinstance(engines.get("node"), str):
                        info["node_version"] = engines["node"].strip()
                        toolchain_sources["node"] = "package.json"
                    raw_pm = pkg.get("packageManager")
                    if isinstance(raw_pm, str) and raw_pm.strip():
                        pm_name = raw_pm.strip().split("@", 1)[0].lower()
                        if pm_name in ("pnpm", "yarn", "npm", "bun"):
                            pkg_pm = pm_name
            except (OSError, ValueError) as exc:
                fail_open("stack_detector.read_package_json", exc)

        if not info["node_version"]:
            nv, nv_src = _extract_tool_version_from_dotfiles(target_dir, "nodejs", (".nvmrc", ".node-version"))
            if nv:
                info["node_version"] = nv
                toolchain_sources["node"] = nv_src or ".nvmrc"

        languages.append("typescript" if is_ts else "javascript")
        if pkg_pm:
            pm = pkg_pm
        elif os.path.isfile(os.path.join(target_dir, "pnpm-lock.yaml")):
            pm = "pnpm"
        elif os.path.isfile(os.path.join(target_dir, "yarn.lock")):
            pm = "yarn"
        elif os.path.isfile(os.path.join(target_dir, "bun.lockb")) or os.path.isfile(
            os.path.join(target_dir, "bun.lock")
        ):
            pm = "bun"
        else:
            pm = "npm"
        info["node_package_manager"] = pm
        build_tools.append(pm)

    # 3. Python
    py_markers = ("pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "pytest.ini", "Pipfile")
    if any(os.path.isfile(os.path.join(target_dir, m)) for m in py_markers):
        languages.append("python")
        pyproject_path = os.path.join(target_dir, "pyproject.toml")
        pyproject_text = _read_text(pyproject_path, "stack_detector.read_pyproject") if os.path.isfile(pyproject_path) else ""
        if pyproject_text:
            m_py = re.search(r"""requires-python\s*=\s*['"]([^'"]+)['"]""", pyproject_text)
            if m_py:
                info["python_version"] = m_py.group(1).strip()
                toolchain_sources["python"] = "pyproject.toml"
        if not info["python_version"]:
            pv, pv_src = _extract_tool_version_from_dotfiles(target_dir, "python", (".python-version",))
            if pv:
                info["python_version"] = pv
                toolchain_sources["python"] = pv_src or ".python-version"

        has_pytest_cfg = (
            os.path.isfile(os.path.join(target_dir, "pytest.ini"))
            or os.path.isfile(os.path.join(target_dir, "conftest.py"))
            or ("[tool.pytest" in pyproject_text)
        )
        if os.path.isfile(os.path.join(target_dir, "uv.lock")):
            info["python_test_runner"] = "uv"
            build_tools.append("uv")
        elif has_pytest_cfg:
            info["python_test_runner"] = "pytest"
            build_tools.append("pytest")
        else:
            info["python_test_runner"] = "unittest"
            build_tools.append("python")

    # 4. Go
    go_mod_path = os.path.join(target_dir, "go.mod")
    if os.path.isfile(go_mod_path):
        languages.append("go")
        build_tools.append("go")
        go_mod_text = _read_text(go_mod_path, "stack_detector.read_go_mod")
        m_go = re.search(r"^\s*go\s+([0-9]+\.[0-9]+(?:\.[0-9]+)?)", go_mod_text, re.MULTILINE)
        if m_go:
            info["go_version"] = m_go.group(1).strip()
            toolchain_sources["go"] = "go.mod"

    # 5. Rust
    cargo_path = os.path.join(target_dir, "Cargo.toml")
    if os.path.isfile(cargo_path):
        languages.append("rust")
        build_tools.append("cargo")
        cargo_text = _read_text(cargo_path, "stack_detector.read_cargo_toml")
        m_rs = re.search(r"""^\s*rust-version\s*=\s*['"]([^'"]+)['"]""", cargo_text, re.MULTILINE)
        if m_rs:
            info["rust_version"] = m_rs.group(1).strip()
            toolchain_sources["rust"] = "Cargo.toml"
        else:
            for tc_fn in ("rust-toolchain.toml", "rust-toolchain"):
                tc_path = os.path.join(target_dir, tc_fn)
                if os.path.isfile(tc_path):
                    tc_text = _read_text(tc_path, "stack_detector.read_rust_toolchain").strip()
                    m_ch = re.search(r"""channel\s*=\s*['"]([^'"]+)['"]""", tc_text)
                    if m_ch:
                        info["rust_version"] = m_ch.group(1).strip()
                    elif tc_text:
                        info["rust_version"] = tc_text.splitlines()[0].strip()
                    if info["rust_version"]:
                        toolchain_sources["rust"] = tc_fn
                    break

    # 6. Project-level explicit overrides from `.ai-guard/config.json` (`toolchain`)
    repo_cfg = load_repo_config(target_dir)
    toolchain_cfg = repo_cfg.get("toolchain") or {}
    if isinstance(toolchain_cfg, dict) and toolchain_cfg:
        java_cfg = toolchain_cfg.get("java")
        if isinstance(java_cfg, dict):
            info["is_java_project"] = True
            if "java" not in languages:
                languages.insert(0, "java")
            if java_cfg.get("version") is not None:
                v_str = str(java_cfg["version"]).strip()
                major = parse_java_major(v_str)
                if major is not None:
                    info["java_version"] = v_str
                    info["java_major"] = major
                    info["java_version_source"] = UNIFIED_CONFIG_REL
                    toolchain_sources["java"] = UNIFIED_CONFIG_REL
            if isinstance(java_cfg.get("strict"), bool):
                info["java_strict"] = java_cfg["strict"]
            _apply_java_framework_versions(
                info,
                spring_boot=java_cfg.get("spring_boot"),
                dubbo=java_cfg.get("dubbo"),
                mybatis_plus=java_cfg.get("mybatis_plus"),
            )

        node_cfg = toolchain_cfg.get("node")
        if isinstance(node_cfg, dict):
            if node_cfg.get("version") is not None:
                info["node_version"] = str(node_cfg["version"]).strip()
                toolchain_sources["node"] = UNIFIED_CONFIG_REL
            if node_cfg.get("package_manager"):
                info["node_package_manager"] = str(node_cfg["package_manager"]).strip().lower()

        py_cfg = toolchain_cfg.get("python")
        if isinstance(py_cfg, dict):
            if py_cfg.get("version") is not None:
                info["python_version"] = str(py_cfg["version"]).strip()
                toolchain_sources["python"] = UNIFIED_CONFIG_REL
            if py_cfg.get("test_runner"):
                info["python_test_runner"] = str(py_cfg["test_runner"]).strip().lower()

        go_cfg = toolchain_cfg.get("go")
        if isinstance(go_cfg, dict) and go_cfg.get("version") is not None:
            info["go_version"] = str(go_cfg["version"]).strip()
            toolchain_sources["go"] = UNIFIED_CONFIG_REL

        rust_cfg = toolchain_cfg.get("rust")
        if isinstance(rust_cfg, dict) and rust_cfg.get("version") is not None:
            info["rust_version"] = str(rust_cfg["version"]).strip()
            toolchain_sources["rust"] = UNIFIED_CONFIG_REL

    if languages:
        info["primary_language"] = languages[0]

    return info

# -*- coding: utf-8 -*-
"""
Locale Detection and Lazy Localization Engine (Python 3.7+, stdlib only)
------------------------------------------------------------------------
Keeps all core source code, rules, docs, and AI-facing messages in concise English
while rendering final human-facing outputs in the local machine's language (`zh` / `en`).

Locale detection precedence:
1. `AI_GUARD_LANG` environment variable (`zh` / `en` / `zh_CN` / `en_US`)
2. POSIX locale env vars (`LC_ALL`, `LC_MESSAGES`, `LANG`, `LANGUAGE`), skipping `C`/`POSIX`/`C.UTF-8`
3. Python `locale.getlocale()` (when inspecting the live process environment)
4. OS UI language probe (macOS `defaults read -g AppleLanguages`, Windows `GetUserDefaultUILanguage`), cached per process
5. Fallback: `"en"`
"""

import locale
import os
import re
import subprocess
import sys
from typing import Any, Dict, Mapping, Optional, Tuple

from guard_lib.core.safe_mode import fail_open

_POSIX_NEUTRAL = {"", "c", "posix", "c.utf-8", "c.utf8", "posix.utf-8", "posix.utf8"}
_OS_LANG_CACHE: Optional[str] = None
_APPLE_LANG_RE = re.compile(r'"([A-Za-z0-9_-]+)"')


def normalize_lang(raw: Optional[str]) -> Optional[str]:
    """Normalize a locale string to `'zh'`, `'en'`, or `None` if neutral/unset."""
    if not raw:
        return None
    cleaned = str(raw).strip().lower()
    if cleaned in _POSIX_NEUTRAL:
        return None
    primary = re.split(r"[:;,]", cleaned)[0].strip()
    if primary in _POSIX_NEUTRAL:
        return None
    base = re.split(r"[-_.]", primary)[0]
    if base == "zh":
        return "zh"
    if base in ("en", "ja", "ko", "fr", "de", "es", "pt", "ru", "it"):
        return "en"
    if len(base) >= 2 and base.isalpha():
        return "en"
    return None


def _probe_os_ui_lang() -> str:
    """Probe the OS UI language once per process (macOS / Windows) with fail-open fallback."""
    global _OS_LANG_CACHE
    if _OS_LANG_CACHE is not None:
        return _OS_LANG_CACHE

    detected = "en"
    if sys.platform == "darwin":
        try:
            proc = subprocess.run(
                ["defaults", "read", "-g", "AppleLanguages"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
                timeout=1.0,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout:
                m = _APPLE_LANG_RE.search(proc.stdout)
                if m:
                    norm = normalize_lang(m.group(1))
                    if norm:
                        detected = norm
        except (OSError, subprocess.SubprocessError) as exc:
            detected = fail_open("i18n.macos_probe", exc, default="en")
    elif sys.platform == "win32":
        try:
            import ctypes

            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            if (int(lang_id) & 0x3FF) == 0x04:
                detected = "zh"
        except (AttributeError, OSError, ValueError) as exc:
            detected = fail_open("i18n.win32_probe", exc, default="en")

    _OS_LANG_CACHE = detected
    return detected


def clear_locale_cache() -> None:
    """Reset cached OS language probe (primarily for unit tests)."""
    global _OS_LANG_CACHE
    _OS_LANG_CACHE = None


def detect_lang(
    env: Optional[Mapping[str, str]] = None,
    allow_os_probe: bool = True,
) -> str:
    """Detect effective output language (`'zh'` or `'en'`) for the local machine."""
    source = os.environ if env is None else env

    explicit = normalize_lang(source.get("AI_GUARD_LANG"))
    if explicit:
        return explicit

    for var_name in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        val = source.get(var_name)
        if not val:
            continue
        for token in str(val).split(":"):
            norm = normalize_lang(token)
            if norm:
                return norm

    if env is None:
        try:
            loc_code, _ = locale.getlocale()
            norm = normalize_lang(loc_code)
            if norm:
                return norm
        except (ValueError, locale.Error) as exc:
            fail_open("i18n.getlocale", exc)

    if allow_os_probe:
        return _probe_os_ui_lang()

    return "en"


def is_zh(lang: Optional[str] = None) -> bool:
    """Return True when the effective output language is Simplified Chinese."""
    if lang:
        return normalize_lang(lang) == "zh"
    return detect_lang() == "zh"


def _load_zh_module() -> Any:
    """Lazily import the Chinese localization catalog only when needed."""
    from guard_lib.core import i18n_zh

    return i18n_zh


def t(key: str, default_en: str = "", lang: Optional[str] = None, **kwargs: Any) -> str:
    """
    Translate a UI/CLI message key using the detected local language.
    On English machines, returns `default_en` without importing `i18n_zh`.
    """
    template = default_en or key
    if is_zh(lang):
        zh_mod = _load_zh_module()
        template = zh_mod.MESSAGES.get(key, template)
    if kwargs:
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return template
    return template


def localize_violation_fields(
    rule_id: str,
    message: str,
    fix: str,
    lang: Optional[str] = None,
) -> Tuple[str, str]:
    """Localize violation `message` and `fix_suggestion` for human-facing output."""
    if not is_zh(lang):
        return message, fix
    zh_mod = _load_zh_module()
    return zh_mod.localize_violation(rule_id, message, fix)


def localize_rule_meta(
    rule_id: str,
    name: str = "",
    summary: str = "",
    doc_fix: str = "",
    fix: str = "",
    lang: Optional[str] = None,
) -> Dict[str, str]:
    """Localize rule catalog metadata fields when the local machine language is Chinese."""
    result = {
        "name": name,
        "summary": summary,
        "doc_fix": doc_fix,
        "fix": fix,
    }
    if not is_zh(lang):
        return result
    zh_mod = _load_zh_module()
    return zh_mod.localize_rule_meta(rule_id, result)

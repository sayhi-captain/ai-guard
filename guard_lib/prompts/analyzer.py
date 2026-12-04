# -*- coding: utf-8 -*-
"""Deterministic signal classification, pure-stdlib clustering, and habit packet rendering."""

from collections import Counter, defaultdict
import datetime
import math
import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from guard_lib import BASE_DIR, VERSION
from guard_lib.core.audit_analytics import parse_since
from guard_lib.core.i18n import t
from guard_lib.packs import get_rule_catalog
from guard_lib.prompts.store import load_prompts

_NOISE_EXACT: Set[str] = {
    "好", "好的", "可以", "行", "行吧", "嗯", "嗯嗯", "继续", "开始", "执行",
    "确认", "同意", "收到", "明白", "了解", "谢谢", "感谢", "没问题", "通过",
    "开始吧", "继续吧", "做吧", "ok", "okay", "yes", "y", "no", "n", "go",
    "continue", "proceed", "lgtm", "thanks", "thank you", "done", "sure",
    "1", "2", "3", "4", "5",
}

_STRONG_CUES_CN: Tuple[str, ...] = (
    "不对", "错了", "搞错了", "理解错了", "不是这个", "不是这样", "不要再", "别再",
    "说了多少次", "之前说过", "上次说过", "回退", "撤回", "改回", "重做", "重新来",
    "为什么又", "怎么又", "严禁", "禁止", "绝对不要",
    "改动太大", "改动还是太大", "看不懂", "不要自己", "不允许", "不能把", "不要抢", "禁止缩进",
)
_STRONG_CUES_EN: Tuple[str, ...] = (
    "wrong", "not what i", "stop doing", "i already told", "revert", "undo",
    "roll back", "rollback", "never do",
)

_SOFT_CUES_CN: Tuple[str, ...] = (
    "不要", "别用", "别改", "别动", "不用", "先别", "必须", "一定要", "以后都",
    "每次都", "默认用", "统一用", "记住", "注意", "改成", "换成", "只要", "只需要",
    "先给方案", "先分析", "用中文", "简洁",
    "不够清晰", "不够直观", "不够通俗", "看不出来", "大白话", "精简报告",
    "直接去掉", "尽可能少", "不要改", "不要动", "能不改",
)
_SOFT_CUES_EN: Tuple[str, ...] = (
    "don't", "do not", "avoid", "never", "always", "must", "instead of",
    "prefer", "remember to", "make sure", "only change", "plan first",
)

_MUTATING_TOOLS: Set[str] = {
    "edit_file", "write_file", "run_command", "apply_patch", "shell",
    "exec_command", "bash", "write", "edit", "multiedit", "replace_file_content",
    "multi_replace_file_content", "write_to_file",
}

_CATEGORY_KEYWORDS: List[Tuple[str, Tuple[str, ...]]] = [
    (
        "java-legacy",
        (
            "java 8", "java8", "jdk8", "jdk 8", "junit 4", "junit4", "junit 5", "junit5",
            "javax", "jakarta", "dubbo", "mybatis", "for update", "transactional",
            "rollbackfor", "apollo", "rocketmq", "redis", "ttl", "simpledateformat",
            "var ", "stream.tolist", "list.of", "map.of",
        ),
    ),
    (
        "workflow",
        (
            "先给方案", "先分析", "plan", "不要直接改", "先确认", "只改", "范围",
            "单测", "测试", "mvn", "gradle", "commit", "提交", "push", "branch",
            "分支", "worktree", "回退", "回滚", "review",
        ),
    ),
    (
        "code-style",
        (
            "重复", "复用", "util", "helper", "注释", "命名", "格式", "css", "token",
            "硬编码", "fallback", "catch", "精简", "拆分", "重构", "不要加", "别删",
        ),
    ),
    (
        "communication",
        (
            "中文", "简洁", "别废话", "直接给", "解释", "不要总结", "列出来",
            "格式", "markdown", "表格", "不要猜测", "先问",
        ),
    ),
    (
        "tooling",
        (
            "hook", "mcp", "skill", "插件", "脚本", "cli", "权限", "端口",
            "docker", "ssh", "curl", "浏览器", "browser",
        ),
    ),
]

_CODE_FENCE_RE = re.compile(r"```[\s\S]*?```")
_URL_RE = re.compile(r"https?://\S+")
_PATH_RE = re.compile(r"(?:[A-Za-z]:)?(?:/[\w.\-]+)+(?::\d+(?:-\d+)?)?")
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_CJK_SEQ_RE = re.compile(r"[\u4e00-\u9fff]+")
_EN_WORD_RE = re.compile(r"[a-z][a-z0-9_]{1,}")

_TRANSLATION_HEAD_RE = re.compile(
    r"^(?:"
    r"中英文?互译|中英互译|翻译成中文|翻译为中文|翻译成英文|翻译为英文|转为中文|转为英文"
    r"|translate\s+(?:to|into)\b"
    r"|(?:请|帮我)?翻译(?:一下|成|为|下|这段|以下|下面)"
    r"|(?:请|帮我)?把[^，。；\n]{0,40}翻译(?:一下|成|为)"
    r")",
    re.IGNORECASE,
)
_SEPARATOR_LINE_RE = re.compile(r"^\s*---+\s*$", re.MULTILINE)
_BLOCKQUOTE_LINE_RE = re.compile(r"^\s*>.*$", re.MULTILINE)


def _is_translation_prompt(raw: str) -> bool:
    for line in (raw or "").splitlines():
        s = line.strip()
        if s:
            head = s[:80]
            return bool(_TRANSLATION_HEAD_RE.search(head))
    return False


def _extract_scoring_text(raw: str) -> str:
    """Keep user-authored prefix/instruction and drop pasted reports/code/quotes."""
    cleaned = _CODE_FENCE_RE.sub(" ", raw or "")
    m_sep = _SEPARATOR_LINE_RE.search(cleaned)
    if m_sep:
        prefix = cleaned[: m_sep.start()].strip()
        if len(re.sub(r"\s+", "", prefix)) >= 4:
            cleaned = prefix
    cleaned = _BLOCKQUOTE_LINE_RE.sub("", cleaned)

    lines = [ln for ln in cleaned.splitlines() if ln.strip()]
    if lines and len(_CJK_SEQ_RE.findall(lines[0])) >= 1 and sum(len(x) for x in _CJK_SEQ_RE.findall(lines[0])) >= 4:
        kept_lines = [lines[0]]
        for ln in lines[1:]:
            cjk_cnt = sum(len(x) for x in _CJK_SEQ_RE.findall(ln))
            if cjk_cnt == 0 and len(ln.strip()) >= 140:
                continue
            kept_lines.append(ln)
        cleaned = "\n".join(kept_lines)
    return cleaned.strip()


def _match_cues(lower_text: str, cues: Tuple[str, ...], is_ascii: bool) -> List[str]:
    matched: List[str] = []
    for cue in cues:
        if is_ascii:
            if re.search(r"(?<![a-z0-9_])" + re.escape(cue) + r"(?![a-z0-9_])", lower_text):
                matched.append(cue)
        else:
            if cue in lower_text:
                matched.append(cue)
    return matched


def _infer_categories(lower_text: str) -> List[str]:
    cats: List[str] = []
    for cat, kws in _CATEGORY_KEYWORDS:
        if any(kw in lower_text for kw in kws):
            cats.append(cat)
    return cats or ["general"]


def classify_prompt_signals(
    prompt_text: str,
    turn_index: int = 1,
    prev_tools: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Classify a single user prompt into noise, translation, correction score, and habit categories."""
    raw = (prompt_text or "").strip()
    norm_noise = re.sub(r"[\s。，！!？?,.~～]+", " ", raw.lower()).strip()

    is_noise = False
    if not norm_noise:
        is_noise = True
    elif len(norm_noise) <= 12 and norm_noise in _NOISE_EXACT:
        is_noise = True
    elif len(norm_noise) <= 3 and not any(ch.isdigit() is False and ord(ch) > 127 for ch in norm_noise):
        # Very short ASCII acknowledgements like "k", "ok", "y"
        if norm_noise in _NOISE_EXACT or len(norm_noise) <= 2:
            is_noise = True

    if not is_noise and _is_translation_prompt(raw):
        return {
            "is_noise": False,
            "is_translation": True,
            "correction_score": 0.0,
            "is_correction": False,
            "is_opening_constraint": False,
            "matched_cues": [],
            "categories": ["translation"],
        }

    scoring_text = _extract_scoring_text(raw) if not is_noise else ""
    lower_text = scoring_text.lower()
    matched_cues: List[str] = []
    score = 0.0

    if not is_noise:
        strong_hits = _match_cues(lower_text, _STRONG_CUES_CN, is_ascii=False) + _match_cues(
            lower_text, _STRONG_CUES_EN, is_ascii=True
        )
        soft_hits = _match_cues(lower_text, _SOFT_CUES_CN, is_ascii=False) + _match_cues(
            lower_text, _SOFT_CUES_EN, is_ascii=True
        )
        matched_cues = strong_hits + soft_hits
        score += 0.45 * len(strong_hits) + 0.25 * len(soft_hits)

        tools_lower = {str(t or "").strip().lower() for t in (prev_tools or []) if t}
        if turn_index > 1 and (tools_lower & _MUTATING_TOOLS) and len(scoring_text) <= 240 and matched_cues:
            score += 0.20

    score = round(min(1.0, score), 2)
    is_correction = (not is_noise) and (score >= 0.40)
    is_first_turn = int(turn_index or 1) == 1
    is_opening_constraint = is_first_turn and (not is_noise) and bool(matched_cues)
    categories = ["noise"] if is_noise else _infer_categories(lower_text)

    return {
        "is_noise": is_noise,
        "is_translation": False,
        "correction_score": score,
        "is_correction": is_correction,
        "is_opening_constraint": is_opening_constraint,
        "matched_cues": matched_cues[:10],
        "categories": categories,
    }


def _normalize_for_clustering(text: str) -> str:
    s = (text or "").lower()
    s = _CODE_FENCE_RE.sub(" ", s)
    s = _URL_RE.sub(" ", s)
    s = _PATH_RE.sub(" ", s)
    s = _INLINE_CODE_RE.sub(" ", s)
    s = re.sub(r"\d+", " ", s)
    s = re.sub(r"[^\w\u4e00-\u9fff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _tokenize_for_clustering(text: str) -> Counter:
    norm = _normalize_for_clustering(text)
    tokens: Counter = Counter()
    for seq in _CJK_SEQ_RE.findall(norm):
        if len(seq) == 1:
            tokens[seq] += 1
        else:
            for i in range(len(seq) - 1):
                tokens[seq[i : i + 2]] += 1
    for word in _EN_WORD_RE.findall(norm):
        if len(word) >= 2:
            tokens[word] += 1
    return tokens


def _cosine_sim(c1: Counter, n1: float, c2: Counter, n2: float) -> float:
    if n1 <= 0 or n2 <= 0:
        return 0.0
    if len(c1) > len(c2):
        c1, c2 = c2, c1
    dot = sum(v * c2.get(k, 0) for k, v in c1.items())
    return dot / (n1 * n2)


def _cluster_records(
    records: List[Dict[str, Any]],
    similarity_threshold: float = 0.42,
    min_tokens: int = 3,
    min_occurrences: int = 2,
    min_sessions: int = 1,
) -> List[Dict[str, Any]]:
    """Greedy pure-stdlib cosine similarity clustering on Chinese bigrams + English tokens."""
    clusters: List[Dict[str, Any]] = []

    for rec in records:
        vec = _tokenize_for_clustering(str(rec.get("prompt_text", "")))
        if sum(vec.values()) < min_tokens:
            continue
        norm = math.sqrt(sum(v * v for v in vec.values()))

        best_idx = -1
        best_sim = 0.0
        for idx, cl in enumerate(clusters):
            sim = _cosine_sim(vec, norm, cl["centroid"], cl["centroid_norm"])
            if sim >= similarity_threshold and sim > best_sim:
                best_sim = sim
                best_idx = idx

        if best_idx >= 0:
            cl = clusters[best_idx]
            cl["items"].append(rec)
            for tok, cnt in vec.items():
                cl["centroid"][tok] += cnt
            cl["centroid_norm"] = math.sqrt(sum(v * v for v in cl["centroid"].values()))
        else:
            clusters.append(
                {
                    "centroid": Counter(vec),
                    "centroid_norm": norm,
                    "items": [rec],
                }
            )

    results: List[Dict[str, Any]] = []
    for cl in clusters:
        items = cl["items"]
        sessions = {str(it.get("session_id", "")) for it in items if it.get("session_id")}
        if len(items) < min_occurrences or len(sessions) < min_sessions:
            continue
        repos = sorted({os.path.basename(it["repo_path"]) or it["repo_path"] for it in items if it.get("repo_path")})
        clients = sorted({str(it.get("client", "")) for it in items if it.get("client")})
        cat_counter: Counter = Counter()
        for it in items:
            for c in it.get("categories") or []:
                cat_counter[c] += 1
        avg_score = round(
            sum(float(it.get("correction_score", 0.0) or 0.0) for it in items) / len(items),
            2,
        )
        rep_item = max(items, key=lambda x: (float(x.get("correction_score", 0.0) or 0.0), -len(str(x.get("prompt_text", "")))))
        seen_snippets: Set[str] = set()
        samples: List[Dict[str, Any]] = []
        for it in sorted(items, key=lambda x: str(x.get("timestamp", "")), reverse=True):
            txt = str(it.get("prompt_text", "")).strip()
            snippet = txt[:180] + ("..." if len(txt) > 180 else "")
            if snippet in seen_snippets:
                continue
            seen_snippets.add(snippet)
            samples.append(
                {
                    "timestamp": it.get("timestamp", ""),
                    "client": it.get("client", ""),
                    "repo": os.path.basename(it.get("repo_path") or "") or "-",
                    "prev_tools": it.get("prev_tools") or [],
                    "score": it.get("correction_score", 0.0),
                    "snippet": snippet,
                }
            )
            if len(samples) >= 4:
                break

        rep_text = str(rep_item.get("prompt_text", "")).strip()
        results.append(
            {
                "count": len(items),
                "session_count": len(sessions),
                "avg_score": avg_score,
                "clients": clients,
                "repos": repos,
                "categories": [k for k, _ in cat_counter.most_common(3)],
                "representative": rep_text[:160] + ("..." if len(rep_text) > 160 else ""),
                "samples": samples,
            }
        )

    results.sort(key=lambda c: (-c["session_count"], -c["count"], -c["avg_score"]))
    return results


def analyze_prompts(
    since_str: Optional[str] = None,
    client: Optional[str] = None,
    repo: Optional[str] = None,
    prompts_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute aggregate statistics, weekly correction-rate trends, and repeated habit clusters."""
    since_cutoff = parse_since(since_str) if since_str else None
    records = load_prompts(
        since_cutoff=since_cutoff,
        client=client,
        repo=repo,
        include_noise=True,
        prompts_dir=prompts_dir,
    )

    non_noise = [r for r in records if not r.get("is_noise")]
    noise_count = len(records) - len(non_noise)
    translation_prompts = sum(1 for r in non_noise if r.get("is_translation"))
    effective_prompts = [r for r in non_noise if not r.get("is_translation")]
    corrections = [r for r in effective_prompts if r.get("is_correction")]
    opening_constraints = [r for r in effective_prompts if r.get("is_opening_constraint")]
    sessions = {
        (r.get("client", ""), r.get("session_id", ""))
        for r in records
        if r.get("session_id")
    }

    by_client: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"total": 0, "non_noise": 0, "translation": 0, "corrections": 0})
    by_repo: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"total": 0, "corrections": 0, "repo_path": ""})
    by_category: Counter = Counter()
    weekly: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"total": 0, "non_noise": 0, "corrections": 0})

    for r in records:
        cl = str(r.get("client", "unknown") or "unknown")
        by_client[cl]["total"] += 1
        is_eff = not r.get("is_noise") and not r.get("is_translation")
        if r.get("is_translation"):
            by_client[cl]["translation"] += 1
        elif is_eff:
            by_client[cl]["non_noise"] += 1
        if is_eff and r.get("is_correction"):
            by_client[cl]["corrections"] += 1

        rp = str(r.get("repo_path", "") or "")
        rp_key = rp or t("prompts.analyzer.unlinked_repo", "(unlinked repo)")
        by_repo[rp_key]["repo_path"] = rp
        by_repo[rp_key]["total"] += 1
        if is_eff and r.get("is_correction"):
            by_repo[rp_key]["corrections"] += 1

        if is_eff:
            for cat in r.get("categories") or ["general"]:
                if r.get("is_correction") or r.get("is_opening_constraint"):
                    by_category[cat] += 1

        ts = str(r.get("timestamp", "") or "")
        if len(ts) >= 10:
            try:
                dt = datetime.datetime.strptime(ts[:10], "%Y-%m-%d")
                iso_y, iso_w, _ = dt.isocalendar()
                wkey = f"{iso_y}-W{iso_w:02d}"
                weekly[wkey]["total"] += 1
                if is_eff:
                    weekly[wkey]["non_noise"] += 1
                if is_eff and r.get("is_correction"):
                    weekly[wkey]["corrections"] += 1
            except ValueError:
                pass

    weekly_trend = []
    for wk in sorted(weekly.keys()):
        item = weekly[wk]
        denom = item["non_noise"]
        rate = round((item["corrections"] / denom) * 100.0, 1) if denom > 0 else 0.0
        weekly_trend.append({"week": wk, **item, "correction_rate": rate})

    repo_rows = []
    for rp_key, info in by_repo.items():
        name = os.path.basename(rp_key) if info["repo_path"] else rp_key
        repo_rows.append(
            {
                "name": name or rp_key,
                "repo_path": info["repo_path"],
                "total": info["total"],
                "corrections": info["corrections"],
            }
        )
    repo_rows.sort(key=lambda x: (-x["corrections"], -x["total"], x["name"]))

    repeated_corrections = _cluster_records(
        corrections,
        similarity_threshold=0.42,
        min_tokens=3,
        min_occurrences=2,
        min_sessions=1,
    )
    repeated_opening_habits = _cluster_records(
        opening_constraints,
        similarity_threshold=0.42,
        min_tokens=3,
        min_occurrences=2,
        min_sessions=2,
    )

    top_corrections = sorted(
        corrections,
        key=lambda r: (-float(r.get("correction_score", 0.0) or 0.0), str(r.get("timestamp", ""))),
    )[:15]

    correction_rate = round((len(corrections) / len(effective_prompts)) * 100.0, 1) if effective_prompts else 0.0

    return {
        "version": VERSION,
        "since": since_str or "all",
        "cutoff": since_cutoff.strftime("%Y-%m-%d %H:%M:%S") if since_cutoff else None,
        "summary": {
            "total_prompts": len(records),
            "non_noise_prompts": len(effective_prompts),
            "translation_prompts": translation_prompts,
            "noise_prompts": noise_count,
            "sessions_count": len(sessions),
            "corrections_count": len(corrections),
            "correction_rate": correction_rate,
            "opening_constraints_count": len(opening_constraints),
            "repeated_correction_clusters": len(repeated_corrections),
            "repeated_opening_clusters": len(repeated_opening_habits),
        },
        "by_client": {k: dict(v) for k, v in sorted(by_client.items())},
        "by_repo": repo_rows[:20],
        "by_category": dict(by_category.most_common()),
        "weekly_trend": weekly_trend,
        "repeated_corrections": repeated_corrections,
        "repeated_opening_habits": repeated_opening_habits,
        "top_corrections": [
            {
                "timestamp": r.get("timestamp", ""),
                "client": r.get("client", ""),
                "repo": os.path.basename(r.get("repo_path") or "") or "-",
                "score": r.get("correction_score", 0.0),
                "categories": r.get("categories", []),
                "prev_tools": r.get("prev_tools", []),
                "matched_cues": r.get("matched_cues", []),
                "snippet": str(r.get("prompt_text", ""))[:220],
            }
            for r in top_corrections
        ],
    }


def format_stats_markdown(analysis: Dict[str, Any]) -> str:
    """Format prompt analytics summary into readable Markdown."""
    s = analysis.get("summary", {})
    lines: List[str] = [
        t(
            "prompts.analyzer.stats_title",
            "# AI Prompt & Correction Habit Stats (v{version})",
            version=VERSION,
        ),
        "",
        t(
            "prompts.analyzer.stats_scope",
            "- **Scope**: `--since {since}`",
            since=analysis.get("since", "all"),
        ),
        t(
            "prompts.analyzer.stats_effective",
            "- **Effective Prompts**: {effective} (total captured {total}, filtered short-ack noise {noise}, pure translation {translation}, across {sessions} sessions)",
            effective=s.get("non_noise_prompts", 0),
            total=s.get("total_prompts", 0),
            noise=s.get("noise_prompts", 0),
            translation=s.get("translation_prompts", 0),
            sessions=s.get("sessions_count", 0),
        ),
        t(
            "prompts.analyzer.stats_corrections",
            "- **Likely Corrections / Hard Constraints**: {count} (**Correction rate: {rate}%**)",
            count=s.get("corrections_count", 0),
            rate=s.get("correction_rate", 0.0),
        ),
        t(
            "prompts.analyzer.stats_opening",
            "- **Opening Constraints**: {count}",
            count=s.get("opening_constraints_count", 0),
        ),
        t(
            "prompts.analyzer.stats_clusters",
            "- **Repeated Candidate Clusters**: {corr_clusters} correction cluster(s) · {open_clusters} opening-habit cluster(s)",
            corr_clusters=s.get("repeated_correction_clusters", 0),
            open_clusters=s.get("repeated_opening_clusters", 0),
        ),
        "",
    ]

    by_client = analysis.get("by_client") or {}
    if by_client:
        lines.append(t("prompts.analyzer.section_by_client", "## 1. Breakdown by Client"))
        lines.append(
            t(
                "prompts.analyzer.table_by_client",
                "| Client | Effective | Total | Corrections |",
            )
        )
        lines.append("| :--- | :---: | :---: | :---: |")
        for cl, info in by_client.items():
            lines.append(
                f"| `{cl}` | {info.get('non_noise', 0)} | {info.get('total', 0)} | {info.get('corrections', 0)} |"
            )
        lines.append("")

    weekly = analysis.get("weekly_trend") or []
    if weekly:
        lines.append(t("prompts.analyzer.section_weekly", "## 2. Weekly Correction-Rate Trend"))
        lines.append(
            t(
                "prompts.analyzer.table_weekly",
                "| Week | Effective | Corrections | Rate |",
            )
        )
        lines.append("| :--- | :---: | :---: | :---: |")
        for w in weekly[-12:]:
            lines.append(
                f"| `{w['week']}` | {w['non_noise']} | {w['corrections']} | {w['correction_rate']}% |"
            )
        lines.append("")

    rep_corr = analysis.get("repeated_corrections") or []
    if rep_corr:
        lines.append(
            t(
                "prompts.analyzer.section_rep_corr",
                "## 3. Repeated Correction Clusters (>=2 occurrences)",
            )
        )
        for idx, cl in enumerate(rep_corr[:10], 1):
            lines.append(
                t(
                    "prompts.analyzer.rep_corr_row",
                    "{idx}. **[{count} hits / {sessions} sessions | avg score {avg_score}]** (`{categories}`): {representative}",
                    idx=idx,
                    count=cl["count"],
                    sessions=cl["session_count"],
                    avg_score=cl["avg_score"],
                    categories=", ".join(cl["categories"]),
                    representative=cl["representative"],
                )
            )
        lines.append("")

    rep_open = analysis.get("repeated_opening_habits") or []
    if rep_open:
        lines.append(
            t(
                "prompts.analyzer.section_rep_open",
                "## 4. Cross-Session Opening-Constraint Clusters (>=2 sessions)",
            )
        )
        for idx, cl in enumerate(rep_open[:10], 1):
            lines.append(
                t(
                    "prompts.analyzer.rep_open_row",
                    "{idx}. **[{count} hits / {sessions} sessions]** ({clients}): {representative}",
                    idx=idx,
                    count=cl["count"],
                    sessions=cl["session_count"],
                    clients=", ".join(cl["clients"]),
                    representative=cl["representative"],
                )
            )
        lines.append("")

    if not rep_corr and not rep_open:
        lines.append(
            t(
                "prompts.analyzer.no_clusters_hint",
                "No repeated correction clusters (>=2 hits) were grouped locally; run `guard-prompts packet` to export details for semantic clustering by AI.",
            )
        )

    return "\n".join(lines)


def _load_existing_rules_baseline() -> List[str]:
    """Summarize existing active rules so habit distillation never proposes duplicates."""
    lines: List[str] = []
    try:
        catalog = get_rule_catalog()
        for r in catalog:
            lines.append(f"- `{r['id']}` [{r['pack']}/{r['severity']}]: {r['name']}")
    except Exception:
        pass

    prompt_doc = os.path.join(BASE_DIR, "rules", "AGENTS-SYSTEM-PROMPT.md")
    if os.path.isfile(prompt_doc):
        try:
            with open(prompt_doc, "r", encoding="utf-8", errors="ignore") as fp:
                for raw in fp:
                    s = raw.strip()
                    if re.match(r"^\d+\.\s+\*\*", s):
                        lines.append(f"- [GlobalPrompt] {s[:140]}")
        except Exception:
            pass
    return lines


def render_habit_packet(
    analysis: Dict[str, Any],
    records: List[Dict[str, Any]],
    limit: int = 60,
) -> str:
    """Render a zero-dependency Markdown analysis packet for AI-assisted habit-to-rule distillation."""
    s = analysis.get("summary", {})
    capped_limit = max(5, min(int(limit or 60), 200))

    lines: List[str] = [
        f"# User Prompt Habit Mining & Rule Distillation Packet (v{VERSION})",
        "",
        "## 1. Dataset Overview",
        f"- **Time Window**: `{analysis.get('since', 'all')}`",
        f"- **Effective Prompts**: {s.get('non_noise_prompts', 0)} (translation: {s.get('translation_prompts', 0)}, sessions: {s.get('sessions_count', 0)}, corrections: {s.get('corrections_count', 0)}, correction rate: {s.get('correction_rate', 0.0)}%)",
        "- **Clients**: " + (
            ", ".join(f"`{k}`={v.get('non_noise', 0)}" for k, v in (analysis.get("by_client") or {}).items())
            or "none"
        ),
        "",
        "## 2. Active Rules Baseline (Do NOT Re-Propose Already Covered Rules)",
    ]

    baseline = _load_existing_rules_baseline()
    if baseline:
        lines.extend(baseline[:80])
    else:
        lines.append("- (No active rule baseline loaded)")

    lines.extend(["", "## 3. Locally Pre-Clustered Repeated Corrections / Opening Habits"])
    rep_corr = analysis.get("repeated_corrections") or []
    rep_open = analysis.get("repeated_opening_habits") or []
    if rep_corr:
        lines.append("### 3.1 Repeated Correction Clusters (>=2 occurrences)")
        for idx, cl in enumerate(rep_corr[:12], 1):
            lines.append(
                f"{idx}. **{cl['count']} hits ({cl['session_count']} sessions)** · categories `{', '.join(cl['categories'])}` · repos `{', '.join(cl['repos']) or '-'}`"
            )
            for smp in cl.get("samples", [])[:3]:
                tools = f" (prev_tools: `{', '.join(smp['prev_tools'])}`)" if smp.get("prev_tools") else ""
                lines.append(f"   - `[{smp['timestamp']} | {smp['client']}]`{tools}: {smp['snippet']}")
    if rep_open:
        lines.append("### 3.2 Cross-Session Opening Instructions (>=2 sessions)")
        for idx, cl in enumerate(rep_open[:10], 1):
            lines.append(f"{idx}. **{cl['count']} hits ({cl['session_count']} sessions)**: {cl['representative']}")
    if not rep_corr and not rep_open:
        lines.append("- (No >=2 lexical clusters found locally; synthesize semantic patterns from the high-signal samples below)")

    lines.extend(["", f"## 4. High-Signal Correction & Constraint Samples (Up to {capped_limit}, AI Replies Excluded)"])
    candidates = [
        r for r in records
        if not r.get("is_noise")
        and not r.get("is_translation")
        and (r.get("is_correction") or r.get("is_opening_constraint") or float(r.get("correction_score", 0.0) or 0.0) >= 0.25)
    ]
    if len(candidates) < min(15, capped_limit):
        # Include recent non-noise prompts so the LLM can also discover frequent question patterns
        seen_ids = {r.get("event_id") for r in candidates}
        for r in reversed(records):
            if not r.get("is_noise") and not r.get("is_translation") and r.get("event_id") not in seen_ids:
                candidates.append(r)
                seen_ids.add(r.get("event_id"))
            if len(candidates) >= capped_limit:
                break

    candidates.sort(
        key=lambda r: (
            -float(r.get("correction_score", 0.0) or 0.0),
            str(r.get("timestamp", "")),
        )
    )
    selected = candidates[:capped_limit]

    if not selected:
        lines.append("- (No user prompt samples match the current filters)")
    else:
        for idx, rec in enumerate(selected, 1):
            repo_name = os.path.basename(rec.get("repo_path") or "") or "-"
            tools = rec.get("prev_tools") or []
            tools_txt = f" | prev_tools=`{','.join(tools[:4])}`" if tools else ""
            cues = rec.get("matched_cues") or []
            cues_txt = f" | cues=`{','.join(cues[:3])}`" if cues else ""
            text_one_line = re.sub(r"\s+", " ", str(rec.get("prompt_text", "")).strip())
            if len(text_one_line) > 360:
                text_one_line = text_one_line[:360] + "..."
            lines.append(
                f"{idx}. `[{rec.get('timestamp', '')} | {rec.get('client', '')} | {repo_name} | score={rec.get('correction_score', 0.0)}{tools_txt}{cues_txt}]` {text_one_line}"
            )

    lines.extend(
        [
            "",
            "## 5. Distillation Instructions for AI",
            "Analyze the redacted user prompts and corrections above to distill durable engineering rules:",
            "1. **Deduplication & Evidence Bar**: Propose ONLY patterns **not already covered in Section 2** that appear **>= 2 times (or across >= 2 sessions)**; ignore one-off requests.",
            "2. **Route to Four Enforcement Tiers** (prefer deterministic guardrails; avoid bloating global prompts):",
            "   - **L1 Static Rule / Hook (`guard_lib/packs/` or `guard-agent-hook`)**: Mechanically checkable redlines via regex/command guards (0 token overhead, 100% enforced).",
            "   - **L2 On-Demand Skill (`SKILL.md`)**: Repeated multi-step workflows or troubleshooting playbooks (loaded only when needed).",
            "   - **L3 Repo-Local Rule (`AGENTS.md` / `.agents/rules/`)**: Architecture or domain conventions scoped to a single repository.",
            "   - **L4 Global Prompt (`AGENTS-SYSTEM-PROMPT.md`)**: Cross-repo collaboration habits that cannot be checked statically (max 1-2 sentences).",
            "3. **Output Format**: For each candidate rule, provide `[Candidate Name]`, `Evidence Count & Sample Excerpts`, `Target Tier (L1/L2/L3/L4)`, `Rule Text / Regex Suggestion`, and a ready-to-run command:",
            '   `guard-audit --record-lesson "<TAG>" "<one-line issue summary>" --scope common|team`',
            "4. **Output Language**: Deliver your final analysis summary and candidate rule proposals in the user's / local machine's language.",
        ]
    )
    return "\n".join(lines)

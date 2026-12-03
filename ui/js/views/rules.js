import { fetchRules } from "../api.js";
import {
  badgeForPack,
  badgeForSeverity,
  badgeForStatusCode,
  clearEl,
  copyText,
  h,
} from "../dom.js";

function buildRuleDetailNodes(ctx, rule, { inDrawer = false } = {}) {
  const m = rule.metrics || {};
  const packFlag = rule.pack ? ` --packs ${rule.pack}` : "";
  const cliCmd = `ai-guard --dir .${packFlag}`;
  const totalDev = (m.intercepts || 0) + (m.dev_bypasses || 0);
  const meterCls =
    m.status_code === "frozen_bypass"
      ? "progress-meter progress-meter-error"
      : m.status_code === "overly_strict"
        ? "progress-meter progress-meter-warn"
        : "progress-meter progress-meter-ok";

  return [
    h(
      "div",
      { className: "pill-row" },
      badgeForPack(rule.pack),
      badgeForSeverity(rule.severity),
      rule.is_frozen ? h("span", { className: "badge badge-frozen", text: "冻结红线" }) : null,
      rule.is_unsuppressible ? h("span", { className: "badge badge-error", text: "不可抑制" }) : null,
      h("span", { className: "badge badge-info", text: `检测: ${rule.detection_kind}` })
    ),
    h("p", { text: rule.name }),
    rule.incident_summary
      ? h(
          "div",
          null,
          h("div", { className: "card-subtitle", text: "事故 / 规范背景" }),
          h("p", { text: rule.incident_summary })
        )
      : null,
    h("div", { className: "card-subtitle", text: "标准修复建议" }),
    h("pre", { className: "code-block", text: rule.fix || "-" }),
    h(
      "div",
      { className: "kv-list" },
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: "适用文件" }),
        h("span", { className: "kv-val", text: (rule.file_types || []).join(", ") || "-" })
      ),
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: "strict 模式阻断" }),
        h("span", { className: "kv-val", text: rule.strict_upgrade ? "是" : "否 (仅提示)" })
      ),
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: "窗口拦截 / 业务绕过" }),
        h("span", { className: "kv-val", text: `${m.intercepts || 0} / ${m.dev_bypasses || 0} (${m.dev_bypass_rate || 0}%)` })
      ),
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: "健康态" }),
        badgeForStatusCode(m.status_code || "idle", m.status_label || "未触发")
      )
    ),
    totalDev > 0
      ? h("progress", { className: meterCls, value: m.dev_bypass_rate || 0, max: 100 })
      : null,
    h(
      "div",
      { className: "filter-strip" },
      h("button", {
        type: "button",
        className: "btn btn-primary btn-sm",
        text: "在审计页追溯命中记录",
        onClick: () => {
          if (inDrawer) {
            ctx.closeDrawer();
          }
          ctx.navigateToAuditRule(rule.id);
        },
      }),
      h("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        text: "复制扫描命令",
        onClick: () => copyText(cliCmd, "扫描命令"),
      })
    ),
  ];
}

function openRuleDrawer(ctx, rule) {
  ctx.openDrawer({
    kicker: `${rule.pack} · ${rule.category}${rule.incident_code ? ` · ${rule.incident_code}` : ""}`,
    title: rule.id,
    bodyNodes: buildRuleDetailNodes(ctx, rule, { inDrawer: true }),
  });
}

function sortRulesList(list, sortMode) {
  const copy = [...list];
  if (sortMode === "id") {
    copy.sort((a, b) => a.id.localeCompare(b.id));
    return copy;
  }
  if (sortMode === "severity") {
    copy.sort((a, b) => {
      const sa = a.severity === "ERROR" ? 0 : 1;
      const sb = b.severity === "ERROR" ? 0 : 1;
      if (sa !== sb) {
        return sa - sb;
      }
      return a.id.localeCompare(b.id);
    });
    return copy;
  }
  // Default: active-first
  copy.sort((a, b) => {
    const ma = a.metrics || {};
    const mb = b.metrics || {};
    const actA = (ma.intercepts || 0) + (ma.dev_bypasses || 0);
    const actB = (mb.intercepts || 0) + (mb.dev_bypasses || 0);
    if (actA !== actB) {
      return actB - actA;
    }
    if (Boolean(a.is_unsuppressible) !== Boolean(b.is_unsuppressible)) {
      return a.is_unsuppressible ? -1 : 1;
    }
    if (Boolean(a.is_frozen) !== Boolean(b.is_frozen)) {
      return a.is_frozen ? -1 : 1;
    }
    return a.id.localeCompare(b.id);
  });
  return copy;
}

export async function renderRulesView(root, ctx) {
  const sinceParam = ctx.state.since === "all" ? "all" : ctx.state.since;
  const packParam = ctx.state.pack === "all" ? "" : ctx.state.pack;
  const repoParam = ctx.state.repo || "";

  const data = await fetchRules({
    since: sinceParam,
    repo: repoParam,
    pack: packParam,
  });
  ctx.updateRepoSelector(data.repos || []);

  const allRules = data.rules || [];
  const localFilter = {
    severity: "all",
    trait: "all",
    sort: "active",
    query: "",
  };

  let selectedRuleId = ctx.state.selectedRuleId || "";
  ctx.state.selectedRuleId = "";
  let visibleList = [];
  let rowMap = new Map();

  clearEl(root);

  const coreCount = allRules.filter((r) => r.pack === "core").length;
  const javaCount = allRules.filter((r) => r.pack === "java").length;
  const teamCount = allRules.filter((r) => r.pack === "team").length;
  const frozenCount = allRules.filter((r) => r.is_frozen).length;
  const unsupCount = allRules.filter((r) => r.is_unsuppressible).length;
  const activeCount = allRules.filter(
    (r) => r.metrics && r.metrics.intercepts + r.metrics.dev_bypasses > 0
  ).length;

  root.appendChild(
    h(
      "div",
      { className: "page-header" },
      h(
        "div",
        null,
        h("h1", { className: "page-title", text: "活规则资产库" }),
        h("p", {
          className: "page-subtitle",
          text: "打通静态规则规范 (core / java / team) 与真实审计命中率 · 点击 KPI 或使用 ↑/↓ 键快速浏览规则详情",
        })
      ),
      h("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        text: "复制 CLI: ai-guard --list-packs",
        onClick: () => copyText("ai-guard --list-packs", "分包命令"),
      })
    )
  );

  // Interactive KPI strip
  const kpiAll = h(
    "button",
    { type: "button", className: "kpi-card kpi-card-clickable kpi-card-active" },
    h("div", { className: "kpi-label", text: "当前可见规则" }),
    h("div", { className: "kpi-value", text: String(allRules.length) }),
    h("div", { className: "kpi-meta", text: `core ${coreCount} · java ${javaCount} · team ${teamCount}` })
  );
  const kpiFrozen = h(
    "button",
    { type: "button", className: "kpi-card kpi-card-clickable" },
    h("div", { className: "kpi-label", text: "不可放宽冻结红线" }),
    h("div", { className: "kpi-value kpi-value-error", text: String(frozenCount) }),
    h("div", { className: "kpi-meta", text: "点击筛选 LSN-003/009 等核心红线" })
  );
  const kpiActive = h(
    "button",
    { type: "button", className: "kpi-card kpi-card-clickable" },
    h("div", { className: "kpi-label", text: "窗口内活跃触发" }),
    h("div", { className: "kpi-value kpi-value-ok", text: String(activeCount) }),
    h("div", { className: "kpi-meta", text: `统计窗口: ${data.since || "30d"} (点击筛选)` })
  );
  const kpiPacks = h(
    "div",
    { className: "kpi-card" },
    h("div", { className: "kpi-label", text: "规则包严格隔离" }),
    h("div", { className: "kpi-value", text: String((data.packs || []).length) }),
    h("div", { className: "kpi-meta", text: "公共通用 vs 团队事故防线" })
  );

  root.appendChild(h("div", { className: "grid-4" }, kpiAll, kpiFrozen, kpiActive, kpiPacks));

  const sevSelect = h(
    "select",
    { className: "control-select" },
    h("option", { value: "all", text: "全部级别" }),
    h("option", { value: "ERROR", text: "仅 ERROR" }),
    h("option", { value: "WARN", text: "仅 WARN" })
  );
  const traitSelect = h(
    "select",
    { className: "control-select" },
    h("option", { value: "all", text: "全部特性" }),
    h("option", { value: "active", text: "窗口内有命中" }),
    h("option", { value: "frozen", text: "冻结红线" }),
    h("option", { value: "unsuppressible", text: "不可 guard:ignore" })
  );
  const sortSelect = h(
    "select",
    { className: "control-select" },
    h("option", { value: "active", text: "排序: 活跃命中优先" }),
    h("option", { value: "id", text: "排序: 规则编号" }),
    h("option", { value: "severity", text: "排序: 级别 (ERROR 优先)" })
  );
  const queryInput = h("input", {
    type: "search",
    className: "input",
    placeholder: "搜索 Rule ID / 事故编号 / 关键字...",
  });

  const quickPillSpecs = [
    { id: "all", label: `全部 (${allRules.length})` },
    { id: "active", label: `活跃命中 (${activeCount})` },
    { id: "frozen", label: `冻结红线 (${frozenCount})` },
    { id: "unsuppressible", label: `不可抑制 (${unsupCount})` },
  ];
  const quickPillBtns = new Map();
  const quickPillsBar = h(
    "div",
    { className: "quick-pills" },
    quickPillSpecs.map((spec) => {
      const btn = h("button", {
        type: "button",
        className: `quick-pill${spec.id === "all" ? " active" : ""}`,
        text: spec.label,
        onClick: () => {
          localFilter.trait = spec.id;
          traitSelect.value = spec.id;
          syncQuickControls();
          renderFilteredTable();
        },
      });
      quickPillBtns.set(spec.id, btn);
      return btn;
    })
  );

  function syncQuickControls() {
    for (const [id, btn] of quickPillBtns.entries()) {
      btn.classList.toggle("active", id === localFilter.trait);
    }
    kpiAll.classList.toggle("kpi-card-active", localFilter.trait === "all" && localFilter.severity === "all");
    kpiFrozen.classList.toggle("kpi-card-active", localFilter.trait === "frozen");
    kpiActive.classList.toggle("kpi-card-active", localFilter.trait === "active");
  }

  kpiAll.addEventListener("click", () => {
    localFilter.trait = "all";
    localFilter.severity = "all";
    traitSelect.value = "all";
    sevSelect.value = "all";
    syncQuickControls();
    renderFilteredTable();
  });
  kpiFrozen.addEventListener("click", () => {
    localFilter.trait = localFilter.trait === "frozen" ? "all" : "frozen";
    traitSelect.value = localFilter.trait;
    syncQuickControls();
    renderFilteredTable();
  });
  kpiActive.addEventListener("click", () => {
    localFilter.trait = localFilter.trait === "active" ? "all" : "active";
    traitSelect.value = localFilter.trait;
    syncQuickControls();
    renderFilteredTable();
  });

  const tableHost = h("div", { className: "master-table-scroll" });
  const inspectorCard = h("aside", { className: "card inspector-pane", "aria-label": "规则详情面板" });

  function renderInspector(rule) {
    clearEl(inspectorCard);
    if (!rule) {
      inspectorCard.appendChild(
        h("div", { className: "empty-state", text: "选择左侧任意规则即可在此固定面板查看事故背景、修复指引与命中统计。" })
      );
      return;
    }
    inspectorCard.appendChild(
      h(
        "div",
        { className: "card-header" },
        h(
          "div",
          null,
          h("div", {
            className: "drawer-kicker",
            text: `${rule.pack} · ${rule.category}${rule.incident_code ? ` · ${rule.incident_code}` : ""}`,
          }),
          h("h3", { className: "card-title mono", text: rule.id })
        )
      )
    );
    for (const node of buildRuleDetailNodes(ctx, rule, { inDrawer: false })) {
      if (node) {
        inspectorCard.appendChild(node);
      }
    }
  }

  function selectRule(rule, openOnNarrow = false) {
    selectedRuleId = rule.id;
    for (const [rid, tr] of rowMap.entries()) {
      tr.classList.toggle("selected-row", rid === selectedRuleId);
    }
    renderInspector(rule);
    if (openOnNarrow && !ctx.isWideLayout()) {
      openRuleDrawer(ctx, rule);
    }
  }

  function renderFilteredTable() {
    clearEl(tableHost);
    rowMap = new Map();
    const q = localFilter.query.toLowerCase();
    const filtered = allRules.filter((r) => {
      if (localFilter.severity !== "all" && r.severity !== localFilter.severity) {
        return false;
      }
      if (localFilter.trait === "frozen" && !r.is_frozen) {
        return false;
      }
      if (localFilter.trait === "unsuppressible" && !r.is_unsuppressible) {
        return false;
      }
      if (
        localFilter.trait === "active" &&
        (!r.metrics || r.metrics.intercepts + r.metrics.dev_bypasses === 0)
      ) {
        return false;
      }
      if (q) {
        const hay = `${r.id} ${r.name} ${r.category} ${r.incident_code} ${r.incident_summary} ${(r.file_types || []).join(" ")}`.toLowerCase();
        if (!hay.includes(q)) {
          return false;
        }
      }
      return true;
    });

    visibleList = sortRulesList(filtered, localFilter.sort);

    if (visibleList.length === 0) {
      tableHost.appendChild(h("div", { className: "empty-state", text: "没有匹配当前筛选条件的规则。" }));
      renderInspector(null);
      return;
    }

    let selectedRule = visibleList.find((r) => r.id === selectedRuleId);
    if (!selectedRule) {
      selectedRule = visibleList[0];
      selectedRuleId = selectedRule.id;
    }

    tableHost.appendChild(
      h(
        "div",
        { className: "table-wrap" },
        h(
          "table",
          { className: "data-table" },
          h(
            "thead",
            null,
            h(
              "tr",
              null,
              h("th", { text: "规则 ID" }),
              h("th", { text: "包 / 分类" }),
              h("th", { text: "级别与约束" }),
              h("th", { text: "规则说明" }),
              h("th", { text: "适用文件" }),
              h("th", { className: "num-cell", text: "拦截 / 绕过" }),
              h("th", { text: "健康态" })
            )
          ),
          h(
            "tbody",
            null,
            visibleList.map((r) => {
              const m = r.metrics || {};
              const isIdle = (m.status_code || "idle") === "idle";
              const statusCell = isIdle
                ? h("span", { className: "idle-text", text: "— 未触发" })
                : badgeForStatusCode(m.status_code, m.status_label || "正常");

              const tr = h(
                "tr",
                {
                  className: `clickable-row${r.id === selectedRuleId ? " selected-row" : ""}`,
                  onClick: () => selectRule(r, true),
                },
                h(
                  "td",
                  null,
                  h("code", { text: r.id }),
                  r.incident_code ? h("div", { className: "card-subtitle mono", text: r.incident_code }) : null
                ),
                h(
                  "td",
                  null,
                  h("div", { className: "pill-row" }, badgeForPack(r.pack)),
                  h("div", { className: "card-subtitle", text: r.category })
                ),
                h(
                  "td",
                  null,
                  h(
                    "div",
                    { className: "pill-row" },
                    badgeForSeverity(r.severity),
                    r.is_frozen ? h("span", { className: "badge badge-frozen", text: "冻结" }) : null,
                    r.is_unsuppressible ? h("span", { className: "badge badge-error", text: "不可抑制" }) : null
                  )
                ),
                h("td", { text: r.name }),
                h("td", { className: "mono", text: (r.file_types || []).join(", ") || "-" }),
                h("td", { className: "num-cell", text: `${m.intercepts || 0} / ${m.dev_bypasses || 0}` }),
                h("td", null, statusCell)
              );
              rowMap.set(r.id, tr);
              return tr;
            })
          )
        )
      )
    );

    renderInspector(selectedRule);
  }

  sevSelect.addEventListener("change", () => {
    localFilter.severity = sevSelect.value;
    syncQuickControls();
    renderFilteredTable();
  });
  traitSelect.addEventListener("change", () => {
    localFilter.trait = traitSelect.value;
    syncQuickControls();
    renderFilteredTable();
  });
  sortSelect.addEventListener("change", () => {
    localFilter.sort = sortSelect.value;
    renderFilteredTable();
  });
  queryInput.addEventListener("input", () => {
    localFilter.query = queryInput.value.trim();
    renderFilteredTable();
  });

  window.addEventListener(
    "keydown",
    (ev) => {
      if (ev.key !== "ArrowDown" && ev.key !== "ArrowUp") {
        return;
      }
      const tag = document.activeElement ? document.activeElement.tagName : "";
      if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") {
        return;
      }
      if (visibleList.length === 0) {
        return;
      }
      ev.preventDefault();
      const idx = visibleList.findIndex((r) => r.id === selectedRuleId);
      const delta = ev.key === "ArrowDown" ? 1 : -1;
      const nextIdx =
        idx === -1 ? 0 : Math.max(0, Math.min(visibleList.length - 1, idx + delta));
      const nextRule = visibleList[nextIdx];
      if (nextRule) {
        selectRule(nextRule, false);
        const rowEl = rowMap.get(nextRule.id);
        if (rowEl && typeof rowEl.scrollIntoView === "function") {
          rowEl.scrollIntoView({ block: "nearest" });
        }
      }
    },
    { signal: ctx.signal }
  );

  const masterCard = h(
    "div",
    { className: "card" },
    h("div", { className: "filter-strip" }, queryInput, sevSelect, traitSelect, sortSelect),
    quickPillsBar,
    tableHost
  );

  root.appendChild(h("div", { className: "split-layout" }, masterCard, inspectorCard));

  renderFilteredTable();
}

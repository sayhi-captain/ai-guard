import { fetchRules } from "../api.js";
import {
  badgeForPack,
  badgeForSeverity,
  badgeForStatusCode,
  clearEl,
  copyText,
  h,
} from "../dom.js";
import { getLocale, localizeStatusCode, t } from "../i18n.js";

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
      rule.is_frozen ? h("span", { className: "badge badge-frozen", text: t("common.frozenRedline") }) : null,
      rule.is_unsuppressible ? h("span", { className: "badge badge-error", text: t("common.unsuppressible") }) : null,
      h("span", { className: "badge badge-info", text: t("rules.detectionKind", { kind: rule.detection_kind }) })
    ),
    h("p", { text: rule.name }),
    rule.incident_summary
      ? h(
          "div",
          null,
          h("div", { className: "card-subtitle", text: t("rules.incidentBg") }),
          h("p", { text: rule.incident_summary })
        )
      : null,
    h("div", { className: "card-subtitle", text: t("rules.fixGuidance") }),
    h("pre", { className: "code-block", text: rule.fix || "-" }),
    h(
      "div",
      { className: "kv-list" },
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: t("rules.fileTypes") }),
        h("span", { className: "kv-val", text: (rule.file_types || []).join(", ") || "-" })
      ),
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: t("rules.strictUpgrade") }),
        h("span", { className: "kv-val", text: rule.strict_upgrade ? t("rules.strictYes") : t("rules.strictNo") })
      ),
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: t("rules.windowMetrics") }),
        h("span", { className: "kv-val", text: `${m.intercepts || 0} / ${m.dev_bypasses || 0} (${m.dev_bypass_rate || 0}%)` })
      ),
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: t("rules.healthStatus") }),
        badgeForStatusCode(
          m.status_code || "idle",
          localizeStatusCode(m.status_code || "idle", m.status_label)
        )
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
        text: t("rules.traceInAuditBtn"),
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
        text: t("rules.copyScanBtn"),
        onClick: () => copyText(cliCmd, t("copy.scanCmd")),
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
    lang: getLocale(),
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
        h("h1", { className: "page-title", text: t("rules.pageTitle") }),
        h("p", {
          className: "page-subtitle",
          text: t("rules.pageSubtitle"),
        })
      ),
      h("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        text: t("rules.copyPacksBtn"),
        onClick: () => copyText("ai-guard --list-packs", t("copy.packsCmd")),
      })
    )
  );

  // Interactive KPI strip
  const kpiAll = h(
    "button",
    { type: "button", className: "kpi-card kpi-card-clickable kpi-card-active" },
    h("div", { className: "kpi-label", text: t("rules.kpiVisible") }),
    h("div", { className: "kpi-value", text: String(allRules.length) }),
    h("div", { className: "kpi-meta", text: `core ${coreCount} · java ${javaCount} · team ${teamCount}` })
  );
  const kpiFrozen = h(
    "button",
    { type: "button", className: "kpi-card kpi-card-clickable" },
    h("div", { className: "kpi-label", text: t("rules.kpiFrozen") }),
    h("div", { className: "kpi-value kpi-value-error", text: String(frozenCount) }),
    h("div", { className: "kpi-meta", text: t("rules.kpiFrozenMeta") })
  );
  const kpiActive = h(
    "button",
    { type: "button", className: "kpi-card kpi-card-clickable" },
    h("div", { className: "kpi-label", text: t("rules.kpiActive") }),
    h("div", { className: "kpi-value kpi-value-ok", text: String(activeCount) }),
    h("div", { className: "kpi-meta", text: t("rules.kpiActiveMeta", { since: data.since || "30d" }) })
  );
  const kpiPacks = h(
    "div",
    { className: "kpi-card" },
    h("div", { className: "kpi-label", text: t("rules.kpiPacks") }),
    h("div", { className: "kpi-value", text: String((data.packs || []).length) }),
    h("div", { className: "kpi-meta", text: t("rules.kpiPacksMeta") })
  );

  root.appendChild(h("div", { className: "grid-4" }, kpiAll, kpiFrozen, kpiActive, kpiPacks));

  const sevSelect = h(
    "select",
    { className: "control-select" },
    h("option", { value: "all", text: t("rules.sevAll") }),
    h("option", { value: "ERROR", text: t("rules.sevError") }),
    h("option", { value: "WARN", text: t("rules.sevWarn") })
  );
  const traitSelect = h(
    "select",
    { className: "control-select" },
    h("option", { value: "all", text: t("rules.traitAll") }),
    h("option", { value: "active", text: t("rules.traitActive") }),
    h("option", { value: "frozen", text: t("rules.traitFrozen") }),
    h("option", { value: "unsuppressible", text: t("rules.traitUnsup") })
  );
  const sortSelect = h(
    "select",
    { className: "control-select" },
    h("option", { value: "active", text: t("rules.sortActive") }),
    h("option", { value: "id", text: t("rules.sortId") }),
    h("option", { value: "severity", text: t("rules.sortSeverity") })
  );
  const queryInput = h("input", {
    type: "search",
    className: "input",
    placeholder: t("rules.searchPlaceholder"),
  });

  const quickPillSpecs = [
    { id: "all", label: t("rules.pillAll", { count: allRules.length }) },
    { id: "active", label: t("rules.pillActive", { count: activeCount }) },
    { id: "frozen", label: t("rules.pillFrozen", { count: frozenCount }) },
    { id: "unsuppressible", label: t("rules.pillUnsup", { count: unsupCount }) },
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
  const inspectorCard = h("aside", { className: "card inspector-pane", "aria-label": t("rules.inspectorAria") });

  function renderInspector(rule) {
    clearEl(inspectorCard);
    if (!rule) {
      inspectorCard.appendChild(
        h("div", { className: "empty-state", text: t("rules.inspectorEmpty") })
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
      tableHost.appendChild(h("div", { className: "empty-state", text: t("rules.empty") }));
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
              h("th", { text: t("rules.colId") }),
              h("th", { text: t("rules.colPackCat") }),
              h("th", { text: t("rules.colSevConstraints") }),
              h("th", { text: t("rules.colName") }),
              h("th", { text: t("rules.colFiles") }),
              h("th", { className: "num-cell", text: t("rules.colHits") }),
              h("th", { text: t("rules.colHealth") })
            )
          ),
          h(
            "tbody",
            null,
            visibleList.map((r) => {
              const m = r.metrics || {};
              const isIdle = (m.status_code || "idle") === "idle";
              const statusCell = isIdle
                ? h("span", { className: "idle-text", text: t("statusCode.idleShort") })
                : badgeForStatusCode(m.status_code, localizeStatusCode(m.status_code, m.status_label));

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
                    r.is_frozen ? h("span", { className: "badge badge-frozen", text: t("common.frozenShort") }) : null,
                    r.is_unsuppressible ? h("span", { className: "badge badge-error", text: t("common.unsuppressible") }) : null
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

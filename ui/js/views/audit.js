import {
  fetchAudit,
  fetchAuditEvents,
  fetchLessonPromotion,
  postArchiveLogs,
  postLesson,
} from "../api.js";
import {
  badgeForPack,
  badgeForSeverity,
  badgeForStatusCode,
  clearEl,
  copyText,
  formatBytes,
  h,
  repoBasename,
  showToast,
  svgEl,
} from "../dom.js";
import { localizeLogFileLabel, localizeStatusCode, t } from "../i18n.js";

function renderTimelineChart(timeline) {
  if (!timeline || timeline.length === 0) {
    return h("div", { className: "empty-state", text: t("audit.timelineEmpty") });
  }

  const slotCount = Math.max(4, timeline.length);
  const width = Math.max(520, slotCount * 54 + 70);
  const height = 190;
  const padLeft = 36;
  const padRight = 16;
  const padTop = 14;
  const padBottom = 32;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const totals = timeline.map(
    (d) => (d.interceptions || 0) + (d.dev_bypasses || 0) + (d.release_bypasses || 0) + (d.agent_hooks || 0)
  );
  const maxVal = Math.max(1, ...totals);
  const stepX = plotW / timeline.length;
  const barW = Math.max(12, Math.min(34, stepX * 0.45));

  const latestDay = timeline[timeline.length - 1];
  const formatDayReadout = (d) =>
    t("audit.dayReadout", {
      date: d.date,
      interceptions: d.interceptions || 0,
      devBypasses: d.dev_bypasses || 0,
      releaseBypasses: d.release_bypasses || 0,
      agentHooks: d.agent_hooks || 0,
    });
  const readoutBar = h("div", { className: "chart-readout", text: formatDayReadout(latestDay) });

  const svgChildren = [];

  for (let i = 0; i <= 3; i += 1) {
    const y = padTop + (plotH * i) / 3;
    const tickVal = Math.round((maxVal * (3 - i)) / 3);
    svgChildren.push(svgEl("line", { x1: padLeft, y1: y, x2: width - padRight, y2: y, class: "chart-grid" }));
    svgChildren.push(
      svgEl("text", { x: padLeft - 6, y: y + 3, "text-anchor": "end", class: "chart-label" }, String(tickVal))
    );
  }
  svgChildren.push(
    svgEl("line", { x1: padLeft, y1: padTop + plotH, x2: width - padRight, y2: padTop + plotH, class: "chart-axis" })
  );

  timeline.forEach((day, idx) => {
    const x = padLeft + idx * stepX + (stepX - barW) / 2;
    let cursorY = padTop + plotH;

    const groupChildren = [];
    const segments = [
      { key: "interceptions", cls: "bar-intercept", label: t("audit.segIntercept") },
      { key: "dev_bypasses", cls: "bar-dev-bypass", label: t("audit.segDevBypass") },
      { key: "release_bypasses", cls: "bar-rel-noise", label: t("audit.segRelNoise") },
      { key: "agent_hooks", cls: "bar-agent-hook", label: t("audit.segAgentHook") },
    ];

    for (const seg of segments) {
      const val = day[seg.key] || 0;
      if (val <= 0) {
        continue;
      }
      const segH = Math.max(2, (val / maxVal) * plotH);
      cursorY -= segH;
      groupChildren.push(
        svgEl(
          "rect",
          { x, y: cursorY, width: barW, height: segH, rx: 2, class: seg.cls },
          svgEl("title", null, `${day.date} · ${seg.label}: ${val}`)
        )
      );
    }

    const hitTarget = svgEl("rect", {
      x: padLeft + idx * stepX,
      y: padTop,
      width: stepX,
      height: plotH,
      fill: "transparent",
    });
    const dayGroup = svgEl("g", { tabindex: "0" }, hitTarget, ...groupChildren);
    dayGroup.addEventListener("mouseenter", () => {
      readoutBar.textContent = formatDayReadout(day);
    });
    dayGroup.addEventListener("focus", () => {
      readoutBar.textContent = formatDayReadout(day);
    });
    svgChildren.push(dayGroup);

    const showLabel = timeline.length <= 12 || idx % Math.ceil(timeline.length / 10) === 0;
    if (showLabel) {
      svgChildren.push(
        svgEl(
          "text",
          {
            x: x + barW / 2,
            y: padTop + plotH + 16,
            "text-anchor": "middle",
            class: "chart-label",
          },
          day.date.slice(5)
        )
      );
    }
  });

  return h(
    "div",
    { className: "chart-box" },
    readoutBar,
    svgEl("svg", { viewBox: `0 0 ${width} ${height}`, class: "trend-svg" }, ...svgChildren),
    h(
      "div",
      { className: "chart-legend" },
      h("span", { className: "legend-item" }, h("span", { className: "legend-swatch swatch-intercept" }), t("audit.segIntercept")),
      h("span", { className: "legend-item" }, h("span", { className: "legend-swatch swatch-dev-bypass" }), t("audit.segDevBypass")),
      h("span", { className: "legend-item" }, h("span", { className: "legend-swatch swatch-rel-noise" }), t("audit.segRelNoiseLegend")),
      h("span", { className: "legend-item" }, h("span", { className: "legend-swatch swatch-agent-hook" }), t("audit.segAgentHook"))
    )
  );
}

function openPromotionModal(ctx, promo) {
  let activeTab = "markdown";
  const preEl = h("pre", { className: "code-block", text: promo.markdown_snippet || "" });

  const tabMd = h("button", {
    type: "button",
    className: "tab-btn active",
    text: t("audit.promoTabDoc", { target: promo.target_rule_doc }),
    onClick: () => {
      activeTab = "markdown";
      tabMd.classList.add("active");
      tabPy.classList.remove("active");
      preEl.textContent = promo.markdown_snippet || "";
    },
  });
  const tabPy = h("button", {
    type: "button",
    className: "tab-btn",
    text: t("audit.promoTabPy", { target: promo.target_pack_dir }),
    onClick: () => {
      activeTab = "python";
      tabPy.classList.add("active");
      tabMd.classList.remove("active");
      preEl.textContent = promo.python_snippet || "";
    },
  });

  ctx.openModal({
    title: t("audit.promoModalTitle", {
      tag: promo.tag,
      count: promo.count,
      scope: promo.scope,
    }),
    bodyNodes: [
      h("div", { className: "tabs" }, tabMd, tabPy),
      preEl,
      h(
        "div",
        { className: "filter-strip" },
        h("button", {
          type: "button",
          className: "btn btn-primary btn-sm",
          text: t("audit.copySnippetBtn"),
          onClick: () =>
            copyText(
              activeTab === "markdown" ? promo.markdown_snippet : promo.python_snippet,
              activeTab === "markdown" ? t("copy.ruleDoc") : t("copy.ruleSkeleton")
            ),
        }),
        h("button", {
          type: "button",
          className: "btn btn-secondary btn-sm",
          text: t("audit.copyFullMdBtn"),
          onClick: () => copyText(promo.full_markdown, t("copy.fullPromo")),
        }),
        h("button", {
          type: "button",
          className: "btn btn-ghost btn-sm",
          text: t("audit.copyPromoCliBtn", { tag: promo.tag }),
          onClick: () => copyText(`guard-audit --promote-lesson ${promo.tag}`, t("copy.promoCmd")),
        })
      ),
    ],
  });
}

function buildEventDetailNodes(ctx, eventGroup, item, { inDrawer = false } = {}) {
  const isHook = eventGroup === "agent_hooks";
  const targetRuleId = item.rule_id || (item.rule_ids && item.rule_ids[0]) || "";
  const fileLoc = isHook
    ? item.target || "-"
    : `${item.file_path || "-"}${item.line_no ? `:${item.line_no}` : ""}`;

  return [
    h(
      "div",
      { className: "pill-row" },
      badgeForPack(item.pack),
      badgeForSeverity(item.severity),
      item.is_release_noise
        ? h("span", { className: "badge badge-muted", text: t("audit.releaseNoiseBadge") })
        : null
    ),
    h(
      "div",
      { className: "kv-list" },
      h("div", { className: "kv-row" }, h("span", { className: "kv-key", text: t("audit.fieldRepo") }), h("span", { className: "kv-val", text: item.repo_path || "-" })),
      h("div", { className: "kv-row" }, h("span", { className: "kv-key", text: t("audit.fieldBranch") }), h("span", { className: "kv-val", text: item.branch || "-" })),
      h("div", { className: "kv-row" }, h("span", { className: "kv-key", text: t("audit.fieldUser") }), h("span", { className: "kv-val", text: item.commit_user || "-" })),
      h("div", { className: "kv-row" }, h("span", { className: "kv-key", text: t("audit.fieldLocation") }), h("span", { className: "kv-val", text: fileLoc }))
    ),
    h("div", { className: "card-subtitle", text: isHook ? t("audit.sectionTarget") : t("audit.sectionLine") }),
    h("pre", { className: "code-block", text: isHook ? item.target || "-" : item.line_content || "-" }),
    h("div", { className: "card-subtitle", text: isHook ? t("audit.sectionHookReason") : t("audit.sectionRuleMsg") }),
    h("p", { text: isHook ? item.reason || "-" : item.message || "-" }),
    item.bypass_reason
      ? h(
          "div",
          null,
          h("div", { className: "card-subtitle", text: t("audit.sectionBypassReason") }),
          h("pre", { className: "code-block", text: item.bypass_reason })
        )
      : null,
    h(
      "div",
      { className: "filter-strip" },
      h("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        text: t("audit.copyLocBtn"),
        onClick: () => copyText(fileLoc, t("copy.location")),
      }),
      targetRuleId
        ? h("button", {
            type: "button",
            className: "btn btn-ghost btn-sm",
            text: t("audit.viewInRulesBtn"),
            onClick: () => {
              if (inDrawer) {
                ctx.closeDrawer();
              }
              ctx.navigateToRule(targetRuleId);
            },
          })
        : null
    ),
  ];
}

function openEventDrawer(ctx, eventGroup, item) {
  const isHook = eventGroup === "agent_hooks";
  const ruleLabel = isHook ? (item.rule_ids || []).join(", ") || "ToolGuard" : item.rule_id || "-";
  ctx.openDrawer({
    kicker: `${eventGroup} · ${item.timestamp || "-"}`,
    title: ruleLabel,
    bodyNodes: buildEventDetailNodes(ctx, eventGroup, item, { inDrawer: true }),
  });
}

export async function renderAuditView(root, ctx) {
  const viewState = {
    eventGroup: "interceptions",
    hideRelease: true,
    selectedRule: ctx.state.auditRuleFilter || "",
    search: "",
    selectedEventKey: "",
  };
  ctx.state.auditRuleFilter = "";

  const sinceParam = ctx.state.since === "all" ? "" : ctx.state.since;
  const packParam = ctx.state.pack === "all" ? "" : ctx.state.pack;
  const repoParam = ctx.state.repo || "";

  // Keep hide_release=0 for macro analytics so Rule Matrix release column and trend noise bars remain visible.
  const auditData = await fetchAudit({
    since: sinceParam,
    repo: repoParam,
    pack: packParam,
    hide_release: "0",
  });
  ctx.updateRepoSelector(auditData.repos || []);

  const summary = auditData.summary || {};
  const matrix = auditData.rule_matrix || [];
  const frozenAlerts = auditData.frozen_bypass_alerts || [];
  const strictCandidates = auditData.overly_strict_candidates || [];
  const clusters = auditData.repeated_clusters || { repeated_rules: [], repeated_lessons: [] };
  const lessons = auditData.lessons || [];
  const logStats = auditData.log_files || { files: [], large_logs: [], archives: [] };

  clearEl(root);

  root.appendChild(
    h(
      "div",
      { className: "page-header" },
      h(
        "div",
        null,
        h("h1", { className: "page-title", text: t("audit.pageTitle") }),
        h("p", {
          className: "page-subtitle",
          text: t("audit.pageSubtitle"),
        })
      ),
      h("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        text: t("audit.copyAuditCliBtn"),
        onClick: () =>
          copyText(
            `guard-audit${sinceParam ? ` --since ${sinceParam}` : ""}`,
            t("copy.auditCmd")
          ),
      })
    )
  );

  if (frozenAlerts.length > 0) {
    root.appendChild(
      h(
        "div",
        { className: "alert-banner alert-banner-error" },
        h(
          "div",
          null,
          h("div", { className: "alert-banner-title", text: t("audit.frozenAlertTitle") }),
          h("div", {
            className: "alert-banner-desc",
            text:
              frozenAlerts.map((a) => `${a.rule_id} (${t("audit.countUnit", { count: a.count })})`).join(" · ") +
              t("audit.frozenAlertSuffix"),
          })
        )
      )
    );
  }

  if (strictCandidates.length > 0) {
    root.appendChild(
      h(
        "div",
        { className: "alert-banner alert-banner-warn" },
        h(
          "div",
          null,
          h("div", { className: "alert-banner-title", text: t("audit.strictAlertTitle") }),
          h("div", {
            className: "alert-banner-desc",
            text: strictCandidates.map((c) => `${c.rule_id} (${c.ratio}%)`).join(" · "),
          })
        )
      )
    );
  }

  const ruleMatrixCardRef = { el: null };
  const promotionCardRef = { el: null };
  const tabBtns = {};
  let refreshEventsFn = null;

  const kpiIntercepts = h(
    "button",
    {
      type: "button",
      className: "kpi-card kpi-card-clickable",
      onClick: () => {
        viewState.eventGroup = "interceptions";
        for (const [tid, tb] of Object.entries(tabBtns)) {
          tb.classList.toggle("active", tid === "interceptions");
        }
        if (refreshEventsFn) {
          refreshEventsFn();
        }
      },
    },
    h("div", { className: "kpi-label", text: t("audit.kpiIntercepts") }),
    h("div", { className: "kpi-value", text: String(summary.interceptions_total || 0) }),
    h("div", {
      className: "kpi-meta",
      text: `ERROR ${summary.interceptions_error || 0} · WARN ${summary.interceptions_warn || 0}`,
    })
  );

  const kpiBypassRate = h(
    "button",
    {
      type: "button",
      className: "kpi-card kpi-card-clickable",
      onClick: () => {
        viewState.eventGroup = "bypasses";
        for (const [tid, tb] of Object.entries(tabBtns)) {
          tb.classList.toggle("active", tid === "bypasses");
        }
        if (refreshEventsFn) {
          refreshEventsFn();
        }
      },
    },
    h("div", { className: "kpi-label", text: t("audit.kpiBypassRate") }),
    h("div", {
      className: `kpi-value ${(summary.dev_bypass_rate || 0) >= 30 ? "kpi-value-warn" : "kpi-value-ok"}`,
      text: `${summary.dev_bypass_rate || 0}%`,
    }),
    h("div", {
      className: "kpi-meta",
      text: t("audit.kpiBypassMeta", {
        dev: summary.bypasses_dev || 0,
        rel: summary.bypasses_release_noise || 0,
      }),
    })
  );

  const kpiFrozen = h(
    "button",
    {
      type: "button",
      className: "kpi-card kpi-card-clickable",
      onClick: () => {
        if (ruleMatrixCardRef.el) {
          ruleMatrixCardRef.el.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
      },
    },
    h("div", { className: "kpi-label", text: t("audit.kpiFrozen") }),
    h("div", {
      className: `kpi-value ${(summary.frozen_bypass_count || 0) > 0 ? "kpi-value-error" : "kpi-value-ok"}`,
      text: String(summary.frozen_bypass_count || 0),
    }),
    h("div", { className: "kpi-meta", text: t("audit.kpiFrozenMeta") })
  );

  const kpiClusters = h(
    "button",
    {
      type: "button",
      className: "kpi-card kpi-card-clickable",
      onClick: () => {
        if (promotionCardRef.el) {
          promotionCardRef.el.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      },
    },
    h("div", { className: "kpi-label", text: t("audit.kpiClusters") }),
    h("div", {
      className: `kpi-value ${(summary.pending_clusters_count || 0) > 0 ? "kpi-value-warn" : ""}`,
      text: String(summary.pending_clusters_count || 0),
    }),
    h("div", {
      className: "kpi-meta",
      text: t("audit.kpiClustersMeta", {
        rules: clusters.repeated_rules.length,
        lessons: clusters.repeated_lessons.length,
      }),
    })
  );

  root.appendChild(h("div", { className: "grid-4" }, kpiIntercepts, kpiBypassRate, kpiFrozen, kpiClusters));

  // Top Grid: Trend Chart + Rule Matrix side-by-side on wide screens
  const trendCard = h(
    "div",
    { className: "card" },
    h(
      "div",
      { className: "card-header" },
      h("h3", { className: "card-title", text: t("audit.trendTitle") }),
      h("span", { className: "card-subtitle", text: t("audit.trendSub") })
    ),
    renderTimelineChart(auditData.timeline || [])
  );

  const eventsContainer = h("div", { className: "master-table-scroll" });
  const eventInspectorCard = h("aside", { className: "card inspector-pane", "aria-label": t("audit.inspectorAria") });
  const selectedRuleBadge = h("span", { className: "badge badge-info hidden" });
  let eventRowMap = new Map();

  function eventKeyFor(item, idx) {
    return `${item.timestamp || ""}|${item.rule_id || item.hook_event || ""}|${item.file_path || item.target || ""}|${item.line_no || idx}`;
  }

  function renderEventInspector(item) {
    clearEl(eventInspectorCard);
    if (!item) {
      eventInspectorCard.appendChild(
        h("div", { className: "empty-state", text: t("audit.inspectorEmpty") })
      );
      return;
    }
    const isHook = viewState.eventGroup === "agent_hooks";
    const ruleLabel = isHook ? (item.rule_ids || []).join(", ") || "ToolGuard" : item.rule_id || "-";
    eventInspectorCard.appendChild(
      h(
        "div",
        { className: "card-header" },
        h(
          "div",
          null,
          h("div", { className: "drawer-kicker", text: `${viewState.eventGroup} · ${item.timestamp || "-"}` }),
          h("h3", { className: "card-title mono", text: ruleLabel })
        )
      )
    );
    for (const node of buildEventDetailNodes(ctx, viewState.eventGroup, item, { inDrawer: false })) {
      if (node) {
        eventInspectorCard.appendChild(node);
      }
    }
  }

  function selectEventItem(key, item, openOnNarrow = false) {
    viewState.selectedEventKey = key;
    for (const [ek, tr] of eventRowMap.entries()) {
      tr.classList.toggle("selected-row", ek === key);
    }
    renderEventInspector(item);
    if (openOnNarrow && !ctx.isWideLayout()) {
      openEventDrawer(ctx, viewState.eventGroup, item);
    }
  }

  async function refreshEventsList() {
    clearEl(eventsContainer);
    eventsContainer.appendChild(h("div", { className: "card-subtitle", text: t("audit.loadingEvents") }));
    if (viewState.selectedRule) {
      selectedRuleBadge.textContent = t("audit.filteredByRule", { ruleId: viewState.selectedRule });
      selectedRuleBadge.classList.remove("hidden");
    } else {
      selectedRuleBadge.classList.add("hidden");
    }

    try {
      const evData = await fetchAuditEvents({
        type: viewState.eventGroup,
        since: sinceParam,
        repo: repoParam,
        pack: packParam,
        rule_id: viewState.selectedRule,
        hide_release: viewState.hideRelease ? "1" : "0",
        q: viewState.search,
        limit: 80,
      });

      clearEl(eventsContainer);
      eventRowMap = new Map();
      const items = evData.items || [];
      if (items.length === 0) {
        eventsContainer.appendChild(h("div", { className: "empty-state", text: t("audit.eventsEmpty") }));
        renderEventInspector(null);
        return;
      }

      const keyedItems = items.map((it, idx) => ({ key: eventKeyFor(it, idx), item: it }));
      let activeEntry = keyedItems.find((e) => e.key === viewState.selectedEventKey) || keyedItems[0];
      viewState.selectedEventKey = activeEntry.key;

      eventsContainer.appendChild(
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
                h("th", { text: t("audit.colTime") }),
                h("th", { text: t("audit.colRuleAgent") }),
                h("th", { text: t("audit.colRepoBranch") }),
                h("th", { text: t("audit.colTarget") }),
                h("th", {
                  text:
                    viewState.eventGroup === "bypasses"
                      ? t("audit.colBypassReason")
                      : t("audit.colMatchSummary"),
                })
              )
            ),
            h(
              "tbody",
              null,
              keyedItems.map(({ key, item }) => {
                const isHook = viewState.eventGroup === "agent_hooks";
                const col2 = isHook
                  ? h(
                      "div",
                      { className: "pill-row" },
                      h("span", { className: "badge badge-info", text: item.client || "agent" }),
                      badgeForStatusCode(item.decision === "deny" ? "FAIL" : "WARN", item.decision || "-")
                    )
                  : h(
                      "div",
                      { className: "pill-row" },
                      badgeForSeverity(item.severity),
                      h("code", { text: item.rule_id || "-" }),
                      item.is_release_noise
                        ? h("span", { className: "badge badge-muted", text: t("audit.releaseNoiseShort") })
                        : null
                    );

                const col4 = isHook
                  ? item.target || "-"
                  : `${item.file_path || "-"}${item.line_no ? `:${item.line_no}` : ""}`;
                const col5 = viewState.eventGroup === "bypasses"
                  ? item.bypass_reason || item.line_content || "-"
                  : isHook
                    ? item.reason || "-"
                    : item.line_content || item.message || "-";

                const tr = h(
                  "tr",
                  {
                    className: `clickable-row${key === viewState.selectedEventKey ? " selected-row" : ""}`,
                    onClick: () => selectEventItem(key, item, true),
                  },
                  h("td", { className: "mono", text: item.timestamp || "-" }),
                  h("td", null, col2),
                  h(
                    "td",
                    null,
                    h("div", { className: "mono", text: repoBasename(item.repo_path) }),
                    h("div", { className: "card-subtitle mono", text: item.branch || "-" })
                  ),
                  h("td", { className: "truncate-cell mono", text: col4 }),
                  h("td", { className: "truncate-cell", text: col5 })
                );
                eventRowMap.set(key, tr);
                return tr;
              })
            )
          )
        )
      );

      renderEventInspector(activeEntry.item);
    } catch (err) {
      clearEl(eventsContainer);
      eventsContainer.appendChild(h("div", { className: "form-error", text: err.message || String(err) }));
      renderEventInspector(null);
    }
  }
  refreshEventsFn = refreshEventsList;

  const matrixRows = [];
  selectedRuleBadge.addEventListener("click", () => {
    viewState.selectedRule = "";
    for (const mr of matrixRows) {
      mr.classList.remove("selected-row");
    }
    refreshEventsList();
  });

  const matrixCard = h(
    "div",
    { className: "card" },
    h(
      "div",
      { className: "card-header" },
      h("h3", { className: "card-title", text: t("audit.matrixTitle") }),
      h("span", { className: "card-subtitle", text: t("audit.matrixSub") })
    ),
    matrix.length === 0
      ? h("div", { className: "empty-state", text: t("audit.matrixEmpty") })
      : h(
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
                h("th", { text: t("audit.colRuleId") }),
                h("th", { text: t("audit.colPack") }),
                h("th", { className: "num-cell", text: t("audit.colIntercepts") }),
                h("th", { className: "num-cell", text: t("audit.colDevBypass") }),
                h("th", { className: "num-cell", text: t("audit.colRelNoise") }),
                h("th", { text: t("audit.colDevRate") }),
                h("th", { text: t("audit.colStatus") })
              )
            ),
            h(
              "tbody",
              null,
              matrix.map((row) => {
                const meterCls =
                  row.status_code === "frozen_bypass"
                    ? "progress-meter progress-meter-error"
                    : row.status_code === "overly_strict"
                      ? "progress-meter progress-meter-warn"
                      : "progress-meter progress-meter-ok";
                const tr = h(
                  "tr",
                  {
                    className: `clickable-row${viewState.selectedRule === row.rule_id ? " selected-row" : ""}`,
                    onClick: () => {
                      viewState.selectedRule =
                        viewState.selectedRule === row.rule_id ? "" : row.rule_id;
                      for (const mr of matrixRows) {
                        mr.classList.toggle("selected-row", mr.dataset.ruleId === viewState.selectedRule);
                      }
                      refreshEventsList();
                    },
                  },
                  h(
                    "td",
                    null,
                    h(
                      "div",
                      { className: "pill-row" },
                      h("code", { text: row.rule_id }),
                      row.is_frozen
                        ? h("span", { className: "badge badge-frozen", text: t("common.frozenRedline") })
                        : null
                    )
                  ),
                  h("td", null, badgeForPack(row.pack)),
                  h("td", { className: "num-cell", text: String(row.intercepts) }),
                  h("td", { className: "num-cell", text: String(row.dev_bypasses) }),
                  h("td", { className: "num-cell", text: String(row.release_bypasses) }),
                  h(
                    "td",
                    null,
                    h("div", { className: "mono", text: `${row.dev_bypass_rate}%` }),
                    h("progress", { className: meterCls, value: row.dev_bypass_rate, max: 100 })
                  ),
                  h("td", null, badgeForStatusCode(row.status_code, localizeStatusCode(row.status_code, row.status_label)))
                );
                tr.dataset.ruleId = row.rule_id;
                matrixRows.push(tr);
                return tr;
              })
            )
          )
        )
  );
  ruleMatrixCardRef.el = matrixCard;

  root.appendChild(h("div", { className: "audit-top-grid" }, trendCard, matrixCard));

  // Event Explorer Split Layout
  const tabDefs = [
    { id: "interceptions", label: t("audit.tabInterceptions") },
    { id: "bypasses", label: t("audit.tabBypasses") },
    { id: "agent_hooks", label: t("audit.tabAgentHooks") },
  ];
  const tabsRow = h(
    "div",
    { className: "tabs" },
    tabDefs.map((tabDef) => {
      const btn = h("button", {
        type: "button",
        className: `tab-btn${tabDef.id === viewState.eventGroup ? " active" : ""}`,
        text: tabDef.label,
        onClick: () => {
          viewState.eventGroup = tabDef.id;
          viewState.selectedEventKey = "";
          for (const [tid, tb] of Object.entries(tabBtns)) {
            tb.classList.toggle("active", tid === tabDef.id);
          }
          refreshEventsList();
        },
      });
      tabBtns[tabDef.id] = btn;
      return btn;
    })
  );

  const hideNoiseCheckbox = h("input", { type: "checkbox", checked: viewState.hideRelease });
  hideNoiseCheckbox.addEventListener("change", () => {
    viewState.hideRelease = hideNoiseCheckbox.checked;
    refreshEventsList();
  });

  const searchInput = h("input", {
    type: "search",
    className: "input",
    placeholder: t("audit.searchPlaceholder"),
  });
  let searchTimer = null;
  searchInput.addEventListener("input", () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => {
      viewState.search = searchInput.value.trim();
      refreshEventsList();
    }, 220);
  });

  const explorerMasterCard = h(
    "div",
    { className: "card" },
    h(
      "div",
      { className: "card-header" },
      h("h3", { className: "card-title", text: t("audit.explorerTitle") }),
      selectedRuleBadge
    ),
    tabsRow,
    h(
      "div",
      { className: "filter-strip" },
      searchInput,
      h(
        "label",
        { className: "checkbox-label" },
        hideNoiseCheckbox,
        h("span", { text: t("audit.hideReleaseNoise") })
      )
    ),
    eventsContainer
  );

  root.appendChild(h("div", { className: "split-layout" }, explorerMasterCard, eventInspectorCard));

  // >=2 Lesson Promotion & Recording Workbench
  const tagInput = h("input", { type: "text", className: "input", placeholder: t("audit.tagPlaceholder"), required: true });
  const scopeSelect = h(
    "select",
    { className: "control-select" },
    h("option", { value: "team", text: t("audit.scopeTeam") }),
    h("option", { value: "core", text: t("audit.scopeCore") }),
    h("option", { value: "java", text: t("audit.scopeJava") })
  );
  const summaryInput = h("input", {
    type: "text",
    className: "input",
    placeholder: t("audit.summaryPlaceholder"),
    required: true,
  });

  const lessonForm = h(
    "form",
    {
      className: "form-grid",
      onSubmit: async (ev) => {
        ev.preventDefault();
        try {
          const res = await postLesson({
            tag: tagInput.value.trim(),
            scope: scopeSelect.value,
            summary: summaryInput.value.trim(),
            repo_path: repoParam || undefined,
          });
          showToast(
            res.promotion_ready
              ? t("audit.lessonRecordedReady", { tag: res.record.tag, count: res.tag_count })
              : t("audit.lessonRecorded", { tag: res.record.tag })
          );
          tagInput.value = "";
          summaryInput.value = "";
          await ctx.reload();
        } catch (err) {
          showToast(err.message || t("audit.recordFailed"), "error");
        }
      },
    },
    h("label", { className: "form-field" }, h("span", { text: t("audit.fieldTag") }), tagInput),
    h("label", { className: "form-field" }, h("span", { text: t("audit.fieldScope") }), scopeSelect),
    h("label", { className: "form-field" }, h("span", { text: t("audit.fieldSummary") }), summaryInput),
    h("button", { type: "submit", className: "btn btn-primary", text: t("audit.recordBtn") })
  );

  const promotionCard = h(
    "div",
    { className: "card" },
    h(
      "div",
      { className: "card-header" },
      h("h3", { className: "card-title", text: t("audit.promoCardTitle") }),
      h("span", { className: "card-subtitle", text: t("audit.promoCardSub") })
    ),
    lessonForm,
    h(
      "div",
      { className: "grid-2" },
      h(
        "div",
        { className: "card" },
        h("h4", { className: "card-title", text: t("audit.manualClustersTitle") }),
        clusters.repeated_lessons.length === 0
          ? h("div", { className: "empty-state", text: t("audit.manualClustersEmpty") })
          : h(
              "div",
              { className: "kv-list" },
              clusters.repeated_lessons.map((item) =>
                h(
                  "div",
                  { className: "kv-row" },
                  h(
                    "div",
                    null,
                    h(
                      "div",
                      { className: "pill-row" },
                      h("code", { text: item.tag }),
                      badgeForPack(item.scope),
                      h("span", { className: "badge badge-warn", text: t("audit.countUnit", { count: item.count }) })
                    ),
                    h("div", { className: "card-subtitle", text: item.latest_summary })
                  ),
                  h("button", {
                    type: "button",
                    className: "btn btn-primary btn-sm",
                    text: t("audit.generateSkeletonBtn"),
                    onClick: async () => {
                      try {
                        const promo = await fetchLessonPromotion(item.tag);
                        openPromotionModal(ctx, promo);
                      } catch (err) {
                        showToast(err.message || t("audit.generateFailed"), "error");
                      }
                    },
                  })
                )
              )
            )
      ),
      h(
        "div",
        { className: "card" },
        h("h4", { className: "card-title", text: t("audit.ruleClustersTitle") }),
        clusters.repeated_rules.length === 0
          ? h("div", { className: "empty-state", text: t("audit.ruleClustersEmpty") })
          : h(
              "div",
              { className: "kv-list" },
              clusters.repeated_rules.map((item) =>
                h(
                  "div",
                  { className: "kv-row" },
                  h(
                    "div",
                    null,
                    h(
                      "div",
                      { className: "pill-row" },
                      h("code", { text: item.rule_id }),
                      badgeForPack(item.pack),
                      h("span", { className: "badge badge-warn", text: t("audit.countUnit", { count: item.count }) })
                    ),
                    h("div", {
                      className: "card-subtitle",
                      text: t("audit.reposPrefix", { repos: (item.repos || []).join(", ") || "-" }),
                    })
                  ),
                  h("button", {
                    type: "button",
                    className: "btn btn-secondary btn-sm",
                    text: t("audit.filterEventsBtn"),
                    onClick: () => {
                      viewState.selectedRule = item.rule_id;
                      for (const mr of matrixRows) {
                        mr.classList.toggle("selected-row", mr.dataset.ruleId === item.rule_id);
                      }
                      refreshEventsList();
                    },
                  })
                )
              )
            )
      )
    ),
    lessons.length > 0
      ? h(
          "div",
          { className: "kv-list" },
          h("div", { className: "card-subtitle", text: t("audit.recentLessons", { count: lessons.length }) }),
          lessons.slice(0, 6).map((ls) =>
            h(
              "div",
              { className: "kv-row" },
              h(
                "div",
                { className: "pill-row" },
                h("span", { className: "mono", text: ls.timestamp || "-" }),
                badgeForPack(ls.scope),
                h("code", { text: ls.tag || "-" }),
                h("span", { text: ls.summary || "-" })
              ),
              h("button", {
                type: "button",
                className: "btn btn-ghost btn-sm",
                text: t("audit.previewSkeletonBtn"),
                onClick: async () => {
                  try {
                    const promo = await fetchLessonPromotion(ls.tag);
                    openPromotionModal(ctx, promo);
                  } catch (err) {
                    showToast(err.message || t("audit.generateFailed"), "error");
                  }
                },
              })
            )
          )
        )
      : null
  );
  promotionCardRef.el = promotionCard;
  root.appendChild(promotionCard);

  // Log Storage & Safe Archive Card
  let archiveArmed = false;
  const archiveBtn = h("button", {
    type: "button",
    className: "btn btn-danger btn-sm",
    text: t("audit.archiveBtn"),
    onClick: async () => {
      if (!archiveArmed) {
        archiveArmed = true;
        archiveBtn.textContent = t("audit.archiveConfirmBtn");
        window.setTimeout(() => {
          archiveArmed = false;
          archiveBtn.textContent = t("audit.archiveBtn");
        }, 5000);
        return;
      }
      try {
        const res = await postArchiveLogs();
        showToast(t("audit.archiveSuccess", { count: res.count || 0 }));
        await ctx.reload();
      } catch (err) {
        showToast(err.message || t("audit.archiveFailed"), "error");
      }
    },
  });

  root.appendChild(
    h(
      "div",
      { className: "card" },
      h(
        "div",
        { className: "card-header" },
        h("h3", { className: "card-title", text: t("audit.storageTitle") }),
        archiveBtn
      ),
      h(
        "div",
        { className: "grid-4" },
        (logStats.files || []).map((f) =>
          h(
            "div",
            { className: "kpi-card" },
            h("div", { className: "kpi-label", text: `${localizeLogFileLabel(f.name, f.label)} (${f.name})` }),
            h("div", { className: "kpi-value", text: formatBytes(f.size_bytes) }),
            h("progress", {
              className: `progress-meter ${f.needs_archive ? "progress-meter-warn" : "progress-meter-ok"}`,
              value: f.rotate_pct || 0,
              max: 100,
            }),
            h("div", {
              className: "kpi-meta",
              text: t("audit.logFileMeta", { lines: f.line_count, pct: f.rotate_pct }),
            })
          )
        )
      ),
      (logStats.archives || []).length > 0
        ? h(
            "div",
            { className: "pill-row" },
            h("span", { className: "card-subtitle", text: t("audit.archivesLabel") }),
            logStats.archives.slice(0, 6).map((a) =>
              h("span", { className: "badge badge-muted", text: `${a.name} (${formatBytes(a.size_bytes)})` })
            )
          )
        : null
    )
  );

  await refreshEventsList();
}

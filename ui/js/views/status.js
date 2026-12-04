import { fetchStatus } from "../api.js";
import {
  badgeForStatusCode,
  clearEl,
  copyText,
  h,
  repoBasename,
} from "../dom.js";
import { t } from "../i18n.js";

function compactHomePath(fullPath) {
  if (!fullPath) {
    return "-";
  }
  const m = String(fullPath).match(/^\/(?:Users|home)\/[^/]+(\/.*)$/);
  return m ? `~${m[1]}` : fullPath;
}

function renderPathChip(fullPath) {
  return h("button", {
    type: "button",
    className: "path-chip",
    title: t("status.copyPathTitle", { path: fullPath }),
    text: compactHomePath(fullPath),
    onClick: () => copyText(fullPath, t("copy.path")),
  });
}

function renderAgentCard(agent) {
  const statusPill = agent.armed
    ? h("span", { className: "badge badge-ok", text: t("status.agentArmed") })
    : agent.partial
      ? h("span", { className: "badge badge-warn", text: t("status.agentPartial") })
      : h("span", { className: "badge badge-muted", text: t("status.agentUnarmed") });

  return h(
    "div",
    { className: "card" },
    h(
      "div",
      { className: "card-header" },
      h("h3", { className: "card-title", text: agent.name }),
      statusPill
    ),
    h(
      "div",
      { className: "kv-list" },
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: t("status.realtimeHooks") }),
        badgeForStatusCode(
          agent.hooks.status,
          agent.hooks.active ? t("status.hookActive") : t("status.hookInactive")
        )
      ),
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: t("status.hooksPath") }),
        renderPathChip(agent.hooks.path)
      ),
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: t("status.globalRules") }),
        badgeForStatusCode(
          agent.rules.status,
          agent.rules.active ? t("status.rulesLinked") : t("status.rulesUnlinked")
        )
      ),
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: t("status.rulesPath") }),
        renderPathChip(agent.rules.path)
      )
    )
  );
}

function renderStackBadges(stack) {
  if (!stack) {
    return h("span", { className: "badge badge-muted", text: t("status.genericRepo") });
  }
  const pills = [];
  if (stack.is_java_project) {
    pills.push(h("span", { className: "badge badge-info", text: stack.java_version ? `JDK ${stack.java_version}` : "Java" }));
    if (stack.spring_boot_version) {
      pills.push(h("span", { className: "badge badge-pack-common", text: `Boot ${stack.spring_boot_version}` }));
    }
    if (stack.dubbo_version) {
      pills.push(h("span", { className: "badge badge-pack-common", text: `Dubbo ${stack.dubbo_version}` }));
    }
    if (stack.mybatis_plus_version) {
      pills.push(h("span", { className: "badge badge-pack-team", text: `MP ${stack.mybatis_plus_version}` }));
    }
  }
  for (const lang of stack.languages || []) {
    if (lang === "java") {
      continue;
    }
    pills.push(h("span", { className: "badge badge-pack-common", text: lang }));
  }
  if (pills.length === 0) {
    return h("span", { className: "badge badge-muted", text: t("status.genericRepo") });
  }
  return h("div", { className: "pill-row" }, pills);
}

export async function renderStatusView(root, ctx) {
  const data = await fetchStatus();
  const doc = data.doctor || {};
  const repos = data.repos || [];
  const hooksData = data.agent_hooks || { summary: {}, recent: [] };
  const hookSummary = hooksData.summary || {};

  clearEl(root);

  root.appendChild(
    h(
      "div",
      { className: "page-header" },
      h(
        "div",
        null,
        h("h1", { className: "page-title", text: t("status.pageTitle") }),
        h("p", {
          className: "page-subtitle",
          text: t("status.pageSubtitle", { baseDir: doc.base_dir || "-" }),
        })
      ),
      h("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        text: t("status.copyDoctorBtn"),
        onClick: () => copyText("ai-guard doctor", t("copy.doctorCmd")),
      })
    )
  );

  const bannerClass = doc.all_ok
    ? "alert-banner alert-banner-ok"
    : "alert-banner alert-banner-error";
  const bannerTitle = doc.all_ok ? t("status.bannerOk") : t("status.bannerFail");
  const summaryStats = doc.summary || {};
  root.appendChild(
    h(
      "div",
      { className: bannerClass },
      h(
        "div",
        null,
        h("div", { className: "alert-banner-title", text: bannerTitle }),
        h("div", {
          className: "alert-banner-desc",
          text: `OK: ${summaryStats.ok || 0} · WARN: ${summaryStats.warn || 0} · FAIL: ${summaryStats.fail || 0} · INFO: ${summaryStats.info || 0}`,
        })
      ),
      h("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        text: t("status.copyInstallBtn"),
        onClick: () => copyText("./install.sh --setup-agents --verify-gate error", t("copy.installCmd")),
      })
    )
  );

  const armedCount = (doc.agents || []).filter((a) => a.armed).length;
  const totalRules = (doc.packs || []).reduce((acc, p) => acc + (p.rule_count || 0), 0);
  const shims = doc.hooks_shims || {};
  const vg = doc.verify_gate || {};

  root.appendChild(
    h(
      "div",
      { className: "grid-4" },
      h(
        "div",
        { className: "kpi-card" },
        h("div", { className: "kpi-label", text: t("status.kpiAgents") }),
        h("div", {
          className: `kpi-value ${armedCount === 3 ? "kpi-value-ok" : "kpi-value-warn"}`,
          text: `${armedCount} / ${(doc.agents || []).length}`,
        }),
        h("div", { className: "kpi-meta", text: "Antigravity · Claude Code · Codex" })
      ),
      h(
        "div",
        { className: "kpi-card" },
        h("div", { className: "kpi-label", text: t("status.kpiShims") }),
        h("div", {
          className: `kpi-value ${doc.hooks_path && doc.hooks_path.locked ? "kpi-value-ok" : "kpi-value-warn"}`,
          text: `${shims.executable || 0} / ${shims.total || 0}`,
        }),
        h("div", {
          className: "kpi-meta",
          text:
            doc.hooks_path && doc.hooks_path.locked
              ? t("status.hooksLocked")
              : t("status.hooksNotLocked"),
        })
      ),
      h(
        "div",
        { className: "kpi-card" },
        h("div", { className: "kpi-label", text: t("status.kpiRules") }),
        h("div", { className: "kpi-value", text: String(totalRules) }),
        h("div", {
          className: "kpi-meta",
          text: `verifyGate=${vg.mode || "warn"} (${vg.source || "default"})`,
        })
      ),
      h(
        "div",
        { className: "kpi-card" },
        h("div", { className: "kpi-label", text: t("status.kpiHooks") }),
        h("div", {
          className: `kpi-value ${(hookSummary.denies || 0) > 0 ? "kpi-value-warn" : ""}`,
          text: String(hookSummary.total || 0),
        }),
        h("div", {
          className: "kpi-meta",
          text: t("status.kpiHooksMeta", {
            denies: hookSummary.denies || 0,
            warns: hookSummary.warns || 0,
          }),
        })
      )
    )
  );

  root.appendChild(
    h(
      "div",
      { className: "grid-3" },
      (doc.agents || []).map((ag) => renderAgentCard(ag))
    )
  );

  const py = doc.python || {};
  const gitInfo = doc.git || {};
  const jdk = doc.jdk || {};
  const ad = doc.audit_dir || {};
  const hp = doc.hooks_path || {};

  root.appendChild(
    h(
      "div",
      { className: "grid-2" },
      h(
        "div",
        { className: "card" },
        h(
          "div",
          { className: "card-header" },
          h("h3", { className: "card-title", text: t("status.runtimeCardTitle") }),
          badgeForStatusCode(doc.all_ok ? "OK" : "FAIL", doc.all_ok ? t("status.healthy") : t("status.unhealthy"))
        ),
        h(
          "div",
          { className: "kv-list" },
          h(
            "div",
            { className: "kv-row" },
            h("span", { className: "kv-key", text: t("status.pythonEnv") }),
            h("span", { className: "kv-val", text: `${py.version || "-"} (>= ${py.min_version || "3.7"})` })
          ),
          h(
            "div",
            { className: "kv-row" },
            h("span", { className: "kv-key", text: t("status.gitVersion") }),
            h("span", { className: "kv-val", text: gitInfo.version || "-" })
          ),
          h(
            "div",
            { className: "kv-row" },
            h("span", { className: "kv-key", text: t("status.defaultJdk") }),
            h("span", { className: "kv-val", text: jdk.raw_version || "-" })
          ),
          h(
            "div",
            { className: "kv-row" },
            h("span", { className: "kv-key", text: t("status.globalHooksPath") }),
            renderPathChip(hp.current || t("status.unset"))
          ),
          h(
            "div",
            { className: "kv-row" },
            h("span", { className: "kv-key", text: t("status.verifyGate") }),
            h("span", { className: "kv-val", text: `${vg.mode || "warn"} (${vg.source || "default"})` })
          ),
          h(
            "div",
            { className: "kv-row" },
            h("span", { className: "kv-key", text: t("status.auditDir") }),
            renderPathChip(ad.path || "-")
          )
        )
      ),
      h(
        "div",
        { className: "card" },
        h(
          "div",
          { className: "card-header" },
          h("h3", { className: "card-title", text: t("status.packsCardTitle") }),
          h("span", {
            className: "card-subtitle",
            text: t("status.cliCount", { count: (doc.cli_tools || []).length }),
          })
        ),
        h(
          "div",
          { className: "kv-list" },
          (doc.packs || []).map((p) =>
            h(
              "div",
              { className: "kv-row" },
              h("span", { className: "kv-key", text: t("status.packRow", { name: p.name, scope: p.scope }) }),
              h("span", { className: "kv-val", text: t("status.ruleCount", { count: p.rule_count }) })
            )
          )
        ),
        h(
          "div",
          { className: "cli-grid" },
          (doc.cli_tools || []).map((tool) =>
            h(
              "div",
              { className: "cli-chip" },
              h("span", { text: tool.name }),
              badgeForStatusCode(
                tool.status,
                tool.executable
                  ? t("status.cliReady")
                  : tool.exists
                    ? t("status.cliNoPerm")
                    : t("status.cliMissing")
              )
            )
          )
        )
      )
    )
  );

  root.appendChild(
    h(
      "div",
      { className: "card" },
      h(
        "div",
        { className: "card-header" },
        h("h3", { className: "card-title", text: t("status.reposCardTitle") }),
        h("span", { className: "card-subtitle", text: t("status.reposCardSub") })
      ),
      repos.length === 0
        ? h("div", { className: "empty-state", text: t("status.reposEmpty") })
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
                  h("th", { text: t("status.colRepo") }),
                  h("th", { text: t("status.colBranch") }),
                  h("th", { text: t("status.colStack") }),
                  h("th", { text: t("status.colOverride") }),
                  h("th", { text: t("status.colVerify") }),
                  h("th", { className: "num-cell", text: t("status.colEvents") }),
                  h("th", { text: t("status.colAction") })
                )
              ),
              h(
                "tbody",
                null,
                repos.map((r) => {
                  const receipt = r.verify_receipt || {};
                  const receiptBadge = !r.exists
                    ? h("span", { className: "badge badge-muted", text: t("status.dirMissing") })
                    : receipt.matches_head
                      ? h("span", {
                          className: "badge badge-ok",
                          text: t("status.receiptMatched", { mode: receipt.mode || "ok" }),
                        })
                      : receipt.present
                        ? h("span", { className: "badge badge-warn", text: t("status.receiptExpired") })
                        : h("span", { className: "badge badge-muted", text: t("status.receiptMissing") });

                  const overrideBadge = r.local_hooks_override
                    ? h("span", {
                        className: "badge badge-warn",
                        text: t("status.overrideBadge", { path: r.local_hooks_override }),
                      })
                    : h("span", { className: "badge badge-ok", text: t("status.followGlobal") });

                  const branchNode = h(
                    "div",
                    { className: "pill-row" },
                    h("code", { text: r.branch || "-" }),
                    r.is_temp_branch
                      ? h("span", { className: "badge badge-warn", text: t("status.tempBranch") })
                      : null
                  );

                  return h(
                    "tr",
                    {
                      className: "clickable-row",
                      onClick: () => {
                        ctx.state.repo = r.repo_path;
                        const sel = document.getElementById("filter-repo");
                        if (sel) {
                          sel.value = r.repo_path;
                        }
                        window.location.hash = "#/audit";
                      },
                    },
                    h(
                      "td",
                      null,
                      h("div", { className: "mono", text: r.name }),
                      h("div", { className: "card-subtitle mono", text: compactHomePath(r.repo_path) })
                    ),
                    h("td", null, branchNode),
                    h("td", null, renderStackBadges(r.stack)),
                    h("td", null, overrideBadge),
                    h("td", null, receiptBadge),
                    h("td", { className: "num-cell", text: String(r.event_count || 0) }),
                    h("td", null, h("span", { className: "action-hint", text: t("status.viewAudit") }))
                  );
                })
              )
            )
          )
    )
  );

  const recentHooks = hooksData.recent || [];
  const byClient = hookSummary.by_client || {};
  root.appendChild(
    h(
      "div",
      { className: "card" },
      h(
        "div",
        { className: "card-header" },
        h("h3", { className: "card-title", text: t("status.hooksCardTitle") }),
        h(
          "div",
          { className: "pill-row" },
          Object.entries(byClient).map(([client, cnt]) =>
            h("span", { className: "badge badge-info", text: `${client}: ${cnt}` })
          )
        )
      ),
      recentHooks.length === 0
        ? h("div", { className: "empty-state", text: t("status.hooksEmpty") })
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
                  h("th", { text: t("status.colTime") }),
                  h("th", { text: t("status.colAgent") }),
                  h("th", { text: t("status.colPhase") }),
                  h("th", { text: t("status.colDecision") }),
                  h("th", { text: t("status.colRepo") }),
                  h("th", { text: t("status.colReasonTarget") })
                )
              ),
              h(
                "tbody",
                null,
                recentHooks.slice(0, 12).map((ev) =>
                  h(
                    "tr",
                    {
                      className: "clickable-row",
                      onClick: () =>
                        ctx.openDrawer({
                          kicker: `${ev.client || "agent"} · ${ev.hook_event || ""}`,
                          title:
                            ev.decision === "deny"
                              ? t("status.drawerDenyTitle")
                              : t("status.drawerWarnTitle"),
                          bodyNodes: [
                            h("pre", { className: "code-block", text: ev.target || "-" }),
                            h("div", { className: "card-subtitle", text: t("status.drawerReason") }),
                            h("p", { text: ev.reason || "-" }),
                            (ev.rule_ids || []).length > 0
                              ? h(
                                  "div",
                                  { className: "pill-row" },
                                  ev.rule_ids.map((rid) =>
                                    h("span", { className: "badge badge-error", text: rid })
                                  )
                                )
                              : null,
                          ],
                        }),
                    },
                    h("td", { className: "mono", text: ev.timestamp || "-" }),
                    h("td", null, h("span", { className: "badge badge-info", text: ev.client || "-" })),
                    h("td", { className: "mono", text: ev.hook_event || "-" }),
                    h("td", null, badgeForStatusCode(ev.decision === "deny" ? "FAIL" : "WARN", ev.decision || "-")),
                    h("td", { className: "mono", text: repoBasename(ev.repo_path) }),
                    h("td", { className: "truncate-cell", text: `${ev.reason || ""} (${ev.target || ""})` })
                  )
                )
              )
            )
          )
    )
  );
}

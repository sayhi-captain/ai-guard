import { fetchStatus } from "../api.js";
import {
  badgeForStatusCode,
  clearEl,
  copyText,
  h,
  repoBasename,
} from "../dom.js";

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
    title: `点击复制完整路径: ${fullPath}`,
    text: compactHomePath(fullPath),
    onClick: () => copyText(fullPath, "路径"),
  });
}

function renderAgentCard(agent) {
  const statusPill = agent.armed
    ? h("span", { className: "badge badge-ok", text: "已武装" })
    : agent.partial
      ? h("span", { className: "badge badge-warn", text: "部分接入" })
      : h("span", { className: "badge badge-muted", text: "未接入" });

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
        h("span", { className: "kv-key", text: "实时 Hooks" }),
        badgeForStatusCode(agent.hooks.status, agent.hooks.active ? "已激活" : "未接入")
      ),
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: "Hooks 路径" }),
        renderPathChip(agent.hooks.path)
      ),
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: "全局指令规则" }),
        badgeForStatusCode(agent.rules.status, agent.rules.active ? "已引用" : "未引用")
      ),
      h(
        "div",
        { className: "kv-row" },
        h("span", { className: "kv-key", text: "规则路径" }),
        renderPathChip(agent.rules.path)
      )
    )
  );
}

function renderStackBadges(stack) {
  if (!stack) {
    return h("span", { className: "badge badge-muted", text: "通用仓库" });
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
    return h("span", { className: "badge badge-muted", text: "通用仓库" });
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
        h("h1", { className: "page-title", text: "全局守护态势" }),
        h("p", {
          className: "page-subtitle",
          text: `基准目录 ${doc.base_dir || "-"} · 验证多端 AI Agent 护栏、Git 全局垫片与本机仓库防线状态`,
        })
      ),
      h("button", {
        type: "button",
        className: "btn btn-secondary btn-sm",
        text: "复制 CLI: ai-guard doctor",
        onClick: () => copyText("ai-guard doctor", "诊断命令"),
      })
    )
  );

  const bannerClass = doc.all_ok
    ? "alert-banner alert-banner-ok"
    : "alert-banner alert-banner-error";
  const bannerTitle = doc.all_ok
    ? "全部核心健康检查通过，守门员系统工作正常"
    : "检测到环境异常项，请核对下方检查明细";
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
        text: "复制接入命令 (--setup-agents)",
        onClick: () => copyText("./install.sh --setup-agents --verify-gate error", "安装命令"),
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
        h("div", { className: "kpi-label", text: "AI Agent 护栏激活" }),
        h("div", {
          className: `kpi-value ${armedCount === 3 ? "kpi-value-ok" : "kpi-value-warn"}`,
          text: `${armedCount} / ${(doc.agents || []).length}`,
        }),
        h("div", { className: "kpi-meta", text: "Antigravity · Claude Code · Codex" })
      ),
      h(
        "div",
        { className: "kpi-card" },
        h("div", { className: "kpi-label", text: "Git 全局垫片" }),
        h("div", {
          className: `kpi-value ${doc.hooks_path && doc.hooks_path.locked ? "kpi-value-ok" : "kpi-value-warn"}`,
          text: `${shims.executable || 0} / ${shims.total || 0}`,
        }),
        h("div", {
          className: "kpi-meta",
          text: doc.hooks_path && doc.hooks_path.locked ? "core.hooksPath 已锁定" : "core.hooksPath 未锁定",
        })
      ),
      h(
        "div",
        { className: "kpi-card" },
        h("div", { className: "kpi-label", text: "已加载防线规则" }),
        h("div", { className: "kpi-value", text: String(totalRules) }),
        h("div", {
          className: "kpi-meta",
          text: `verifyGate=${vg.mode || "warn"} (${vg.source || "default"})`,
        })
      ),
      h(
        "div",
        { className: "kpi-card" },
        h("div", { className: "kpi-label", text: "Agent 编辑期拦截记录" }),
        h("div", {
          className: `kpi-value ${(hookSummary.denies || 0) > 0 ? "kpi-value-warn" : ""}`,
          text: String(hookSummary.total || 0),
        }),
        h("div", {
          className: "kpi-meta",
          text: `阻断 ${hookSummary.denies || 0} · 提醒 ${hookSummary.warns || 0}`,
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
          h("h3", { className: "card-title", text: "运行基座与 Git 门禁" }),
          badgeForStatusCode(doc.all_ok ? "OK" : "FAIL", doc.all_ok ? "健康" : "异常")
        ),
        h(
          "div",
          { className: "kv-list" },
          h(
            "div",
            { className: "kv-row" },
            h("span", { className: "kv-key", text: "Python 运行环境" }),
            h("span", { className: "kv-val", text: `${py.version || "-"} (>= ${py.min_version || "3.7"})` })
          ),
          h(
            "div",
            { className: "kv-row" },
            h("span", { className: "kv-key", text: "Git 版本" }),
            h("span", { className: "kv-val", text: gitInfo.version || "-" })
          ),
          h(
            "div",
            { className: "kv-row" },
            h("span", { className: "kv-key", text: "默认 JDK" }),
            h("span", { className: "kv-val", text: jdk.raw_version || "-" })
          ),
          h(
            "div",
            { className: "kv-row" },
            h("span", { className: "kv-key", text: "全局 core.hooksPath" }),
            renderPathChip(hp.current || "(未设置)")
          ),
          h(
            "div",
            { className: "kv-row" },
            h("span", { className: "kv-key", text: "pre-push verifyGate" }),
            h("span", { className: "kv-val", text: `${vg.mode || "warn"} (${vg.source || "default"})` })
          ),
          h(
            "div",
            { className: "kv-row" },
            h("span", { className: "kv-key", text: "审计目录" }),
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
          h("h3", { className: "card-title", text: "规则包与 CLI 工具链" }),
          h("span", { className: "card-subtitle", text: `${(doc.cli_tools || []).length} 个可执行入口` })
        ),
        h(
          "div",
          { className: "kv-list" },
          (doc.packs || []).map((p) =>
            h(
              "div",
              { className: "kv-row" },
              h("span", { className: "kv-key", text: `规则包 ${p.name} [${p.scope}]` }),
              h("span", { className: "kv-val", text: `${p.rule_count} 条规则` })
            )
          )
        ),
        h(
          "div",
          { className: "cli-grid" },
          (doc.cli_tools || []).map((t) =>
            h(
              "div",
              { className: "cli-chip" },
              h("span", { text: t.name }),
              badgeForStatusCode(t.status, t.executable ? "就绪" : t.exists ? "无权限" : "缺失")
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
        h("h3", { className: "card-title", text: "本机活跃仓库守护快照" }),
        h("span", { className: "card-subtitle", text: "点击任意仓库直接跳转至对应审计明细与规则矩阵" })
      ),
      repos.length === 0
        ? h("div", { className: "empty-state", text: "暂无仓库审计记录；当任一仓库触发拦截或通过 --repo 启动时将在此显示。" })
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
                  h("th", { text: "仓库" }),
                  h("th", { text: "当前分支" }),
                  h("th", { text: "技术栈" }),
                  h("th", { text: "局部 Hooks 覆盖" }),
                  h("th", { text: "agent-verify 凭证" }),
                  h("th", { className: "num-cell", text: "审计事件" }),
                  h("th", { text: "操作" })
                )
              ),
              h(
                "tbody",
                null,
                repos.map((r) => {
                  const receipt = r.verify_receipt || {};
                  const receiptBadge = !r.exists
                    ? h("span", { className: "badge badge-muted", text: "目录不存在" })
                    : receipt.matches_head
                      ? h("span", { className: "badge badge-ok", text: `已匹配 (${receipt.mode || "ok"})` })
                      : receipt.present
                        ? h("span", { className: "badge badge-warn", text: "凭证已过期" })
                        : h("span", { className: "badge badge-muted", text: "未签发" });

                  const overrideBadge = r.local_hooks_override
                    ? h("span", { className: "badge badge-warn", text: `覆盖: ${r.local_hooks_override}` })
                    : h("span", { className: "badge badge-ok", text: "跟随全局" });

                  const branchNode = h(
                    "div",
                    { className: "pill-row" },
                    h("code", { text: r.branch || "-" }),
                    r.is_temp_branch
                      ? h("span", { className: "badge badge-warn", text: "LSN-008 旁路分支" })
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
                    h("td", null, h("span", { className: "action-hint", text: "查看审计 →" }))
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
        h("h3", { className: "card-title", text: "AI Agent 编辑期实时拦截动态 (agent_hooks.jsonl)" }),
        h(
          "div",
          { className: "pill-row" },
          Object.entries(byClient).map(([client, cnt]) =>
            h("span", { className: "badge badge-info", text: `${client}: ${cnt}` })
          )
        )
      ),
      recentHooks.length === 0
        ? h("div", { className: "empty-state", text: "暂无 Agent 编辑期拦截记录（当 Antigravity / Claude / Codex 触发 PreToolUse 或 PostToolUse 拦截时自动写入）。" })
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
                  h("th", { text: "时间" }),
                  h("th", { text: "Agent" }),
                  h("th", { text: "阶段" }),
                  h("th", { text: "决策" }),
                  h("th", { text: "仓库" }),
                  h("th", { text: "拦截原因 / 目标" })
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
                          title: ev.decision === "deny" ? "Agent 工具调用阻断详情" : "Agent 编辑期告警详情",
                          bodyNodes: [
                            h("pre", { className: "code-block", text: ev.target || "-" }),
                            h("div", { className: "card-subtitle", text: "原因" }),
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

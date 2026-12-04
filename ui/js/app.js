import {
  extractTokenFromHash,
  fetchAudit,
  fetchStatus,
  getStoredToken,
  setUnauthorizedHandler,
  storeToken,
} from "./api.js";
import { clearEl, h, showToast } from "./dom.js";
import { detectInitialLocale, getLocale, setLocale, t } from "./i18n.js";
import { renderAuditView } from "./views/audit.js";
import { renderRulesView } from "./views/rules.js";
import { renderStatusView } from "./views/status.js";

const THEME_STORAGE_KEY = "ai_guard_ui_theme";

const state = {
  route: "status",
  repo: "",
  pack: "all",
  since: "30d",
  auditRuleFilter: "",
  selectedRuleId: "",
  theme: "dark",
  repos: [],
};

let routeAbortController = null;
let chromeLoaded = false;

function getInitialTheme() {
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "light" || saved === "dark") {
      return saved;
    }
  } catch (err) {
    console.warn("localStorage read failed:", err);
  }
  return "dark";
}

function syncThemeButton() {
  const btn = document.getElementById("btn-theme");
  if (btn) {
    btn.textContent = state.theme === "light" ? t("topbar.themeDark") : t("topbar.themeLight");
  }
}

function applyTheme(theme) {
  state.theme = theme;
  if (theme === "light") {
    document.documentElement.setAttribute("data-theme", "light");
  } else {
    document.documentElement.removeAttribute("data-theme");
  }
  syncThemeButton();
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch (err) {
    console.warn("localStorage write failed:", err);
  }
}

function parseRoute() {
  const raw = (window.location.hash || "").replace(/^#\/?/, "").split("?")[0];
  if (raw === "audit" || raw === "rules" || raw === "status") {
    return raw;
  }
  return "status";
}

function syncNavActive(route) {
  const links = document.querySelectorAll(".nav-link");
  for (const link of links) {
    if (link.dataset.route === route) {
      link.classList.add("active");
    } else {
      link.classList.remove("active");
    }
  }
}

export function openDrawer({ kicker, title, bodyNodes }) {
  const backdrop = document.getElementById("drawer-backdrop");
  const drawer = document.getElementById("detail-drawer");
  const kickerEl = document.getElementById("drawer-kicker");
  const titleEl = document.getElementById("drawer-title");
  const bodyEl = document.getElementById("drawer-body");

  kickerEl.textContent = kicker || "";
  titleEl.textContent = title || "";
  clearEl(bodyEl);
  for (const node of bodyNodes || []) {
    if (node) {
      bodyEl.appendChild(node);
    }
  }
  backdrop.classList.remove("hidden");
  drawer.classList.remove("hidden");
}

export function closeDrawer() {
  document.getElementById("drawer-backdrop").classList.add("hidden");
  document.getElementById("detail-drawer").classList.add("hidden");
}

export function openModal({ title, bodyNodes }) {
  const backdrop = document.getElementById("modal-backdrop");
  const titleEl = document.getElementById("modal-title");
  const bodyEl = document.getElementById("modal-body");

  titleEl.textContent = title || "";
  clearEl(bodyEl);
  for (const node of bodyNodes || []) {
    if (node) {
      bodyEl.appendChild(node);
    }
  }
  backdrop.classList.remove("hidden");
}

export function closeModal() {
  document.getElementById("modal-backdrop").classList.add("hidden");
}

function showAuthOverlay(errorMsg = "") {
  const overlay = document.getElementById("auth-overlay");
  const errEl = document.getElementById("auth-error");
  overlay.classList.remove("hidden");
  if (errorMsg) {
    errEl.textContent = errorMsg;
    errEl.classList.remove("hidden");
  } else {
    errEl.textContent = "";
    errEl.classList.add("hidden");
  }
}

function hideAuthOverlay() {
  document.getElementById("auth-overlay").classList.add("hidden");
  document.getElementById("auth-error").classList.add("hidden");
}

function updateRepoSelector(repos) {
  const select = document.getElementById("filter-repo");
  if (!select || !Array.isArray(repos)) {
    return;
  }
  state.repos = repos;
  const current = state.repo;
  clearEl(select);
  select.appendChild(h("option", { value: "", text: t("filter.allRepos") }));
  for (const r of repos) {
    const label = `${r.name || r.repo_path} (${r.event_count || 0})`;
    select.appendChild(h("option", { value: r.repo_path, text: label }));
  }
  if (current && repos.some((r) => r.repo_path === current)) {
    select.value = current;
  } else if (current) {
    select.appendChild(h("option", { value: current, text: current }));
    select.value = current;
  }
}

function syncClearFiltersButton() {
  const btn = document.getElementById("btn-clear-filters");
  if (!btn) {
    return;
  }
  const hasFilter = Boolean(state.repo) || state.pack !== "all";
  btn.classList.toggle("hidden", !hasFilter);
}

function updateNavBadge(id, text, tone = "") {
  const el = document.getElementById(id);
  if (!el) {
    return;
  }
  if (!text) {
    el.textContent = "";
    el.className = "nav-badge hidden";
    return;
  }
  el.textContent = String(text);
  el.className = tone ? `nav-badge ${tone}` : "nav-badge";
}

async function refreshGlobalChrome() {
  syncClearFiltersButton();
  try {
    const [statusPayload, auditPayload] = await Promise.all([
      fetchStatus(),
      fetchAudit({ since: state.since === "all" ? "" : state.since, hide_release: "0" }),
    ]);

    if (statusPayload.locale) {
      detectInitialLocale(statusPayload.locale);
      syncThemeButton();
    }

    const verEl = document.getElementById("app-version");
    if (verEl && statusPayload.version) {
      verEl.textContent = `v${statusPayload.version} · Governance`;
    }
    const pill = document.getElementById("armed-pill");
    if (pill && statusPayload.doctor) {
      const doc = statusPayload.doctor;
      const agents = doc.agents || [];
      const armedAgents = agents.filter((a) => a.armed).length;
      const totalAgents = agents.length || 3;
      if (!doc.all_ok) {
        pill.className = "status-pill status-pill-error";
        pill.textContent = t("topbar.armedError");
      } else if (doc.hooks_path && !doc.hooks_path.locked) {
        pill.className = "status-pill status-pill-warn";
        pill.textContent = t("topbar.hooksUnlocked", { armed: armedAgents, total: totalAgents });
      } else {
        pill.className = "status-pill status-pill-ok";
        pill.textContent = t("topbar.armedOk", { armed: armedAgents, total: totalAgents });
      }

      const docIssues = ((doc.summary && doc.summary.fail) || 0) + ((doc.summary && doc.summary.warn) || 0);
      updateNavBadge(
        "nav-badge-status",
        docIssues > 0 ? String(docIssues) : "",
        doc.summary && doc.summary.fail > 0 ? "nav-badge-alert" : "nav-badge-warn"
      );

      const totalRules = (doc.packs || []).reduce((acc, p) => acc + (p.rule_count || 0), 0);
      updateNavBadge("nav-badge-rules", totalRules > 0 ? String(totalRules) : "");
    }

    const auditSummary = auditPayload.summary || {};
    if ((auditSummary.frozen_bypass_count || 0) > 0) {
      updateNavBadge("nav-badge-audit", `${auditSummary.frozen_bypass_count}!`, "nav-badge-alert");
    } else if ((auditSummary.pending_clusters_count || 0) > 0 || (auditSummary.overly_strict_count || 0) > 0) {
      const n = (auditSummary.pending_clusters_count || 0) + (auditSummary.overly_strict_count || 0);
      updateNavBadge("nav-badge-audit", String(n), "nav-badge-warn");
    } else {
      updateNavBadge("nav-badge-audit", "");
    }

    updateRepoSelector(auditPayload.repos || []);
    chromeLoaded = true;
    return { statusPayload, auditPayload };
  } catch (err) {
    console.warn("Global status refresh failed:", err);
    return null;
  }
}

async function renderCurrentRoute() {
  const root = document.getElementById("view-root");
  state.route = parseRoute();
  syncNavActive(state.route);
  syncClearFiltersButton();
  closeDrawer();

  if (routeAbortController) {
    routeAbortController.abort();
  }
  routeAbortController = new AbortController();

  if (!getStoredToken()) {
    showAuthOverlay();
    return;
  }

  clearEl(root);
  root.appendChild(h("div", { className: "card", text: t("app.loading") }));

  const ctx = {
    state,
    signal: routeAbortController.signal,
    isWideLayout: () => window.matchMedia("(min-width: 1360px)").matches,
    openDrawer,
    closeDrawer,
    openModal,
    closeModal,
    updateRepoSelector,
    navigateToAuditRule(ruleId) {
      state.auditRuleFilter = ruleId || "";
      window.location.hash = "#/audit";
    },
    navigateToRule(ruleId) {
      state.selectedRuleId = ruleId || "";
      window.location.hash = "#/rules";
    },
    reload() {
      return renderCurrentRoute();
    },
  };

  try {
    if (state.route === "status") {
      await renderStatusView(root, ctx);
    } else if (state.route === "audit") {
      await renderAuditView(root, ctx);
    } else {
      await renderRulesView(root, ctx);
    }
    if (!chromeLoaded) {
      await refreshGlobalChrome();
    }
  } catch (err) {
    clearEl(root);
    root.appendChild(
      h(
        "div",
        { className: "alert-banner alert-banner-error" },
        h(
          "div",
          null,
          h("div", { className: "alert-banner-title", text: t("app.loadError") }),
          h("div", { className: "alert-banner-desc", text: err.message || String(err) })
        ),
        h("button", {
          type: "button",
          className: "btn btn-secondary btn-sm",
          text: t("common.retry"),
          onClick: () => renderCurrentRoute(),
        })
      )
    );
  }
}

function bindEvents() {
  document.getElementById("filter-repo").addEventListener("change", (ev) => {
    state.repo = ev.target.value;
    renderCurrentRoute();
  });

  document.getElementById("filter-pack").addEventListener("change", (ev) => {
    state.pack = ev.target.value;
    renderCurrentRoute();
  });

  document.getElementById("filter-since").addEventListener("change", (ev) => {
    state.since = ev.target.value;
    refreshGlobalChrome();
    renderCurrentRoute();
  });

  document.getElementById("btn-clear-filters").addEventListener("click", () => {
    state.repo = "";
    state.pack = "all";
    document.getElementById("filter-repo").value = "";
    document.getElementById("filter-pack").value = "all";
    refreshGlobalChrome();
    renderCurrentRoute();
  });

  document.getElementById("btn-refresh").addEventListener("click", async () => {
    await refreshGlobalChrome();
    await renderCurrentRoute();
    showToast(t("toast.refreshed"));
  });

  document.getElementById("btn-lang").addEventListener("click", async () => {
    const next = getLocale() === "zh" ? "en" : "zh";
    setLocale(next);
    syncThemeButton();
    closeDrawer();
    closeModal();
    if (getStoredToken()) {
      await refreshGlobalChrome();
      await renderCurrentRoute();
    }
  });

  document.getElementById("btn-theme").addEventListener("click", () => {
    applyTheme(state.theme === "light" ? "dark" : "light");
  });

  document.getElementById("drawer-close").addEventListener("click", closeDrawer);
  document.getElementById("drawer-backdrop").addEventListener("click", closeDrawer);
  document.getElementById("modal-close").addEventListener("click", closeModal);
  document.getElementById("modal-backdrop").addEventListener("click", (ev) => {
    if (ev.target && ev.target.id === "modal-backdrop") {
      closeModal();
    }
  });

  document.getElementById("auth-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const input = document.getElementById("auth-token-input");
    const token = (input.value || "").trim();
    if (!token) {
      return;
    }
    storeToken(token);
    try {
      await fetchStatus();
      hideAuthOverlay();
      input.value = "";
      await refreshGlobalChrome();
      await renderCurrentRoute();
    } catch (err) {
      showAuthOverlay(err.message || t("auth.verifyFailed"));
    }
  });

  window.addEventListener("hashchange", () => {
    renderCurrentRoute();
  });

  window.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") {
      closeDrawer();
      closeModal();
    }
  });
}

async function bootstrap() {
  detectInitialLocale();
  applyTheme(getInitialTheme());
  setUnauthorizedHandler(() => showAuthOverlay(t("auth.expired")));
  extractTokenFromHash();
  bindEvents();

  if (!getStoredToken()) {
    showAuthOverlay();
    return;
  }

  await refreshGlobalChrome();
  await renderCurrentRoute();
}

bootstrap();

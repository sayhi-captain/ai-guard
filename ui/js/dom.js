// Safe DOM creation, formatting, and clipboard utilities (zero innerHTML for untrusted data).

import { t } from "./i18n.js";

const SVG_NS = "http://www.w3.org/2000/svg";

export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  if (props) {
    for (const [key, val] of Object.entries(props)) {
      if (val === undefined || val === null || val === false) {
        continue;
      }
      if (key === "className") {
        el.className = String(val);
      } else if (key === "text") {
        el.textContent = String(val);
      } else if (key.startsWith("on") && typeof val === "function") {
        el.addEventListener(key.slice(2).toLowerCase(), val);
      } else if (key === "dataset" && typeof val === "object") {
        for (const [dk, dv] of Object.entries(val)) {
          el.dataset[dk] = String(dv);
        }
      } else if (val === true) {
        el.setAttribute(key, "");
      } else {
        el.setAttribute(key, String(val));
      }
    }
  }
  appendChildren(el, children);
  return el;
}

export function svgEl(tag, attrs, ...children) {
  const el = document.createElementNS(SVG_NS, tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v !== undefined && v !== null) {
        el.setAttribute(k, String(v));
      }
    }
  }
  for (const child of children) {
    if (child !== null && child !== undefined && child !== false) {
      el.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
    }
  }
  return el;
}

function appendChildren(parent, children) {
  for (const child of children) {
    if (child === null || child === undefined || child === false) {
      continue;
    }
    if (Array.isArray(child)) {
      appendChildren(parent, child);
    } else if (child instanceof Node) {
      parent.appendChild(child);
    } else {
      parent.appendChild(document.createTextNode(String(child)));
    }
  }
}

export function clearEl(el) {
  while (el.firstChild) {
    el.removeChild(el.firstChild);
  }
}

export function showToast(message, tone = "ok") {
  const region = document.getElementById("toast-region");
  if (!region) {
    return;
  }
  const toast = h("div", {
    className: `toast ${tone === "error" ? "toast-error" : "toast-ok"}`,
    text: message,
  });
  region.appendChild(toast);
  window.setTimeout(() => {
    toast.remove();
  }, 2600);
}

export async function copyText(text, label) {
  const value = String(text || "");
  if (!value) {
    return;
  }
  const resolvedLabel = label || t("copy.defaultLabel");
  try {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      await navigator.clipboard.writeText(value);
    } else {
      const ta = document.createElement("textarea");
      ta.value = value;
      ta.setAttribute("readonly", "");
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    showToast(t("copy.success", { label: resolvedLabel }));
  } catch (err) {
    console.warn("Clipboard copy failed:", err);
    showToast(t("copy.failed", { label: resolvedLabel }), "error");
  }
}

export function formatBytes(bytes) {
  const n = Number(bytes || 0);
  if (n < 1024) {
    return `${n} B`;
  }
  if (n < 1024 * 1024) {
    return `${(n / 1024).toFixed(1)} KB`;
  }
  return `${(n / (1024 * 1024)).toFixed(2)} MB`;
}

export function repoBasename(repoPath) {
  if (!repoPath) {
    return "-";
  }
  const parts = String(repoPath).replace(/\\/g, "/").split("/").filter(Boolean);
  return parts.length > 0 ? parts[parts.length - 1] : repoPath;
}

export function badgeForPack(pack) {
  if (pack === "core" || pack === "common") {
    return h("span", { className: "badge badge-pack-common", text: pack });
  }
  if (pack === "java") {
    return h("span", { className: "badge badge-info", text: "java" });
  }
  if (pack === "team") {
    return h("span", { className: "badge badge-pack-team", text: "team" });
  }
  return h("span", { className: "badge badge-muted", text: pack || "unknown" });
}

export function badgeForSeverity(sev) {
  if (sev === "ERROR") {
    return h("span", { className: "badge badge-error", text: "ERROR" });
  }
  return h("span", { className: "badge badge-warn", text: sev || "WARN" });
}

export function badgeForStatusCode(statusCode, label) {
  if (statusCode === "frozen_bypass" || statusCode === "FAIL") {
    return h("span", { className: "badge badge-error", text: label || statusCode });
  }
  if (statusCode === "overly_strict" || statusCode === "occasional_bypass" || statusCode === "WARN") {
    return h("span", { className: "badge badge-warn", text: label || statusCode });
  }
  if (statusCode === "healthy" || statusCode === "OK") {
    return h("span", { className: "badge badge-ok", text: label || statusCode });
  }
  if (statusCode === "INFO") {
    return h("span", { className: "badge badge-info", text: label || statusCode });
  }
  return h("span", { className: "badge badge-muted", text: label || statusCode });
}

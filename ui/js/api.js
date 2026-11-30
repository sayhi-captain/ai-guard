// Authenticated API client for guard-ui loopback server.

const TOKEN_STORAGE_KEY = "java_guard_ui_token";
let onUnauthorizedCb = null;

export function setUnauthorizedHandler(fn) {
  onUnauthorizedCb = fn;
}

export function extractTokenFromHash() {
  const hash = window.location.hash || "";
  const match = hash.match(/token=([^&]+)/);
  if (!match) {
    return getStoredToken();
  }
  const token = decodeURIComponent(match[1]);
  storeToken(token);
  const cleanedHash = hash
    .replace(/([#&])token=[^&]*(&|$)/, (_, prefix, trailing) => (trailing ? prefix : ""))
    .replace(/^#&/, "#");
  const nextRoute = cleanedHash && cleanedHash !== "#" ? cleanedHash : "#/status";
  window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}${nextRoute}`);
  return token;
}

export function getStoredToken() {
  try {
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY) || "";
  } catch (err) {
    console.warn("sessionStorage read unavailable:", err);
    return "";
  }
}

export function storeToken(token) {
  try {
    window.sessionStorage.setItem(TOKEN_STORAGE_KEY, String(token || "").trim());
  } catch (err) {
    console.warn("sessionStorage write unavailable:", err);
  }
}

function buildQuery(params) {
  const usp = new URLSearchParams();
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== "") {
        usp.set(k, String(v));
      }
    }
  }
  const qs = usp.toString();
  return qs ? `?${qs}` : "";
}

async function requestJson(url, options = {}) {
  const token = getStoredToken();
  const headers = {
    Accept: "application/json",
    ...(options.headers || {}),
  };
  if (token) {
    headers["X-Guard-Token"] = token;
  }
  const resp = await window.fetch(url, {
    ...options,
    headers,
    cache: "no-store",
  });
  let payload = {};
  try {
    payload = await resp.json();
  } catch (err) {
    console.warn("Non-JSON response payload:", err);
    payload = {};
  }
  if (resp.status === 401) {
    if (typeof onUnauthorizedCb === "function") {
      onUnauthorizedCb();
    }
    throw new Error(payload.error || "Unauthorized: missing or invalid token");
  }
  if (!resp.ok) {
    throw new Error(payload.error || `HTTP ${resp.status}`);
  }
  return payload;
}

export function fetchStatus() {
  return requestJson("/api/status");
}

export function fetchAudit(params) {
  return requestJson(`/api/audit${buildQuery(params)}`);
}

export function fetchAuditEvents(params) {
  return requestJson(`/api/audit/events${buildQuery(params)}`);
}

export function fetchRules(params) {
  return requestJson(`/api/rules${buildQuery(params)}`);
}

export function fetchLessonPromotion(tag) {
  return requestJson(`/api/lessons/promote${buildQuery({ tag })}`);
}

export function postLesson(body) {
  return requestJson("/api/lessons", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function postArchiveLogs() {
  return requestJson("/api/audit/archive", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirm: true }),
  });
}

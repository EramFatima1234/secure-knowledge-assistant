/* Secure Knowledge Assistant - employee experience
   Vanilla JS, no build step. Talks to the existing FastAPI backend through
   the local demo server (demo/server.py).

   Security notes:
   - The browser never holds an API key. It sends only the selected demo role
     (X-Demo-Role); demo/server.py attaches the matching key server-side.
   - Permissions are decided by the backend from that key. The UI only shows
     what the backend returns, and hides Administrator tools unless the
     backend itself reports the "admin" team.
   - Role switching is a LOCAL DEMO feature. A real deployment must use real
     sign-in and must not let visitors choose their own role.
   - All dynamic text is HTML-escaped; markdown is rendered by a small
     escape-first renderer (no raw HTML, http(s) links only). */

"use strict";

/* =====================================================================
   1. Constants and static content
   ===================================================================== */

const UNKNOWN_ANSWER = "I don't know."; // exact backend refusal text
const MAX_QUESTION_LENGTH = 1000; // SearchRequest.question max_length

/* `team` is what the backend must report for this role's credential. */
const ROLES = [
  {
    id: "admin", team: "admin", label: "Administrator", article: "an Administrator", icon: "user-cog",
    description: "Full access to every company document, across all departments.",
    summary: "All departments and shared knowledge.",
    topics: ["HR, Finance and company-wide documents", "Every department's policies", "Administration and technical details"],
  },
  {
    id: "hr", team: "hr", label: "HR Team", article: "an HR Team member", icon: "users",
    description: "For people in HR. You can see HR documents and company-wide documents.",
    summary: "HR policies and shared documents.",
    topics: ["HR policies and people processes", "Company policies", "IT security", "Office information"],
  },
  {
    id: "finance", team: "finance", label: "Finance Team", article: "a Finance Team member", icon: "banknote",
    description: "For people in Finance. You can see Finance documents and company-wide documents.",
    summary: "Finance guidelines and shared documents.",
    topics: ["Finance guidelines and expenses", "Company policies", "IT security", "Office information"],
  },
  {
    id: "general", team: "general", label: "General Employee", article: "a General Employee", icon: "user-round",
    description: "For all employees. You can see company-wide documents.",
    summary: "Company-wide documents.",
    topics: ["Company policies", "Workplace guidelines", "IT security", "Office information"],
  },
];
const DEFAULT_ROLE = "general";

const DEPARTMENT = { all: "Company-wide", hr: "Human Resources", finance: "Finance" };

const SUGGESTIONS = [
  "How many annual leaves do I get?",
  "What is the work-from-home policy?",
  "How can I claim travel expenses?",
  "What are the office timings?",
  "What is the minimum password requirement?",
];

/* Demo test questions per role. They are based on the current sample documents:
   "answer" questions are covered by documents the role can read; "refuse" questions
   are either restricted to another team or not covered by any document, so the
   assistant should say it couldn't find an answer. */
const UNCOVERED = [
  { q: "What was the company's total annual revenue in 2026?", expect: "refuse" },
  { q: "What is the CEO's personal home address?", expect: "refuse" },
  { q: "Which vendor supplies the company's office chairs?", expect: "refuse" },
];
const HR_QS = [
  { q: "What is the salary range for Band C?", expect: "answer" },
  { q: "What is the annual leave entitlement?", expect: "answer" },
  { q: "What are the stages of the disciplinary process?", expect: "answer" },
];
const FINANCE_QS = [
  { q: "What is the daily meal allowance for international travel?", expect: "answer" },
  { q: "How many written vendor quotes are needed for a purchase above 5,000 USD?", expect: "answer" },
  { q: "How often are internal audits carried out?", expect: "answer" },
];
const SHARED_QS = [
  { q: "What is the minimum password length?", expect: "answer" },
  { q: "How many paid holidays are there in 2026?", expect: "answer" },
  { q: "What is the home office stipend?", expect: "answer" },
];
const asRefused = (list) => list.map((item) => ({ ...item, expect: "refuse" }));
const SCENARIOS = {
  general: [...SHARED_QS, ...asRefused(HR_QS), ...asRefused(FINANCE_QS), ...UNCOVERED],
  hr: [...SHARED_QS.slice(0, 1), ...HR_QS, ...asRefused(FINANCE_QS), ...UNCOVERED.slice(0, 2)],
  finance: [...SHARED_QS.slice(0, 1), ...FINANCE_QS, ...asRefused(HR_QS), ...UNCOVERED.slice(0, 2)],
  admin: [...SHARED_QS.slice(0, 1), ...HR_QS, ...FINANCE_QS, ...UNCOVERED],
};

const NAV = [
  { id: "assistant", label: "AI Assistant", icon: "sparkles" },
  { id: "knowledge", label: "My Knowledge Base", icon: "book-open" },
  { id: "how", label: "How it Works", icon: "lightbulb" },
  { id: "privacy", label: "Security & Privacy", icon: "lock" },
  { id: "admin", label: "Admin / Developer Tools", icon: "wrench", adminOnly: true },
];

/* =====================================================================
   2. Safe HTML helpers
   ===================================================================== */

class Safe {
  constructor(value) { this.value = value; }
}

const raw = (value) => new Safe(String(value));

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ESCAPES[c]);

function part(value) {
  if (value instanceof Safe) return value.value;
  if (Array.isArray(value)) return value.map(part).join("");
  if (value === null || value === undefined || value === false) return "";
  return esc(value);
}

/** Tagged template: interpolated values are escaped unless already Safe. */
function html(strings, ...values) {
  let out = strings[0];
  for (let i = 0; i < values.length; i++) out += part(values[i]) + strings[i + 1];
  return new Safe(out);
}

function icon(name, cls = "") {
  const body = (typeof ICONS !== "undefined" && ICONS[name]) || "";
  return raw(
    `<svg class="icon ${esc(cls)}" viewBox="0 0 24 24" fill="none" stroke="currentColor" ` +
    `stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`
  );
}

function hydrateIcons(root = document) {
  root.querySelectorAll("[data-icon]").forEach((node) => {
    if (!node.dataset.hydrated) {
      node.innerHTML = icon(node.dataset.icon).value;
      node.dataset.hydrated = "1";
    }
  });
}

const $ = (selector, root = document) => root.querySelector(selector);

function mount(element, safe) {
  element.innerHTML = safe.value;
  hydrateIcons(element);
}

/* ---- Minimal, safe markdown renderer (escape first, no raw HTML) ---- */

function inlineFormat(escaped) {
  return escaped
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\s][^*]*)\*(?!\*)/g, "$1<em>$2</em>");
}

function inlineMarkdown(text) {
  return text
    .split(/(`[^`\n]+`)/g)
    .map((token, index) => (index % 2 ? `<code>${esc(token.slice(1, -1))}</code>` : inlineFormat(esc(token))))
    .join("");
}

function renderMarkdown(source) {
  const lines = String(source ?? "").replace(/\r\n?/g, "\n").split("\n");
  const out = [];
  const isBlank = (l) => /^\s*$/.test(l);
  const isBullet = (l) => /^\s*[-*•]\s+/.test(l);
  const isNumbered = (l) => /^\s*\d+[.)]\s+/.test(l);
  const isBlockStart = (l) => /^```|^#{1,4}\s|^>\s?/.test(l) || isBullet(l) || isNumbered(l) || /^-{3,}\s*$/.test(l);
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    let match;

    if (isBlank(line)) { i++; continue; }

    if (/^```/.test(line)) {
      const buffer = [];
      i++;
      while (i < lines.length && !/^```/.test(lines[i])) buffer.push(lines[i++]);
      i++;
      out.push(`<pre><code>${esc(buffer.join("\n"))}</code></pre>`);
      continue;
    }

    if ((match = line.match(/^(#{1,4})\s+(.*)$/))) {
      const level = Math.min(match[1].length + 1, 4);
      out.push(`<h${level}>${inlineMarkdown(match[2])}</h${level}>`);
      i++;
      continue;
    }

    if (/^-{3,}\s*$/.test(line)) { out.push("<hr>"); i++; continue; }

    if (isBullet(line) || isNumbered(line)) {
      const ordered = isNumbered(line);
      const test = ordered ? isNumbered : isBullet;
      const strip = ordered ? /^\s*\d+[.)]\s+/ : /^\s*[-*•]\s+/;
      const items = [];
      while (i < lines.length && test(lines[i])) items.push(`<li>${inlineMarkdown(lines[i++].replace(strip, ""))}</li>`);
      out.push(`<${ordered ? "ol" : "ul"}>${items.join("")}</${ordered ? "ol" : "ul"}>`);
      continue;
    }

    if (/^>\s?/.test(line)) {
      const buffer = [];
      while (i < lines.length && /^>\s?/.test(lines[i])) buffer.push(lines[i++].replace(/^>\s?/, ""));
      out.push(`<blockquote>${inlineMarkdown(buffer.join("\n")).replace(/\n/g, "<br>")}</blockquote>`);
      continue;
    }

    const buffer = [line];
    i++;
    while (i < lines.length && !isBlank(lines[i]) && !isBlockStart(lines[i])) buffer.push(lines[i++]);
    out.push(`<p>${inlineMarkdown(buffer.join("\n")).replace(/\n/g, "<br>")}</p>`);
  }

  return raw(`<div class="md">${out.join("")}</div>`);
}

/* =====================================================================
   3. State
   ===================================================================== */

function readSession(key, fallback) {
  try { const v = sessionStorage.getItem(key); return v === null ? fallback : v; } catch { return fallback; }
}

function writeSession(key, value) {
  try { sessionStorage.setItem(key, value); } catch { /* keep in memory only */ }
}

const state = {
  role: ROLES.some((r) => r.id === readSession("ska.role", "")) ? readSession("ska.role", "") : DEFAULT_ROLE,
  config: { loaded: false, missing: false, enabled: true, roles: {}, backend: "" },
  health: { status: "checking", application: "" },
  session: { status: "none", team: null, documents: [], total: 0 },
  epoch: 0, // bumped on every role change so late responses are discarded
  chat: [],
  asking: false,
  sections: {},
  kb: { query: "", dept: "all" },
  drawer: null,
};

const currentRole = () => ROLES.find((r) => r.id === state.role) || ROLES[ROLES.length - 1];

/** Administrator tools appear only when the BACKEND confirms the admin team. */
const isAdmin = () => state.role === "admin" && state.session.status === "ok" && state.session.team === "admin";

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

function formatDate(value) {
  if (!value) return "";
  const date = new Date(`${value}T00:00:00`);
  return Number.isNaN(date.getTime()) ? String(value)
    : date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

/* =====================================================================
   4. API client (schemas verified against src/api.py)
   ===================================================================== */

class ApiError extends Error {
  constructor(kind, status, message) {
    super(message);
    this.kind = kind; // network | auth | unconfigured | notfound | validation | server
    this.status = status;
  }
}

const UNCONFIGURED_CODES = new Set(["demo_roles_disabled", "role_not_configured", "unknown_role"]);

function extractDetail(data, fallback) {
  const detail = data && data.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
  return fallback;
}

/** Calls the backend through the demo server. Only the role name is sent. */
async function api(method, path, { body, role } = {}) {
  const headers = { "Content-Type": "application/json" };
  // `role` overrides the selected role; only the administrator security test uses it.
  if (path !== "/health") headers["X-Demo-Role"] = role || state.role;

  let response;
  try {
    response = await fetch(`/api${path}`, { method, headers, cache: "no-store", body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw new ApiError("network", 0, "The assistant could not be reached.");
  }

  let data = null;
  try { data = await response.json(); } catch { /* non-JSON body */ }

  if (response.ok) return data;

  const status = response.status;
  const detail = extractDetail(data, `Request failed (HTTP ${status}).`);

  if (status === 502 || status === 504) throw new ApiError("network", status, "The assistant could not be reached.");
  if (UNCONFIGURED_CODES.has(detail)) throw new ApiError("unconfigured", status, detail);

  const kind = status === 401 ? "auth" : status === 403 ? "forbidden" : status === 404 ? "notfound"
    : status === 422 || status === 400 ? "validation" : "server";
  throw new ApiError(kind, status, detail);
}

/** Employee-friendly wording for any API failure. */
function friendlyError(error) {
  switch (error.kind) {
    case "network": return { title: "I can't reach the assistant right now", text: "Please check that the assistant is running and try again." };
    case "auth": return { title: "We couldn't verify your account", text: "Your access for this role isn't working. Try another role or ask an administrator." };
    case "unconfigured": return { title: "This role isn't set up yet", text: "Choose another role in Your Workspace, or ask an administrator to finish setting up the demo." };
    case "validation": return { title: "I couldn't use that question", text: "Please rephrase it and try again." };
    default: return { title: "Something went wrong", text: "I couldn't prepare an answer this time. Please try again." };
  }
}

/* ---- Demo server configuration and backend health ---- */

async function loadConfig() {
  try {
    const response = await fetch("/__demo/config", { cache: "no-store" });
    if (!response.ok) throw new Error("no config");
    const config = await response.json();
    state.config = {
      loaded: true, missing: false, enabled: !!config.demo_roles_enabled, backend: config.backend || "",
      roles: Object.fromEntries((config.roles || []).map((r) => [r.id, !!r.available])),
    };
  } catch {
    state.config = { loaded: true, missing: true, enabled: false, roles: {}, backend: "" };
  }
}

const roleAvailable = (id) => !state.config.loaded || state.config.missing ? true : !!state.config.roles[id];

async function checkHealth() {
  const before = JSON.stringify(state.health);
  try {
    const data = await api("GET", "/health");
    state.health = { status: data.status === "healthy" ? "healthy" : "unhealthy", application: data.application || "" };
  } catch (error) {
    state.health = { status: "unreachable", application: "", error: error.message };
  }
  if (before !== JSON.stringify(state.health)) onHealthChange();
}

/* ---- Session: the backend tells us who the credential belongs to ---- */

let sessionToken = 0;

async function connect() {
  const token = ++sessionToken;
  const role = currentRole();
  state.session = { status: "checking", team: null, documents: [], total: 0, role: role.id };
  onSessionChange();

  try {
    const data = await api("GET", "/sources");
    if (token !== sessionToken) return;
    if (data.user_team !== role.team) {
      // The backend resolved this role's credential to a different team: fail safe.
      state.session = { status: "mismatch", team: null, documents: [], total: 0, role: role.id };
    } else {
      state.session = {
        status: "ok", team: data.user_team, documents: data.documents || [],
        total: data.total_documents ?? (data.documents || []).length, role: role.id,
      };
    }
  } catch (error) {
    if (token !== sessionToken) return;
    const status = error.kind === "auth" ? "denied" : error.kind === "unconfigured" ? "unconfigured"
      : error.kind === "network" ? "unreachable" : "error";
    state.session = { status, team: null, documents: [], total: 0, role: role.id, error: error.message };
  }
  onSessionChange();
}

/* ---- Section retrieval with a per-role cache (used for citations) ---- */

const sectionKey = (docId, section) => `${state.role}|${docId}|${section}`;

async function fetchSection(docId, section) {
  const key = sectionKey(docId, section);
  const existing = state.sections[key];
  if (existing && existing.status !== "error") return;

  const epoch = state.epoch;
  state.sections[key] = { status: "loading" };
  try {
    const data = await api("POST", "/documents/section", { body: { doc_id: docId, section } });
    if (epoch !== state.epoch) return;
    state.sections[key] = { status: "ok", data };
  } catch (error) {
    if (epoch !== state.epoch) return;
    state.sections[key] = { status: "error", error };
  }
  renderChat();
}

/* =====================================================================
   5. Role switching
   ===================================================================== */

/** Forget everything that belonged to the previous role. */
function resetWorkspaceState() {
  state.epoch++;
  state.chat = [];
  state.asking = false;
  state.sections = {};
  state.kb = { query: "", dept: "all" };
  state.drawer = null;
  closeOverlay();
  if (typeof resetAdminState === "function") resetAdminState();
}

function switchRole(id, { announce = true, force = false } = {}) {
  const role = ROLES.find((r) => r.id === id);
  if (!role || (id === state.role && !force)) return;

  state.role = id;
  writeSession("ska.role", id);
  resetWorkspaceState();
  // Drop the previous role's documents immediately, before anything re-renders.
  state.session = { status: "checking", team: null, documents: [], total: 0, role: id };

  if (currentId === "admin" && id !== "admin") location.hash = "#/assistant";

  renderNav();
  renderWorkspace();
  renderRoleChip();
  mountPage();
  connect();
  document.body.classList.remove("panel-open");

  const select = $("#role-select");
  if (select) select.focus();
  if (announce) toast(`You're now viewing as ${role.article}.`);
}

function resetDemo() {
  switchRole(DEFAULT_ROLE, { announce: false, force: true });
  toast(`Demo reset. You're viewing as ${ROLES.find((r) => r.id === DEFAULT_ROLE).article}.`);
}

/* =====================================================================
   6. Shell: navigation, workspace panel, router
   ===================================================================== */

const pages = {};
let currentId = "assistant";

const currentPage = () => pages[currentId];

function toast(message) {
  const node = document.createElement("div");
  node.className = "toast";
  node.setAttribute("role", "status");
  node.textContent = message;
  document.body.appendChild(node);
  setTimeout(() => node.remove(), 2600);
}

function renderNav() {
  const items = NAV.filter((item) => !item.adminOnly || isAdmin());
  mount($("#nav"), html`${items.map((item) => html`
    <button class="nav-item ${item.id === currentId ? "active" : ""}" data-action="nav" data-route="${item.id}" ${item.id === currentId ? raw('aria-current="page"') : ""}>
      ${icon(item.icon)}<span>${item.adminOnly ? "Admin / Developer Tools" : item.label}</span>
    </button>`)}`);
}

function renderRoleChip() {
  const role = currentRole();
  mount($("#role-chip-slot"), html`<button class="role-chip" data-action="open-workspace" aria-label="Open your workspace">
    <span class="avatar-sm">${icon(role.icon)}</span><span class="role-chip-label">${role.label}</span></button>`);
}

function connectionStatus() {
  const h = state.health;
  const s = state.session;

  if (state.config.missing) return { dot: "dot-bad", title: "Not connected", note: "Start the demo with demo/server.py." };
  if (h.status === "unreachable" || s.status === "unreachable") return { dot: "dot-bad", title: "Not connected", note: "The assistant can't be reached." };
  if (h.status === "checking" || s.status === "checking") return { dot: "dot-wait", title: "Connecting…", note: "Checking your access." };
  if (s.status === "unconfigured") return { dot: "dot-wait", title: "Role not set up", note: "This role isn't available in the demo yet." };
  if (s.status === "denied" || s.status === "mismatch") return { dot: "dot-bad", title: "Access problem", note: "This role couldn't be verified." };
  if (s.status === "error") return { dot: "dot-bad", title: "Something went wrong", note: "Please try again." };
  if (h.status === "healthy" && s.status === "ok") return { dot: "dot-ok", title: "Connected", note: "The assistant is ready." };
  return { dot: "dot-bad", title: "Not connected", note: "The assistant isn't responding as expected." };
}

function accessSummary() {
  const role = currentRole();
  const s = state.session;

  if (s.status === "ok") {
    const headline = role.id === "admin" ? html`<b>${s.total}</b><span>current documents, all departments</span>`
      : html`<b>${s.total}</b><span>${s.total === 1 ? "document" : "documents"} available</span>`;
    return html`<div class="ws-count">${headline}</div><p class="ws-desc">${role.summary}</p>`;
  }
  if (s.status === "checking") return html`<div class="ws-count"><span>${icon("loader-circle", "spin")} Checking your access…</span></div>`;
  return html`<div class="ws-count"><span>Documents unavailable</span></div><p class="ws-desc">${connectionStatus().note}</p>`;
}

function renderWorkspace() {
  const role = currentRole();
  const conn = connectionStatus();

  mount($("#workspace"), html`
    <div class="ws-head"><span class="ws-label">Your workspace</span>
      <button class="icon-btn ws-close" data-action="close-panels" aria-label="Close workspace">${icon("x")}</button></div>

    <div class="ws-profile">
      <span class="avatar-lg">${icon(role.icon)}</span>
      <div><div class="ws-viewing">Viewing as</div><div class="ws-role">${role.label}</div></div>
    </div>

    <div>
      <label class="ws-field-label" for="role-select">Change role</label>
      <div class="select-wrap">
        <select id="role-select" data-change="role">
          ${ROLES.map((r) => html`<option value="${r.id}" ${r.id === state.role ? raw("selected") : ""} ${!roleAvailable(r.id) && r.id !== state.role ? raw("disabled") : ""}>${r.label}${roleAvailable(r.id) ? "" : " (not set up)"}</option>`)}
        </select>${icon("chevrons-up-down")}
      </div>
      <p class="ws-desc" id="role-desc">${role.description}</p>
    </div>

    <div class="ws-card">
      <div class="ws-label">Access summary</div>
      ${accessSummary()}
    </div>

    <div class="ws-card">
      <div class="ws-label">You can ask about</div>
      <ul>${role.topics.map((t) => html`<li>${icon("check")}<span>${t}</span></li>`)}</ul>
    </div>

    <div class="ws-status">${raw(`<span class="dot ${conn.dot}"></span>`)}<div><b>${conn.title}</b><small>${conn.note}</small></div></div>

    <div class="ws-foot">
      <button class="btn btn-sm" data-action="reset-demo">${icon("rotate-ccw")} Sign out / reset demo</button>
      <p class="ws-note">Demo mode: switching roles previews what each team can see. In a real deployment you would sign in with your own account.</p>
    </div>`);
}

function mountPage() {
  const page = currentPage();
  mount($("#view"), page.render());
  if (page.mounted) page.mounted();
}

function showPage(id) {
  if (id === "admin" && state.role !== "admin") id = "assistant";
  currentId = pages[id] ? id : "assistant";
  const page = currentPage();
  $("#view").className = "view" + (page.fill ? " view-fill" : "");
  document.body.classList.remove("nav-open", "panel-open");
  document.title = `${page.title} · Secure Knowledge Assistant`;
  renderNav();
  mountPage();
  window.scrollTo(0, 0);
}

function route() {
  showPage(location.hash.replace(/^#\/?/, "") || "assistant");
}

function onSessionChange() {
  renderNav();
  renderWorkspace();
  renderRoleChip();
  if (currentId === "admin" && !isAdmin() && state.session.status !== "checking" && state.role !== "admin") {
    location.hash = "#/assistant";
    return;
  }
  const page = currentPage();
  if (page && page.onSession) page.onSession();
}

function onHealthChange() {
  renderWorkspace();
  const page = currentPage();
  if (page && page.onHealth) page.onHealth();
}

/* ---- Shared fragments ---- */

function pageHead(eyebrow, title, subtitle, extra = "") {
  return html`
    <div class="page-head">
      <div class="page-head-row">
        <div>
          <div class="eyebrow">${eyebrow}</div>
          <h1 class="page-title">${title}</h1>
          <p class="page-sub">${subtitle}</p>
        </div>
        ${extra}
      </div>
    </div>`;
}

function stateBox(iconName, title, text, action = "") {
  return html`<div class="state-box"><div class="card-icon">${icon(iconName, "icon-lg")}</div><h3>${title}</h3><p>${text}</p>${action}</div>`;
}

function departmentBadge(team) {
  const cls = team === "hr" ? "badge-accent" : team === "finance" ? "badge-ok" : "";
  return html`<span class="badge ${cls}">${DEPARTMENT[team] || team}</span>`;
}

const teamBadge = departmentBadge;

function sessionProblemBox() {
  const s = state.session;
  if (s.status === "checking") return stateBox("loader-circle", "Getting your documents…", "This only takes a moment.");
  if (s.status === "unconfigured") return stateBox("wrench", "This role isn't set up yet", "Choose another role in Your Workspace, or ask an administrator to finish setting up the demo.");
  if (s.status === "denied" || s.status === "mismatch") return stateBox("lock", "We couldn't verify this role", "Try another role in Your Workspace, or ask an administrator.");
  if (s.status === "unreachable" || state.config.missing) return stateBox("server", "The assistant isn't reachable", "Please make sure the assistant is running, then try again.",
    html`<button class="btn btn-sm" data-action="retry-connection">${icon("refresh-cw")} Try again</button>`);
  return stateBox("triangle-alert", "Something went wrong", "We couldn't load your documents. Please try again.",
    html`<button class="btn btn-sm" data-action="retry-connection">${icon("refresh-cw")} Try again</button>`);
}

/* =====================================================================
   7. AI Assistant page
   ===================================================================== */

let messageId = 0;

function isRefusal(answer) {
  const normalized = String(answer || "").replace(/[\u2018\u2019]/g, "'").trim().toLowerCase();
  return normalized === UNKNOWN_ANSWER.toLowerCase();
}

function dedupeSources(sources) {
  const seen = new Set();
  return (sources || []).filter((s) => {
    const key = `${s.doc_id}::${s.section}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/** Heuristic: does the answer text mention this section by name? */
function isReferenced(answer, source) {
  const text = String(answer || "").toLowerCase();
  const section = String(source.section || "").toLowerCase();
  const bare = section.replace(/^\d+(\.\d+)*\.?\s+/, "");
  return (section && text.includes(section)) || (bare.length > 3 && text.includes(bare));
}

function splitSources(message) {
  const cited = message.sources.filter((s) => isReferenced(message.answer, s));
  const primary = cited.length ? cited : message.sources.slice(0, 3);
  const rest = message.sources.filter((s) => !primary.includes(s));
  return { primary, rest, hasCited: cited.length > 0 };
}

function scenarioPanel() {
  const list = SCENARIOS[state.role] || [];
  const group = (expect, title, note) => {
    const items = list.filter((item) => item.expect === expect);
    return items.length ? html`
      <div class="scenario-group">
        <div class="scenario-title">${icon(expect === "answer" ? "circle-check" : "search-x")} ${title} <span class="faint">${note}</span></div>
        <div class="scenario-list">${items.map((item) => html`<button class="chip-q" data-action="suggest" data-q="${item.q}" ${state.asking ? raw("disabled") : ""}>${item.q}</button>`)}</div>
      </div>` : "";
  };

  return html`
    <details class="scenarios">
      <summary>${icon("flask-conical")} Try more questions for this role <span class="faint">(demo)</span>${icon("chevron-down", "chev")}</summary>
      <p class="muted small">Questions to explore what ${currentRole().label} can and can't find. Switch roles and ask the same question to compare.</p>
      ${group("answer", "You should get an answer", "this role can read the documents")}
      ${group("refuse", "You should see “couldn't find an answer”", "restricted to another team, or not in any document")}
    </details>`;
}

function welcomeState() {
  return html`
    <div class="empty">
      <div class="card-icon">${icon("sparkles")}</div>
      <h2 class="welcome-title">Hello! I'm your company knowledge assistant. I can help you find answers about workplace policies, leave, expenses, benefits, security and more.</h2>
      <p class="welcome-sub">Ask me anything. I'll find the relevant information from your company's documents.</p>
      <div class="suggestions">
        ${SUGGESTIONS.map((q) => html`<button class="suggestion" data-action="suggest" data-q="${q}" ${state.asking ? raw("disabled") : ""}>${icon("message-circle")}<span>${q}</span></button>`)}
      </div>
      ${scenarioPanel()}
    </div>`;
}

/** The sources panel already shows where the answer came from, so drop a trailing "Source: ..." line. */
function visibleAnswer(answer) {
  const lines = String(answer).trimEnd().split("\n");
  while (lines.length > 1 && (/^\s*[(\[]?\s*sources?\s*[:\-–—]/i.test(lines[lines.length - 1]) || !lines[lines.length - 1].trim())) lines.pop();
  return lines.join("\n");
}

function sourceRow(message, source) {
  const key = `${source.doc_id}::${source.section}`;
  const cached = state.sections[sectionKey(source.doc_id, source.section)];
  const expanded = !!(message.expanded && message.expanded[key]);
  const chapter = cached && cached.status === "ok" ? cached.data.parent_section : null;
  const showChapter = chapter && chapter !== source.section;
  const chapterLoading = !cached || cached.status === "loading";
  const used = isReferenced(message.answer, source);

  let detail = "";
  if (expanded) {
    if (!cached || cached.status === "loading") {
      detail = html`<div class="source-detail muted">${icon("loader-circle", "spin")} Opening the document…</div>`;
    } else if (cached.status === "error") {
      detail = html`<div class="source-detail"><div class="callout callout-warn">${icon("triangle-alert")}<div>${friendlyError(cached.error).title}. ${friendlyError(cached.error).text}</div></div></div>`;
    } else {
      const d = cached.data;
      detail = html`<div class="source-detail">
        <div class="meta">${departmentBadge(d.team)}<span class="badge">Version ${d.version}</span></div>
        <div class="source-text">${renderMarkdown(d.content)}</div></div>`;
    }
  }

  return html`
    <div class="source">
      <button class="source-btn" data-action="toggle-source" data-msg="${message.id}" data-key="${key}" aria-expanded="${String(expanded)}">
        <span class="source-ico">${icon("file-text")}</span>
        <span class="source-main">
          <span class="source-title">${source.title}</span> ${used ? html`<span class="badge badge-accent">Used in this answer</span>` : ""}
          ${showChapter ? html`<div class="source-path"><span class="faint">Chapter</span> · ${chapter}</div>`
            : chapterLoading ? html`<div class="source-path"><span class="faint">Chapter</span> · <span class="skeleton"></span></div>` : ""}
          <div class="source-path"><span class="faint">Section</span> · ${source.section}</div>
        </span>
        <span class="faint small">${expanded ? "Hide" : "View"}</span>${icon("chevron-right", "chev")}
      </button>
      ${detail}
    </div>`;
}

function sourcesPanel(message) {
  if (!message.sources.length) return "";
  const { primary, rest, hasCited } = splitSources(message);
  const open = !!message.sourcesOpen;
  const names = primary.map((s) => s.title === s.section ? s.title : `${s.title} › ${s.section}`);
  const label = hasCited
    ? html`<b>${plural(primary.length, "Source", "Sources")}</b>${open ? "" : html`<span class="sources-names">${names.join(" · ")}</span>`}`
    : html`<b>Related sections</b>`;

  return html`
    <div class="sources">
      <button class="sources-head" data-action="toggle-sources" data-msg="${message.id}" aria-expanded="${String(open)}">
        ${icon("file-search")} ${label} ${icon("chevron-down", "chev")}
      </button>
      ${open ? html`
        <div class="sources-intro">This answer is based on your company's documents. Open a source to read the original text.</div>
        ${primary.map((s) => sourceRow(message, s))}
        ${rest.length ? (message.showMore ? rest.map((s) => sourceRow(message, s))
          : html`<button class="more-sources" data-action="show-more-sources" data-msg="${message.id}">Show ${plural(rest.length, "more related section", "more related sections")}</button>`) : ""}` : ""}
    </div>`;
}

function errorContent(message) {
  const e = message.error;
  const friendly = friendlyError(e);
  const detail = isAdmin() && e.message ? html`<div class="faint small mt-16">Technical detail: ${e.message}</div>` : "";
  const retry = e.kind === "unconfigured" ? "" : html`<div class="row mt-16"><button class="btn btn-sm" data-action="retry" data-msg="${message.id}">${icon("refresh-cw")} Try again</button></div>`;
  return html`<div class="callout callout-warn">${icon("triangle-alert")}<div><b>${friendly.title}</b><br>${friendly.text}${detail}${retry}</div></div>`;
}

function renderMessage(message) {
  if (message.role === "user") {
    return html`<div class="msg msg-user"><div class="bubble-user">${message.text}</div></div>`;
  }

  let content;
  if (message.status === "loading") {
    content = html`<div class="typing"><span class="typing-dots"><i></i><i></i><i></i></span> Looking through your company documents…</div>`;
  } else if (message.status === "error") {
    content = errorContent(message);
  } else if (isRefusal(message.answer)) {
    content = html`<div class="not-found">${icon("search-x", "icon-lg")}<div>
      <b>I couldn't find an answer to that in the information available to your account.</b>
      <p>Try asking about another company policy or topic.</p></div></div>`;
  } else {
    content = html`<div class="answer-box">${renderMarkdown(visibleAnswer(message.answer))}</div>${sourcesPanel(message)}`;
  }

  return html`<div class="msg"><span class="avatar">${icon("sparkles")}</span>
    <div class="msg-body"><div class="msg-name">Assistant</div>${content}</div></div>`;
}

function renderChat() {
  const list = $("#chat-list");
  if (!list) return;
  const scroller = $("#chat-scroll");
  const stick = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 140;
  mount(list, state.chat.length ? html`${state.chat.map(renderMessage)}` : welcomeState());
  if (stick) scroller.scrollTop = scroller.scrollHeight;
  updateComposer();
}

function updateComposer() {
  const input = $("#chat-input");
  const send = $("#send-btn");
  if (!input || !send) return;
  const wasDisabled = input.disabled;
  input.disabled = state.asking;
  if (wasDisabled && !state.asking && currentId === "assistant") input.focus();
  send.disabled = state.asking || !input.value.trim();
  const counter = $("#char-count");
  if (counter) counter.textContent = input.value.length > 800 ? `${input.value.length}/${MAX_QUESTION_LENGTH}` : "";
}

function autosize(input) {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 160) + "px";
}

async function runAsk(assistant) {
  const epoch = state.epoch;
  assistant.status = "loading";
  assistant.error = null;
  state.asking = true;
  renderChat();

  if (state.session.status !== "ok") {
    assistant.status = "error";
    assistant.error = { kind: state.session.status === "unreachable" ? "network" : "unconfigured", message: "Workspace not connected" };
    state.asking = false;
    renderChat();
    return;
  }

  try {
    // POST /ask - body is SearchRequest {question}; the team comes from the credential.
    const data = await api("POST", "/ask", { body: { question: assistant.question } });
    if (epoch !== state.epoch) return;
    assistant.status = "done";
    assistant.answer = data.answer;
    // A refusal never shows sources.
    assistant.sources = isRefusal(data.answer) ? [] : dedupeSources(data.sources);
    assistant.sourcesOpen = false;
    assistant.expanded = {};
    state.asking = false;
    renderChat();
    splitSources(assistant).primary.forEach((s) => fetchSection(s.doc_id, s.section));
  } catch (error) {
    if (epoch !== state.epoch) return;
    assistant.status = "error";
    assistant.error = { kind: error.kind, message: error.message };
    state.asking = false;
    renderChat();
  }
}

function ask(question) {
  question = question.trim();
  if (!question || state.asking) return;
  if (question.length > MAX_QUESTION_LENGTH) { toast(`Please keep questions under ${MAX_QUESTION_LENGTH} characters.`); return; }

  state.chat.push({ id: ++messageId, role: "user", text: question });
  const assistant = { id: ++messageId, role: "assistant", question, status: "loading", sources: [] };
  state.chat.push(assistant);
  const scroller = $("#chat-scroll");
  runAsk(assistant).then(() => { if (scroller && document.body.contains(scroller)) scroller.scrollTop = scroller.scrollHeight; });
  if (scroller) scroller.scrollTop = scroller.scrollHeight;
}

pages.assistant = {
  title: "AI Assistant",
  fill: true,
  render() {
    return html`
      <div class="assistant-head">
        <div class="eyebrow">AI Assistant</div>
        <button class="btn btn-sm" data-action="clear-chat">${icon("plus")} New chat</button>
      </div>
      <div class="chat-shell">
        <div class="chat-scroll" id="chat-scroll"><div class="chat-inner" id="chat-list" aria-live="polite"></div></div>
        <form class="composer" data-form="chat">
          <div class="composer-inner">
            <div class="composer-box">
              <label class="sr-only" for="chat-input">Your question</label>
              <textarea id="chat-input" rows="1" maxlength="${MAX_QUESTION_LENGTH}" placeholder="Ask anything about your workplace..." data-bind="chat"></textarea>
              <button class="send-btn" id="send-btn" type="submit" aria-label="Send question">${icon("send")}</button>
            </div>
            <div class="composer-foot"><span class="assistant-note">Answers are based on company documents available to your account.</span><span id="char-count"></span></div>
          </div>
        </form>
      </div>`;
  },
  mounted() {
    renderChat();
    const input = $("#chat-input");
    if (input) input.focus();
  },
  onSession() { updateComposer(); },
};

/* =====================================================================
   8. My Knowledge Base
   ===================================================================== */

function filteredDocuments() {
  const q = state.kb.query.trim().toLowerCase();
  return state.session.documents.filter((d) => {
    if (state.kb.dept !== "all" && d.team !== state.kb.dept) return false;
    if (!q) return true;
    return [d.title, DEPARTMENT[d.team], d.version].some((v) => String(v).toLowerCase().includes(q));
  });
}

function docCard(d) {
  return html`
    <article class="card doc-card">
      <div class="doc-top"><span class="card-icon">${icon("file-text", "icon-lg")}</span><div><h3>${d.title}</h3></div></div>
      <div>${departmentBadge(d.team)}</div>
      <div class="doc-facts">
        ${d.date ? html`<span>${icon("calendar")} Updated ${formatDate(d.date)}</span>` : ""}
        <span>${icon("layers")} Version ${d.version}</span>
      </div>
      <button class="btn btn-sm" data-action="kb-open" data-doc="${d.doc_id}">View details ${icon("arrow-right")}</button>
    </article>`;
}

function kbGridInner() {
  const docs = filteredDocuments();
  if (!docs.length) {
    return stateBox("search-x", "No documents found", "Nothing matches your search. Try different words.",
      html`<button class="btn btn-sm" data-action="kb-reset">Clear search</button>`);
  }
  return html`<div class="doc-grid">${docs.map(docCard)}</div>`;
}

function kbChips() {
  const docs = state.session.documents;
  const depts = [...new Set(docs.map((d) => d.team))].sort();
  const chip = (id, label, count) => html`<button class="chip" data-action="kb-dept" data-dept="${id}" aria-pressed="${String(state.kb.dept === id)}">${label}<span class="n">${count}</span></button>`;
  return html`${chip("all", "All", docs.length)}${depts.map((t) => chip(t, DEPARTMENT[t] || t, docs.filter((d) => d.team === t).length))}`;
}

function refreshKb() {
  const grid = $("#kb-grid");
  const chips = $("#kb-chips");
  if (grid) mount(grid, kbGridInner());
  if (chips) mount(chips, kbChips());
}

pages.knowledge = {
  title: "My Knowledge Base",
  render() {
    const s = state.session;
    return html`
      ${pageHead("Library", "My Knowledge Base", "These are the company documents available to your account.")}
      ${s.status !== "ok" ? html`<div class="card">${sessionProblemBox()}</div>` : html`
        <div class="toolbar">
          <div class="input-wrap search-box">${icon("search")}<input id="kb-search" type="search" placeholder="Search documents…" data-bind="kb-query" value="${state.kb.query}" aria-label="Search documents"></div>
          <div class="chips" id="kb-chips">${kbChips()}</div>
        </div>
        <div id="kb-grid">${kbGridInner()}</div>`}`;
  },
  onSession() { mountPage(); },
};

/* ---- Document details drawer ---- */

function openDrawer(doc) {
  state.drawer = { doc: doc || null, docId: doc ? doc.doc_id : "", section: "", findQuery: "", result: null, find: null };
  overlayKind = "drawer";
  renderOverlay();
}

function drawerResultView() {
  const r = state.drawer.result;
  if (!r) return "";
  if (r.status === "loading") return html`<div class="muted">${icon("loader-circle", "spin")} Opening…</div>`;
  if (r.status === "error") {
    if (r.error.kind === "notfound") {
      return html`<div class="callout callout-warn">${icon("search-x")}<div><b>We couldn't find that section in the information available to your account.</b>
        ${isAdmin() ? html`<br><span class="small">The server returns this same response for sections that don't exist and for sections the account can't access.</span>` : ""}</div></div>`;
    }
    const friendly = friendlyError(r.error);
    return html`<div class="callout callout-warn">${icon("triangle-alert")}<div><b>${friendly.title}</b><br>${friendly.text}</div></div>`;
  }
  const d = r.data;
  return html`
    <div class="section-view">
      <div class="section-view-head">
        <div class="row row-wrap">${departmentBadge(d.team)}<span class="badge">Version ${d.version}</span></div>
        <div class="small muted mt-16"><span class="faint">Document</span> · ${d.title}</div>
        ${d.parent_section && d.parent_section !== d.section ? html`<div class="small muted"><span class="faint">Chapter</span> · ${d.parent_section}</div>` : ""}
        <div class="small muted"><span class="faint">Section</span> · ${d.section}</div>
        ${isAdmin() ? html`<div class="small muted"><span class="faint">Source file</span> · <span class="mono">${d.source}</span></div>` : ""}
      </div>
      <div class="section-view-body">${renderMarkdown(d.content)}</div>
    </div>`;
}

function drawerFindView() {
  const f = state.drawer.find;
  if (!f) return "";
  if (f.status === "loading") return html`<div class="muted">${icon("loader-circle", "spin")} Searching…</div>`;
  if (f.status === "error") {
    const friendly = friendlyError(f.error);
    return html`<div class="callout callout-warn">${icon("triangle-alert")}<div>${friendly.title}. ${friendly.text}</div></div>`;
  }

  const scoped = !!state.drawer.doc;
  const items = scoped ? f.items : f.all;

  if (!items.length) {
    return html`<div class="callout">${icon("search-x")}<div>${scoped ? "No matching topics in this document. Try different words." : "No results. Try different words."}</div></div>`;
  }
  return html`<div class="result-list">${items.map((item) => html`
    <button class="result-item" data-action="drawer-pick" data-doc="${item.doc_id}" data-section="${item.section}">
      ${icon("file-text")}<span>${scoped ? "" : html`<b>${item.title}</b> · `}${item.parent_section && item.parent_section !== item.section ? html`${item.parent_section} <span class="faint">›</span> ` : ""}${item.section}</span>
    </button>`)}</div>`;
}

function drawerHtml() {
  const d = state.drawer;
  const doc = d.doc;
  const admin = isAdmin();
  return html`
    <aside class="drawer" role="dialog" aria-modal="true" aria-label="${doc ? doc.title : "Section lookup"}">
      <div class="drawer-head">
        <span class="card-icon">${icon(doc ? "file-text" : "file-search", "icon-lg")}</span>
        <div class="spacer">
          <h2 class="card-title">${doc ? doc.title : "Section lookup"}</h2>
          <div class="card-sub">${doc ? "Document details" : "Administrator tool"}</div>
        </div>
        <button class="icon-btn" data-action="close-overlay" aria-label="Close">${icon("x")}</button>
      </div>
      <div class="drawer-body">
        ${doc ? html`<dl class="meta-grid">
          <dt>Department</dt><dd>${departmentBadge(doc.team)}</dd>
          <dt>Version</dt><dd>${doc.version}</dd>
          ${doc.date ? html`<dt>Last updated</dt><dd>${formatDate(doc.date)}</dd>` : ""}
          ${admin ? html`<dt>Document ID</dt><dd class="mono">${doc.doc_id}</dd><dt>Source file</dt><dd class="mono">${doc.source}</dd>` : ""}
        </dl>` : ""}

        <div>
          <div class="section-title">${doc ? "Find a topic in this document" : "Find sections"}</div>
          <form class="row" data-form="drawer-find">
            <input class="text-input" aria-label="Search" placeholder="${doc ? "e.g. gifts from suppliers" : "Describe a topic"}" data-bind="drawer-findQuery" value="${d.findQuery}" maxlength="${MAX_QUESTION_LENGTH}" required>
            <button class="btn btn-sm" type="submit">${icon("search")} Search</button>
          </form>
          <div class="mt-16" aria-live="polite">${drawerFindView()}</div>
        </div>

        <div aria-live="polite">${drawerResultView()}</div>

        ${admin ? html`<div>
          <div class="section-title">Retrieve an exact section</div>
          <form class="stack" data-form="drawer-section">
            ${doc ? "" : html`<div class="field"><label for="d-doc">Document ID</label><input class="text-input mono" id="d-doc" data-bind="drawer-docId" value="${d.docId}" placeholder="e.g. all-code-of-conduct" maxlength="200" required></div>`}
            <div class="field"><label for="d-section">Exact section name</label>
              <input class="text-input" id="d-section" data-bind="drawer-section" value="${d.section}" placeholder="e.g. Gifts and Hospitality" maxlength="500" required></div>
            <div class="row"><button class="btn btn-primary btn-sm" type="submit">${icon("arrow-right")} Retrieve section</button><span class="faint small">POST /documents/section</span></div>
          </form></div>` : ""}
      </div>
    </aside>`;
}

let overlayKind = null; // "drawer" | null

function renderOverlay() {
  const root = $("#overlay-root");
  if (!overlayKind || !state.drawer) { root.innerHTML = ""; return; }

  const panel = drawerHtml();
  const existing = $("#overlay");

  if (!existing) {
    mount(root, html`<div class="overlay overlay-right" id="overlay">${panel}</div>`);
    const focusTarget = $("#overlay input, #overlay button");
    if (focusTarget) focusTarget.focus();
    return;
  }

  const body = $(".drawer-body", existing);
  const scrollTop = body ? body.scrollTop : 0;
  existing.firstElementChild.outerHTML = panel.value;
  hydrateIcons(existing);
  const next = $(".drawer-body", existing);
  if (next) next.scrollTop = scrollTop;
}

function closeOverlay() {
  state.drawer = null;
  overlayKind = null;
  renderOverlay();
}

async function drawerRetrieve(docId, section) {
  const d = state.drawer;
  const epoch = state.epoch;
  d.docId = docId;
  d.section = section;
  d.result = { status: "loading" };
  renderOverlay();
  try {
    // POST /documents/section - body DocumentSectionRequest {doc_id, section}.
    const data = await api("POST", "/documents/section", { body: { doc_id: docId, section } });
    if (state.drawer !== d || epoch !== state.epoch) return;
    d.result = { status: "ok", data };
  } catch (error) {
    if (state.drawer !== d || epoch !== state.epoch) return;
    d.result = { status: "error", error };
  }
  renderOverlay();
}

async function drawerFind(query) {
  const d = state.drawer;
  const epoch = state.epoch;
  d.findQuery = query;
  d.find = { status: "loading" };
  renderOverlay();
  try {
    // POST /search - body SearchRequest {question}.
    const data = await api("POST", "/search", { body: { question: query } });
    if (state.drawer !== d || epoch !== state.epoch) return;
    const results = data.results || [];
    d.find = { status: "ok", items: d.doc ? results.filter((r) => r.doc_id === d.doc.doc_id) : results, all: results };
  } catch (error) {
    if (state.drawer !== d || epoch !== state.epoch) return;
    d.find = { status: "error", error };
  }
  renderOverlay();
}

/* =====================================================================
   9. How it Works
   ===================================================================== */

const HOW_STEPS = [
  { icon: "folder-open", title: "Documents are organized", text: "Company documents are organized by topic and by the team they belong to." },
  { icon: "shield-check", title: "Only your documents are searched", text: "The assistant searches only the documents your role is allowed to see." },
  { icon: "brain-circuit", title: "AI reads the right sections", text: "It reads the most relevant sections of those documents." },
  { icon: "scroll-text", title: "You get an answer and its source", text: "It writes a short answer and shows where the information came from." },
  { icon: "circle-help", title: "No answer? It says so", text: "If it can't find an answer, it tells you instead of guessing." },
];

pages.how = {
  title: "How it Works",
  render() {
    return html`
      ${pageHead("How it Works", "From your question to a trusted answer", "A quick look at what happens when you ask the assistant something.")}

      <div class="steps">
        ${HOW_STEPS.map((step, index) => html`
          <div class="card step">
            <span class="step-num">${index + 1}</span>
            <span class="card-icon">${icon(step.icon, "icon-lg")}</span>
            <div class="step-text"><h3>${step.title}</h3><p>${step.text}</p></div>
          </div>`)}
      </div>

      <div class="callout callout-info mt-24">${icon("info")}<div><b>The assistant never makes up company policy.</b> It answers only from the documents it can read for your role, and it always points you to the original text.</div></div>

      <details class="tech mt-24">
        <summary>${icon("cpu")} Technical architecture <span class="faint small">(optional)</span>${icon("chevron-down", "chev")}</summary>
        <div class="tech-body">${typeof archBody === "function" ? archBody() : ""}</div>
      </details>`;
  },
};

/* =====================================================================
   10. Security & Privacy
   ===================================================================== */

const PRIVACY_POINTS = [
  { icon: "lock", title: "You only see what your role permits", text: "Each role can open only the documents it is allowed to read. Everything else stays out of sight." },
  { icon: "shield-check", title: "Restricted documents aren't searched", text: "Documents your role can't access are left out before the assistant looks anything up, so they can't appear in an answer." },
  { icon: "circle-check", title: "No invented policies", text: "The assistant answers only from company documents. If the documents don't say, it tells you it couldn't find an answer." },
  { icon: "file-search", title: "Answers show their source", text: "Every answer points to the document, chapter and section it came from, so you can check it yourself." },
  { icon: "scroll-text", title: "Access is logged securely", text: "Attempts to use the assistant are recorded for security reviews. The log contains no passwords, no questions and no document text." },
];

pages.privacy = {
  title: "Security & Privacy",
  render() {
    const role = currentRole();
    const cell = (yes) => html`<span class="perm ${yes ? "perm-yes" : "perm-no"}" aria-label="${yes ? "Can read" : "Cannot read"}">${icon(yes ? "check" : "x")}</span>`;
    const matrix = [
      { id: "admin", label: "Administrator", shared: true, hr: true, finance: true },
      { id: "hr", label: "HR Team", shared: true, hr: true, finance: false },
      { id: "finance", label: "Finance Team", shared: true, hr: false, finance: true },
      { id: "general", label: "General Employee", shared: true, hr: false, finance: false },
    ];

    return html`
      ${pageHead("Security & Privacy", "Your information stays protected", "Here is how the assistant keeps company documents safe and answers trustworthy.")}

      <div class="privacy-list">
        ${PRIVACY_POINTS.map((p) => html`<div class="card card-pad feature"><span class="card-icon">${icon(p.icon, "icon-lg")}</span><div><h3>${p.title}</h3><p>${p.text}</p></div></div>`)}
      </div>

      <div class="card table-card mt-24">
        <div class="card-pad"><div class="card-head"><div class="card-title">Who can read what</div><span class="card-sub">You are viewing as ${role.label}</span></div></div>
        <div class="table-scroll"><table class="data matrix">
          <thead><tr><th>Role</th><th>Company-wide documents</th><th>HR documents</th><th>Finance documents</th></tr></thead>
          <tbody>${matrix.map((m) => html`<tr><td><b>${m.label}</b> ${m.id === role.id ? html`<span class="badge badge-accent">You</span>` : ""}</td><td>${cell(m.shared)}</td><td>${cell(m.hr)}</td><td>${cell(m.finance)}</td></tr>`)}</tbody>
        </table></div>
      </div>

      <div class="callout callout-info mt-16">${icon("info")}<div>Audit records are kept securely and are not shown in this app.${isAdmin() ? " Administrators can find technical details under Admin / Developer Tools." : ""}</div></div>`;
  },
};

/* =====================================================================
   11. Events
   ===================================================================== */

const actions = {
  nav(el) { location.hash = `#/${el.dataset.route}`; },
  "open-nav"() { document.body.classList.add("nav-open"); },
  "open-workspace"() { document.body.classList.add("panel-open"); },
  "close-panels"() { document.body.classList.remove("nav-open", "panel-open"); },
  "close-overlay"() { closeOverlay(); },
  "reset-demo"() { resetDemo(); },
  "retry-connection"() { state.health = { status: "checking", application: "" }; onHealthChange(); checkHealth(); connect(); },

  suggest(el) { ask(el.dataset.q); },
  "clear-chat"() { state.epoch++; state.chat = []; state.asking = false; renderChat(); const i = $("#chat-input"); if (i) i.focus(); },
  retry(el) {
    const message = state.chat.find((m) => m.id === Number(el.dataset.msg));
    if (!message || state.asking) return;
    runAsk(message);
  },
  "toggle-sources"(el) {
    const message = state.chat.find((m) => m.id === Number(el.dataset.msg));
    if (!message) return;
    message.sourcesOpen = !message.sourcesOpen;
    renderChat();
  },
  "show-more-sources"(el) {
    const message = state.chat.find((m) => m.id === Number(el.dataset.msg));
    if (!message) return;
    message.showMore = true;
    splitSources(message).rest.forEach((s) => fetchSection(s.doc_id, s.section));
    renderChat();
  },
  "toggle-source"(el) {
    const message = state.chat.find((m) => m.id === Number(el.dataset.msg));
    if (!message) return;
    const key = el.dataset.key;
    message.expanded = message.expanded || {};
    message.expanded[key] = !message.expanded[key];
    if (message.expanded[key]) {
      const source = message.sources.find((s) => `${s.doc_id}::${s.section}` === key);
      if (source) fetchSection(source.doc_id, source.section);
    }
    renderChat();
  },

  "kb-dept"(el) { state.kb.dept = el.dataset.dept; refreshKb(); },
  "kb-reset"() { state.kb = { query: "", dept: "all" }; const s = $("#kb-search"); if (s) s.value = ""; refreshKb(); },
  "kb-open"(el) {
    const doc = state.session.documents.find((d) => d.doc_id === el.dataset.doc);
    if (doc) openDrawer(doc);
  },
  "drawer-pick"(el) {
    const d = state.drawer;
    drawerRetrieve(d.doc ? d.doc.doc_id : el.dataset.doc, el.dataset.section);
  },
};

const forms = {
  chat() {
    const input = $("#chat-input");
    const text = input.value;
    if (!text.trim() || state.asking) return;
    input.value = "";
    autosize(input);
    ask(text);
    updateComposer();
  },
  "drawer-section"() {
    const d = state.drawer;
    drawerRetrieve(d.doc ? d.doc.doc_id : d.docId.trim(), d.section.trim());
  },
  "drawer-find"() { drawerFind(state.drawer.findQuery.trim()); },
};

const changes = {
  role(el) { switchRole(el.value); },
};

document.addEventListener("click", (event) => {
  if (event.target.id === "overlay") return closeOverlay();
  const target = event.target.closest("[data-action]");
  if (!target) return;
  const handler = actions[target.dataset.action];
  if (handler) handler(target, event);
});

document.addEventListener("submit", (event) => {
  const form = event.target.closest("[data-form]");
  if (!form) return;
  event.preventDefault();
  const handler = forms[form.dataset.form];
  if (handler) handler(form, event);
});

document.addEventListener("change", (event) => {
  const el = event.target;
  const handler = el.dataset && el.dataset.change && changes[el.dataset.change];
  if (handler) handler(el, event);
});

document.addEventListener("input", (event) => {
  const el = event.target;
  const bind = el.dataset && el.dataset.bind;
  if (!bind) return;
  if (bind === "chat") { autosize(el); updateComposer(); }
  else if (bind === "kb-query") { state.kb.query = el.value; refreshKb(); }
  else if (bind === "drawer-docId") state.drawer.docId = el.value;
  else if (bind === "drawer-section") state.drawer.section = el.value;
  else if (bind === "drawer-findQuery") state.drawer.findQuery = el.value;
  else if (typeof handleAdminInput === "function") handleAdminInput(bind, el);
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    if (overlayKind) closeOverlay();
    else document.body.classList.remove("nav-open", "panel-open");
    return;
  }
  if (event.target.id === "chat-input" && event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    forms.chat();
  }
});

window.addEventListener("hashchange", route);

/* =====================================================================
   12. Startup
   ===================================================================== */

async function start() {
  hydrateIcons();
  await loadConfig();
  renderRoleChip();
  renderWorkspace();
  route();
  checkHealth();
  connect();
  setInterval(() => { if (!document.hidden) checkHealth(); }, 20000);
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
else start();

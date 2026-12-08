"use strict";

/* ═══════════════════════════════════════════════════════════════
   Semantic RAG: frontend
   helpers → api → auth → shell → chats → thread → documents → dashboard → boot
   ═══════════════════════════════════════════════════════════════ */

/* ───────────── helpers ───────────── */
const $ = (id) => document.getElementById(id);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const SVG_NS = "http://www.w3.org/2000/svg";
const MAX_MB = 5;
const ALLOWED = [".pdf", ".docx", ".txt"];

/** Build a DOM element safely: text always goes through textContent, never innerHTML. */
function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === false || v == null) continue;
    if (k === "class") e.className = v;
    else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) e.append(kid);
  return e;
}

/* Icons: simple outline shapes, drawn with currentColor so they follow the theme. */
const ICONS = {
  logo: '<path d="M12 2 2 7l10 5 10-5-10-5Z"/><path d="m2 17 10 5 10-5"/><path d="m2 12 10 5 10-5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  send: '<path d="M12 19V5M5 12l7-7 7 7"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"/>',
  edit: '<path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>',
  paperclip: '<path d="m21.4 11.6-9.2 9.2a6 6 0 0 1-8.5-8.5l9.2-9.2a4 4 0 0 1 5.7 5.7l-9.2 9.2a2 2 0 0 1-2.8-2.8l8.5-8.5"/>',
  file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z"/><path d="M14 3v5h5"/>',
  upload: '<path d="M12 16V4M7 9l5-5 5 5M4 20h16"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8Z"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
  panel: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
  chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  shield: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6Z"/><path d="m9 12 2 2 4-4"/>',
  zap: '<path d="M13 2 4 14h7l-1 8 9-12h-7Z"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
  alert: '<path d="M12 3 2 20h20Z"/><path d="M12 10v4M12 17h.01"/>',
  check: '<path d="m5 12 5 5 9-10"/>',
  copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7"/>',
  external: '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  message: '<path d="M21 12a8 8 0 0 1-11.6 7.1L3 21l1.9-5.6A8 8 0 1 1 21 12Z"/>',
  sparkles: '<path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8Z"/><path d="M19 15v4M17 17h4"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
  eyeoff: '<path d="M3 3l18 18M10.6 10.6a3 3 0 0 0 4.2 4.2M9.9 5.1A10 10 0 0 1 12 5c6.5 0 10 7 10 7a17 17 0 0 1-3.2 4.2M6.6 6.6C3.7 8.4 2 12 2 12s3.5 7 10 7a9.7 9.7 0 0 0 4.4-1"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 8h.01M11 12h1v5h1"/>',
};

function icon(name, size = 18) {
  const s = document.createElementNS(SVG_NS, "svg");
  const attrs = { viewBox: "0 0 24 24", width: size, height: size, fill: "none", stroke: "currentColor",
    "stroke-width": "2", "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" };
  for (const [k, v] of Object.entries(attrs)) s.setAttribute(k, v);
  s.innerHTML = ICONS[name] || ""; // static strings from ICONS only, never user data
  return s;
}

function hydrateIcons(root = document) {
  $$("[data-icon]", root).forEach((el) => el.replaceChildren(icon(el.dataset.icon, Number(el.dataset.size) || 18)));
}

/** A small status message at the bottom of the screen. */
function toast(message, opts = {}) {
  const o = typeof opts === "string" ? { type: opts } : opts;
  const { type = "info", duration = 4200, action } = o;
  const box = $("toasts");
  const el = h("div", { class: "toast " + type, role: "status" },
    icon({ success: "check", error: "alert", warn: "alert", info: "info" }[type], 18),
    h("div", { class: "toast-msg", text: message }),
    action ? h("button", { class: "toast-act", text: action.label, onclick: () => { action.onClick(); dismiss(); } }) : null);
  const dismiss = () => { el.classList.add("out"); setTimeout(() => el.remove(), 220); };
  box.append(el);
  while (box.children.length > 4) box.firstChild.remove();
  setTimeout(dismiss, duration);
}

/** A modal window. Returns { body, close }. */
function openModal({ title, wide = false, extra = null, content = null }) {
  const prev = document.activeElement;
  const body = h("div", {}, content);
  const onKey = (e) => { if (e.key === "Escape") close(); };
  const close = () => { backdrop.remove(); document.removeEventListener("keydown", onKey); prev?.focus?.(); };
  const backdrop = h("div", { class: "modal-backdrop", onclick: (e) => { if (e.target === backdrop) close(); } },
    h("div", { class: "modal" + (wide ? " wide" : ""), role: "dialog", "aria-modal": "true", "aria-label": title },
      h("div", { class: "modal-head" }, h("h3", { text: title }), extra,
        h("button", { class: "icon-btn", "aria-label": "Close", title: "Close", onclick: close }, icon("x", 18))),
      body));
  document.body.append(backdrop);
  document.addEventListener("keydown", onKey);
  return { body, close };
}

/** Replaces the browser's own confirm() box. Resolves to true or false. */
function confirmDialog({ title, message, confirmText = "Delete", danger = true }) {
  return new Promise((resolve) => {
    const prev = document.activeElement;
    const finish = (value) => { backdrop.remove(); document.removeEventListener("keydown", onKey); prev?.focus?.(); resolve(value); };
    const onKey = (e) => { if (e.key === "Escape") finish(false); };
    const yes = h("button", { class: "btn " + (danger ? "danger" : "primary"), id: "confirm-yes", text: confirmText, onclick: () => finish(true) });
    const backdrop = h("div", { class: "modal-backdrop", onclick: (e) => { if (e.target === backdrop) finish(false); } },
      h("div", { class: "modal", role: "alertdialog", "aria-modal": "true", "aria-label": title },
        h("h3", { text: title }), h("p", { class: "muted", text: message }),
        h("div", { class: "modal-actions" }, h("button", { class: "btn", id: "confirm-no", text: "Cancel", onclick: () => finish(false) }), yes)));
    document.body.append(backdrop);
    document.addEventListener("keydown", onKey);
    yes.focus();
  });
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); }
  catch { const t = h("textarea"); t.value = text; document.body.append(t); t.select(); document.execCommand("copy"); t.remove(); }
  toast("Copied to clipboard", { type: "success", duration: 1800 });
}

/** Tiny, safe markdown: everything is HTML-escaped first, then a few patterns are re-added. */
function md(src) {
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const inline = (s) => esc(s)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>")
    .replace(/\[(\d+)\]/g, '<span class="cite">$1</span>');
  let out = "", list = null, para = [], inCode = false, code = [];
  const flushP = () => { if (para.length) { out += "<p>" + para.map(inline).join("<br>") + "</p>"; para = []; } };
  const closeList = () => { if (list) { out += `</${list}>`; list = null; } };
  const openList = (t) => { if (list !== t) { closeList(); out += `<${t}>`; list = t; } };
  for (const line of src.split("\n")) {
    if (line.trim().startsWith("```")) {
      if (inCode) { out += "<pre><code>" + esc(code.join("\n")) + "</code></pre>"; code = []; inCode = false; }
      else { flushP(); closeList(); inCode = true; }
      continue;
    }
    if (inCode) { code.push(line); continue; }
    let m;
    if ((m = line.match(/^\s*[-*•]\s+(.*)/))) { flushP(); openList("ul"); out += "<li>" + inline(m[1]) + "</li>"; }
    else if ((m = line.match(/^\s*\d+[.)]\s+(.*)/))) { flushP(); openList("ol"); out += "<li>" + inline(m[1]) + "</li>"; }
    else if ((m = line.match(/^#{1,4}\s+(.*)/))) { flushP(); closeList(); out += "<h4>" + inline(m[1]) + "</h4>"; }
    else if (!line.trim()) { flushP(); closeList(); }
    else { closeList(); para.push(line); }
  }
  if (inCode) out += "<pre><code>" + esc(code.join("\n")) + "</code></pre>";
  flushP(); closeList();
  return out;
}

function timeAgo(ts) {
  const s = Date.now() / 1000 - ts;
  if (s < 60) return "just now";
  if (s < 3600) return Math.floor(s / 60) + " min ago";
  if (s < 86400) return Math.floor(s / 3600) + " h ago";
  if (s < 7 * 86400) return Math.floor(s / 86400) + " d ago";
  return new Date(ts * 1000).toLocaleDateString();
}
const fmtNum = (n) => Number(n || 0).toLocaleString();
const fmtCost = (c) => (c == null ? "n/a" : "$" + (c < 0.01 ? c.toFixed(4) : c.toFixed(3)));
const fmtSec = (x) => (x == null ? "–" : x.toFixed(1) + "s");
const safeUrl = (u) => (typeof u === "string" && u.startsWith("https://") ? u : null); // only ever link to https
const extOf = (name) => (name.includes(".") ? name.split(".").pop().toLowerCase() : "");

function fileBadge(name, small = false) {
  const ext = extOf(name);
  return h("span", { class: `file-badge ${["pdf", "docx", "txt"].includes(ext) ? ext : ""}${small ? " sm" : ""}`, text: (ext || "file").slice(0, 4).toUpperCase() });
}

/* ───────────── state ───────────── */
const state = {
  token: localStorage.getItem("token"), user: localStorage.getItem("user"),
  isAdmin: false, requireDocs: true, docsStatus: "checking", docs: [],
  view: "chat", chats: [], chatId: null, messages: [], busy: false, editingId: null,
  uploads: [], onboarded: false, pendingUnlock: false, search: "",
};

/* ───────────── API ───────────── */
class ApiError extends Error {}

async function api(path, { method = "GET", json, form, auth = true, timeout = 90000 } = {}) {
  const headers = {};
  if (auth && state.token) headers.Authorization = "Bearer " + state.token;
  if (json) headers["Content-Type"] = "application/json";
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeout);
  let res;
  try {
    res = await fetch(path, { method, headers, body: json ? JSON.stringify(json) : form, signal: ctl.signal });
  } catch (e) {
    throw new ApiError(e.name === "AbortError"
      ? "The server took too long to respond. Please try again in a moment."
      : "Cannot reach the server. Check your connection and try again.");
  } finally { clearTimeout(timer); }
  let data = null;
  try { data = await res.json(); } catch { /* non-JSON error body */ }
  if (res.status === 401 && auth) { logout(true); throw new ApiError("Your session expired. Please log in again."); }
  if (!res.ok) {
    const d = data && data.detail;
    const err = new ApiError(typeof d === "string" ? d : Array.isArray(d) ? d.map((x) => x.msg).join("; ") : `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

/* ───────────── sign in / sign up ───────────── */
let authMode = "login";

function setAuthMode(mode) {
  authMode = mode;
  const login = mode === "login";
  $$(".seg-btn").forEach((b) => { const on = b.dataset.mode === mode; b.classList.toggle("active", on); b.setAttribute("aria-selected", on); });
  $("auth-title").textContent = login ? "Welcome back" : "Create your account";
  $("auth-sub").textContent = login ? "Log in to continue to your documents." : "It takes a few seconds. Then upload a document and start asking.";
  $$("#auth-submit .btn-label")[0].textContent = login ? "Log in" : "Create account";
  $("auth-pass").autocomplete = login ? "current-password" : "new-password";
  $("user-hint").hidden = login;
  $("switch-text").textContent = login ? "New here?" : "Already have an account?";
  $("switch-link").textContent = login ? "Create an account" : "Log in";
  clearAuthErrors();
}

function clearAuthErrors() {
  $("auth-error").hidden = true;
  $$(".field").forEach((f) => f.classList.remove("invalid"));
  $("user-hint").textContent = "3 to 32 characters: letters, numbers or underscore.";
}

function showAuthError(message) { $("auth-error").replaceChildren(icon("alert", 18), h("span", { text: message })); $("auth-error").hidden = false; }

async function submitAuth(e) {
  e.preventDefault();
  clearAuthErrors();
  const user = $("auth-user").value.trim(), pass = $("auth-pass").value;
  if (!user) { $("auth-user").closest(".field").classList.add("invalid"); $("user-hint").hidden = false; $("user-hint").textContent = "Please enter your username."; return $("auth-user").focus(); }
  if (authMode === "register" && !/^[A-Za-z0-9_]{3,32}$/.test(user)) {
    $("auth-user").closest(".field").classList.add("invalid"); $("user-hint").hidden = false;
    return $("auth-user").focus();
  }
  if (!pass || (authMode === "register" && pass.length < 6)) { showAuthError(authMode === "register" ? "Password must be at least 6 characters." : "Please enter your password."); return $("auth-pass").focus(); }

  const btn = $("auth-submit");
  btn.classList.add("loading"); btn.disabled = true;
  try {
    const r = await api("/auth/" + authMode, { method: "POST", auth: false, json: { username: user, password: pass } });
    state.token = r.token; state.user = r.username;
    localStorage.setItem("token", r.token); localStorage.setItem("user", r.username);
    $("auth-pass").value = "";
    showApp();
  } catch (ex) {
    showAuthError(ex.message);
  } finally { btn.classList.remove("loading"); btn.disabled = false; }
}

function logout(expired = false) {
  Object.assign(state, { token: null, user: null, isAdmin: false, chatId: null, messages: [], chats: [], docs: [],
    busy: false, docsStatus: "checking", uploads: [], editingId: null, onboarded: false });
  localStorage.removeItem("token"); localStorage.removeItem("user");
  closeUserMenu(); closeDrawer();
  showAuth();
  if (expired) showAuthError("Your session expired. Please log in again.");
}

function showAuth() {
  $("app").hidden = true; $("auth-view").hidden = false;
  setAuthMode("login");
  if (!$("auth-error").hidden) return;
  $("auth-user").focus();
}

/* ───────────── app shell: views, sidebar, theme ───────────── */
const isMobile = () => matchMedia("(max-width: 899px)").matches;

function showApp() {
  $("auth-view").hidden = true; $("app").hidden = false;
  $("user-name").textContent = state.user;
  $("user-avatar").textContent = state.user.slice(0, 1);
  Object.assign(state, { messages: [], chatId: null, docsStatus: "checking", docs: [], editingId: null });
  setView("chat");
  renderThread(); updateComposer(); renderChatList();
  loadMe(); initChats(); refreshDocs(); refreshStats(); refreshServices();
}

function currentTitle() { return state.chats.find((c) => c.id === state.chatId)?.title || "New chat"; }

function setView(name) {
  if (name === "dash" && !state.isAdmin) name = "chat";
  state.view = name;
  for (const v of ["chat", "docs", "dash"]) $("view-" + v).hidden = v !== name;
  $$(".nav-item").forEach((b) => { const on = b.dataset.view === name; b.classList.toggle("active", on); if (on) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current"); });
  $("view-title").textContent = name === "chat" ? currentTitle() : name === "docs" ? "Documents" : "LangSmith";
  closeDrawer();
  if (name === "docs") { refreshDocs(); refreshStats(); refreshServices(); }
  if (name === "dash") loadDashboard(false);
}

function toggleSidebar() {
  const app = $("app");
  if (isMobile()) app.classList.toggle("drawer-open");
  else { app.classList.toggle("collapsed"); localStorage.setItem("sbCollapsed", app.classList.contains("collapsed") ? "1" : "0"); }
  $("scrim").hidden = !app.classList.contains("drawer-open");
}
function closeDrawer() { $("app").classList.remove("drawer-open"); $("scrim").hidden = true; }

function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  localStorage.setItem("theme", t);
  $("theme-btn").replaceChildren(icon(t === "dark" ? "sun" : "moon", 18));
  $("menu-theme").replaceChildren(icon(t === "dark" ? "sun" : "moon", 16), h("span", { text: t === "dark" ? "Light mode" : "Dark mode" }));
}
const toggleTheme = () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");

function closeUserMenu() { $("user-menu").hidden = true; $("user-btn").setAttribute("aria-expanded", "false"); }
function toggleUserMenu() {
  const open = $("user-menu").hidden;
  $("user-menu").hidden = !open;
  $("user-btn").setAttribute("aria-expanded", String(open));
}

async function loadMe() {
  try {
    const me = await api("/auth/me");
    state.isAdmin = me.is_admin; state.requireDocs = me.require_documents !== false;
  } catch { state.isAdmin = false; }
  $("nav-dash").hidden = !state.isAdmin;
  $("user-role").textContent = state.isAdmin ? "Admin" : "Member";
  updateComposer(); renderThread();
}

/* ───────────── "upload a document first" gate ───────────── */
const DEFAULT_HINT = "Enter to send · Shift + Enter for a new line · follow-ups remember this chat";
const isLocked = () => state.requireDocs && (state.docsStatus === "checking" || state.docsStatus === "empty");

function setBusy(busy) { state.busy = busy; updateComposer(); }

/* One function decides what is enabled: the text box, send button, "New chat" and the banner. */
function updateComposer() {
  const locked = isLocked(), checking = state.requireDocs && state.docsStatus === "checking";
  const empty = state.requireDocs && state.docsStatus === "empty";
  const box = $("question");
  box.disabled = locked;
  const phone = isMobile();
  box.placeholder = checking ? "Checking your documents…" : locked ? (phone ? "Upload a document to chat" : "Upload a document first to start chatting") : (phone ? "Ask about your documents…" : "Ask a question about your documents…");
  $("send-btn").disabled = locked || state.busy || !box.value.trim();
  $("send-btn").title = locked ? "Upload a document first" : "Send";
  $("new-chat").disabled = locked; $("top-new").disabled = locked;
  $("new-chat").title = locked ? "Upload a document first" : "";
  $("composer").classList.toggle("locked", locked);
  $("gate-banner").hidden = !(empty && state.messages.length);
  $("hint").textContent = empty ? "" : DEFAULT_HINT;

  const badge = $("doc-badge"), navDocs = $$('.nav-item[data-view="docs"]')[0];
  navDocs.classList.toggle("attention", empty);
  badge.hidden = !(empty || (state.docsStatus === "ok" && state.docs.length));
  badge.textContent = empty ? "Add" : String(state.docs.length);
}

function setDocsStatus(status) {
  const before = state.docsStatus;
  state.docsStatus = status;
  updateComposer();
  if (before !== status && !state.busy) renderThread();
  if (status === "empty" && before !== "empty" && !state.onboarded) { state.onboarded = true; setView("docs"); } // first visit: show the upload box
  if (before === "empty" && status === "ok") {
    if (state.uploads.some((u) => u.status === "uploading")) state.pendingUnlock = true; // wait for the rest of the batch
    else unlockChat();
  }
}

function unlockChat() {
  state.pendingUnlock = false;
  setView("chat");
  toast("Document ready. You can start chatting now.", { type: "success" });
  $("question").focus();
}

/* ───────────── saved chats ───────────── */
function groupChats(chats) {
  const d = new Date(), today = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime() / 1000;
  const groups = [["Today", []], ["Yesterday", []], ["Previous 7 days", []], ["Older", []]];
  for (const c of chats) {
    const i = c.updated >= today ? 0 : c.updated >= today - 86400 ? 1 : c.updated >= today - 7 * 86400 ? 2 : 3;
    groups[i][1].push(c);
  }
  return groups.filter(([, list]) => list.length);
}

function renderChatList() {
  const q = state.search.trim().toLowerCase();
  const list = q ? state.chats.filter((c) => c.title.toLowerCase().includes(q)) : state.chats;
  const box = $("chat-list");
  if (!list.length) {
    box.replaceChildren(h("div", { class: "sb-empty", text: q ? "No chats match your search." : "Your conversations will appear here." }));
  } else {
    box.replaceChildren(...groupChats(list).flatMap(([label, items]) => [
      h("div", { class: "group-label", text: label }),
      ...items.map((c) => h("div", { class: "chat-row" + (c.id === state.chatId && state.view === "chat" ? " active" : "") },
        h("button", { class: "chat-item", title: c.title, text: c.title, "aria-current": c.id === state.chatId ? "true" : null, onclick: () => openChat(c.id) }),
        h("button", { class: "chat-del", "aria-label": "Delete chat", title: "Delete chat", onclick: (e) => { e.stopPropagation(); deleteChat(c); } }, icon("trash", 15)))),
    ]));
  }
  if (state.view === "chat") $("view-title").textContent = currentTitle();
}

async function refreshChats() {
  try { state.chats = (await api("/chats")).chats; }
  catch (e) { $("chat-list").replaceChildren(h("div", { class: "sb-empty", text: e.message })); return; }
  renderChatList();
}

async function initChats() {
  await refreshChats();
  const last = localStorage.getItem("lastChat:" + state.user);
  if (last && state.chats.some((c) => c.id === last)) await openChat(last);
  else newChat();
}

async function openChat(id) {
  if (state.busy) return toast("Please wait for the current answer to finish.", "warn");
  setView("chat");
  $("thread").replaceChildren(h("div", { class: "skeleton", "aria-label": "Loading chat" }, h("div"), h("div"), h("div")));
  try {
    const r = await api("/chats/" + id);
    state.chatId = id; state.messages = r.messages; state.editingId = null;
    localStorage.setItem("lastChat:" + state.user, id);
  } catch (e) {
    toast(e.message, "error");
    await refreshChats();
    if (!state.chats.some((c) => c.id === state.chatId)) newChat(); else renderThread();
    return;
  }
  renderChatList(); renderThread(true);
}

function newChat() {
  if (state.busy) return toast("Please wait for the current answer to finish.", "warn");
  setView("chat");
  state.chatId = null; state.messages = []; state.editingId = null;
  if (state.user) localStorage.removeItem("lastChat:" + state.user);
  renderChatList(); renderThread();
  if (!isLocked()) $("question").focus();
}

async function deleteChat(c) {
  if (state.busy) return toast("Please wait for the current answer to finish.", "warn");
  const ok = await confirmDialog({ title: "Delete this chat?", message: `"${c.title}" and all its messages will be permanently deleted.` });
  if (!ok) return;
  try { await api("/chats/" + c.id, { method: "DELETE" }); toast("Chat deleted", "success"); }
  catch (e) { return toast(e.message, "error"); }
  if (c.id === state.chatId) newChat();
  await refreshChats();
}

/* ───────────── the conversation ───────────── */
const MODES = {
  cache: { label: "Instant answer", icon: "zap", cls: "ok" },
  rag: { label: "From your documents", icon: "file", cls: "info" },
  general: { label: "General answer", icon: "globe", cls: "" },
  general_no_docs: { label: "Documents unavailable", icon: "alert", cls: "warn" },
  blocked: { label: "Blocked", icon: "shield", cls: "danger" },
};
const STAGES = { input: "your question", document: "a document", output: "the answer", gemini_safety: "Gemini's safety filter" };
const SUGGESTIONS = [
  ["Summarize", "Summarize the key points of my documents."],
  ["Find details", "What dates or deadlines are mentioned?"],
  ["Explain", "Explain the main process described in my documents."],
];

function modeChip(mode) {
  const m = MODES[mode] || { label: mode, icon: "info", cls: "" };
  return h("span", { class: "chip " + m.cls }, icon(m.icon, 13), m.label);
}

function renderSources(sources) {
  return h("details", { class: "sources" },
    h("summary", {}, icon("file", 15), "Sources", h("span", { class: "count", text: sources.length }), h("span", { class: "chev" }, icon("chevron", 16))),
    sources.map((s) => h("div", { class: "src" },
      h("div", { class: "src-head" }, fileBadge(s.filename, true), h("span", { class: "src-name", text: s.filename, title: s.filename }),
        h("span", { class: "src-meta" }, `chunk ${s.chunk_index}`, h("span", { class: "meter", title: `Relevance ${s.score}` }, h("span", { class: "meter-fill", style: `width:${Math.max(4, Math.min(100, s.score * 100))}%` })), String(s.score))),
      h("div", { class: "snippet", text: s.snippet + (s.snippet.length >= 300 ? "…" : "") }))));
}

function renderBotMessage(m) {
  const actions = m.id ? h("div", { class: "msg-actions" },
    m.error ? null : h("button", { class: "act", title: "Copy answer", "aria-label": "Copy answer", onclick: () => copyText(m.answer) }, icon("copy", 15), "Copy"),
    h("button", { class: "act danger", title: "Delete question and answer", "aria-label": "Delete question and answer", onclick: () => deleteMessage(m) }, icon("trash", 15))) : null;

  if (m.error) {
    return h("div", { class: "msg bot error" }, h("div", { class: "bot-avatar" }, icon("sparkles", 17)),
      h("div", { class: "msg-main" }, h("div", { class: "callout callout-danger", role: "alert" },
        h("span", { class: "callout-icon" }, icon("alert", 20)),
        h("div", {}, h("div", { class: "callout-title", text: "Something went wrong" }), h("div", { text: m.answer }),
          m.retry ? h("button", { class: "btn small", onclick: () => retryQuestion(m.retry) }, icon("refresh", 15), "Try again") : null))));
  }
  if (m.mode === "blocked") {
    return h("div", { class: "msg bot blocked", "data-id": m.id }, h("div", { class: "bot-avatar" }, icon("sparkles", 17)),
      h("div", { class: "msg-main" }, h("div", { class: "callout callout-danger" },
        h("span", { class: "callout-icon" }, icon("shield", 20)),
        h("div", {}, h("div", { class: "callout-title", text: "Request blocked by a guardrail" }), h("div", { text: m.answer }),
          m.guardrail ? h("div", { class: "note", style: "margin-top:8px" }, `Stopped at ${STAGES[m.guardrail.stage] || m.guardrail.stage} · ${m.guardrail.rules.join(", ").replaceAll("_", " ")}`) : null)),
        actions));
  }
  const chips = h("div", { class: "chips" }, modeChip(m.mode),
    m.cache_hit && m.similarity != null ? h("span", { class: "chip plain", text: `${Math.round(m.similarity * 100)}% match` }) : null,
    m.ms != null ? h("span", { class: "chip plain" }, icon("zap", 12), (m.ms / 1000).toFixed(1) + "s") : null);
  return h("div", { class: "msg bot", "data-id": m.id }, h("div", { class: "bot-avatar" }, icon("sparkles", 17)),
    h("div", { class: "msg-main" },
      h("div", { class: "prose", html: undefined }), // filled below
      chips,
      m.standalone_question ? h("div", { class: "note" }, icon("info", 14), `Understood as: “${m.standalone_question}”`) : null,
      m.cache_hit && m.matched_question ? h("div", { class: "note" }, icon("zap", 14), `Matched an earlier question: “${m.matched_question}”`) : null,
      (m.warnings || []).map((w) => h("div", { class: "alert alert-warn" }, icon("alert", 16), h("span", { text: w }))),
      m.sources && m.sources.length ? renderSources(m.sources) : null,
      actions));
}

function renderUserMessage(m) {
  if (m.id && m.id === state.editingId) return h("div", { class: "msg user editing" }, editBox(m));
  const actions = m.id ? h("div", { class: "msg-actions" },
    isLocked() ? null : h("button", { class: "act", title: "Edit question", "aria-label": "Edit question", onclick: () => startEdit(m) }, icon("edit", 15), "Edit"),
    h("button", { class: "act danger", title: "Delete question and answer", "aria-label": "Delete question and answer", onclick: () => deleteMessage(m) }, icon("trash", 15))) : null;
  return h("div", { class: "msg user", "data-id": m.id }, h("div", { class: "msg-body" }, h("div", { class: "bubble", text: m.answer }), actions));
}

function renderMessage(m) {
  if (m.role === "user") return renderUserMessage(m);
  const el = renderBotMessage(m);
  const prose = el.querySelector(".prose");
  if (prose) prose.innerHTML = md(m.answer); // safe: md() escapes all HTML first
  return el;
}

function typingNode() {
  return h("div", { class: "msg bot", id: "typing" }, h("div", { class: "bot-avatar" }, icon("sparkles", 17)),
    h("div", { class: "msg-main" }, h("div", {}, h("span", { class: "typing", "aria-label": "Thinking" }, h("span"), h("span"), h("span")), h("span", { class: "waking", id: "waking" }))));
}

function emptyThread() {
  const checking = state.requireDocs && state.docsStatus === "checking";
  if (checking) return h("div", { class: "skeleton", "aria-label": "Checking your documents" }, h("div"), h("div"), h("div"));
  if (isLocked()) {
    return h("div", { class: "hero" }, h("div", { class: "hero-icon" }, icon("upload", 28)),
      h("h2", { text: "Upload a document to get started" }),
      h("p", { text: "This assistant answers questions from your own files. Upload a PDF, DOCX or TXT first, and then you can start chatting." }),
      h("button", { class: "btn primary lg", onclick: () => setView("docs") }, icon("upload", 18), "Upload a document"));
  }
  return h("div", { class: "hero" }, h("div", { class: "hero-icon" }, icon("sparkles", 28)),
    h("h2", { text: `Hi ${state.user}, what would you like to know?` }),
    h("p", { text: "Ask anything about your documents. Follow-up questions remember this chat, and repeated questions are answered instantly." }),
    h("div", { class: "suggest" }, SUGGESTIONS.map(([title, text]) => h("button", { type: "button", onclick: () => useSuggestion(text) }, h("b", { text: title }), text))));
}

function renderThread(instant = false) {
  const thread = $("thread");
  const nodes = state.messages.length ? state.messages.map(renderMessage) : [emptyThread()];
  if (state.busy) nodes.push(typingNode());
  thread.replaceChildren(...nodes);
  updateComposer();
  const sc = $("messages");
  sc.scrollTo({ top: sc.scrollHeight, behavior: instant ? "auto" : "smooth" });
}

function useSuggestion(text) {
  const box = $("question");
  box.value = text; autoGrow(); updateComposer(); box.focus();
}

function autoGrow() {
  const t = $("question");
  t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 180) + "px";
  const n = t.value.length, c = $("char-count");
  c.hidden = n < 800; c.textContent = `${n}/1000`; c.classList.toggle("near", n > 940);
}

function startWakeTimer() {
  // free hosting sleeps when idle; explain why the first request can be slow
  return setTimeout(() => { const w = $("waking"); if (w) w.textContent = "Still working… the free server may be waking up (up to a minute)."; }, 8000);
}

async function ask(question) {
  if (!question || state.busy || isLocked()) return;
  setBusy(true);
  state.messages.push({ role: "user", answer: question });
  renderThread();
  const wake = startWakeTimer(), t0 = performance.now();
  let created = false;
  try {
    if (!state.chatId) { // a chat is created on the first message, so empty chats never pile up
      state.chatId = (await api("/chats", { method: "POST" })).id; created = true;
    }
    const r = await api(`/chats/${state.chatId}/ask`, { method: "POST", json: { question } });
    const asked = state.messages[state.messages.length - 1];
    if (asked && asked.role === "user") asked.id = r.ids.user; // now saved, so it can be edited or deleted
    state.messages.push({ role: "bot", ...r, id: r.ids.bot, ms: performance.now() - t0 });
    localStorage.setItem("lastChat:" + state.user, state.chatId);
  } catch (ex) {
    state.messages.push({ role: "bot", error: true, answer: ex.message, retry: question });
    if (ex.status === 409) refreshDocs();
    if (created) { api("/chats/" + state.chatId, { method: "DELETE" }).catch(() => {}); state.chatId = null; }
  } finally {
    clearTimeout(wake);
    setBusy(false); renderThread(); refreshChats(); refreshStats();
    if (!isMobile()) $("question").focus();
  }
}

function retryQuestion(question) {
  state.messages = state.messages.slice(0, -2); // drop the failed question and its error
  ask(question);
}

function onSubmit(e) {
  e.preventDefault();
  const box = $("question"), q = box.value.trim();
  if (!q) return;
  box.value = ""; autoGrow(); updateComposer();
  ask(q);
}

/* edit and delete single messages */
function editBox(m) {
  const area = h("textarea", { class: "edit-area", rows: "3", maxlength: "1000", "aria-label": "Edit your question" });
  area.value = m.answer;
  area.addEventListener("keydown", (e) => {
    if (e.key === "Escape") cancelEdit();
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); saveEdit(m, area.value); }
  });
  setTimeout(() => { area.focus(); area.setSelectionRange(area.value.length, area.value.length); }, 0);
  return h("div", { class: "edit-box" }, area,
    h("div", { class: "edit-row" },
      h("span", { class: "muted small", text: "Messages after this one will be replaced · Ctrl + Enter to save" }), h("div", { class: "spacer" }),
      h("button", { class: "btn small", text: "Cancel", onclick: cancelEdit }),
      h("button", { class: "btn small primary", text: "Save & resend", onclick: () => saveEdit(m, area.value) })));
}

function startEdit(m) {
  if (state.busy) return toast("Please wait for the current answer to finish.", "warn");
  state.editingId = m.id; renderThread(true);
}
function cancelEdit() { state.editingId = null; renderThread(true); }

async function saveEdit(m, raw) {
  if (state.busy) return toast("Please wait for the current answer to finish.", "warn");
  const text = raw.trim();
  if (!text || text === m.answer) return cancelEdit();
  const i = state.messages.findIndex((x) => x.id === m.id);
  const later = state.messages.length - i - 2; // messages after this question and its answer
  if (later > 0) {
    const ok = await confirmDialog({ title: "Replace this question?", confirmText: "Continue", danger: false,
      message: `The ${later} message${later > 1 ? "s" : ""} after it will be removed, because they were based on the old question.` });
    if (!ok) return;
  }
  const backup = state.messages;
  setBusy(true); state.editingId = null;
  state.messages = [...backup.slice(0, i), { role: "user", answer: text }];
  renderThread();
  const wake = startWakeTimer(), t0 = performance.now();
  try {
    const r = await api(`/chats/${state.chatId}/messages/${m.id}/edit`, { method: "POST", json: { question: text } });
    state.messages[state.messages.length - 1].id = r.ids.user;
    state.messages.push({ role: "bot", ...r, id: r.ids.bot, ms: performance.now() - t0 });
  } catch (ex) {
    state.messages = backup; // nothing was changed on the server, so show the chat as it was
    toast(ex.message, "error");
    if (ex.status === 409) refreshDocs();
  } finally {
    clearTimeout(wake); setBusy(false); renderThread(); refreshStats(); refreshChats();
  }
}

async function deleteMessage(m) {
  if (state.busy) return toast("Please wait for the current answer to finish.", "warn");
  const ok = await confirmDialog({ title: "Delete this question and answer?", message: "They will be removed from this chat." });
  if (!ok) return;
  try {
    const r = await api(`/chats/${state.chatId}/messages/${m.id}`, { method: "DELETE" });
    state.messages = state.messages.filter((x) => !r.deleted.includes(x.id));
  } catch (e) { return toast(e.message, "error"); }
  renderThread(true); refreshChats();
}

/* ───────────── documents ───────────── */
async function refreshDocs() {
  const list = $("doc-list");
  try {
    const { documents } = await api("/documents");
    state.docs = documents;
    $("doc-count").hidden = !documents.length; $("doc-count").textContent = documents.length;
    list.replaceChildren(...(documents.length ? documents.map((d) => h("li", { class: "doc-card" },
      fileBadge(d.filename),
      h("div", { class: "doc-info" }, h("div", { class: "doc-name", text: d.filename, title: d.filename }), h("div", { class: "doc-meta", text: `${d.chunks} ${d.chunks === 1 ? "section" : "sections"} indexed` })),
      h("button", { class: "doc-del", title: "Delete document", "aria-label": "Delete " + d.filename, onclick: () => deleteDoc(d) }, icon("trash", 17))))
      : [h("li", { class: "empty-card", text: "No documents yet. Upload your first file above." })]));
    setDocsStatus(documents.length ? "ok" : "empty");
  } catch (e) {
    list.replaceChildren(h("li", { class: "empty-card" }, e.message));
    setDocsStatus("unknown"); // cannot tell (service down): do not lock the user out, the server decides
  }
}

async function deleteDoc(d) {
  const last = state.docs.length === 1 && state.requireDocs;
  const ok = await confirmDialog({ title: "Delete this document?",
    message: `"${d.filename}" will be removed from your library.` + (last ? " This is your only document, so chatting will be locked until you upload another." : "") });
  if (!ok) return;
  try { await api("/documents/" + d.doc_id, { method: "DELETE" }); toast("Document deleted", "success"); }
  catch (e) { toast(e.message, "error"); }
  refreshDocs(); refreshStats();
}

function renderUploads() {
  const q = $("upload-queue");
  q.replaceChildren(...state.uploads.map((u) => h("li", {},
    u.status === "uploading" ? h("span", { class: "spinner" }) : u.status === "done" ? h("span", { class: "ok" }, icon("check", 18)) : h("span", { class: "bad" }, icon("alert", 18)),
    h("span", { class: "grow", text: u.name, title: u.name }),
    h("span", { class: "muted small", text: u.status === "uploading" ? "Reading and indexing…" : u.status === "done" ? `${u.chunks} sections indexed` : u.error }),
    (u.warnings || []).map((w) => h("div", { class: "alert alert-warn" }, icon("alert", 16), h("span", { text: w }))))));
  $("composer-uploads").replaceChildren(...state.uploads.filter((u) => u.status === "uploading").map((u) =>
    h("div", { class: "upload-pill" }, h("span", { class: "spinner" }), h("span", { class: "grow", text: `Uploading ${u.name}…` }))));
}

async function uploadFiles(files) {
  for (const f of files) {
    const u = { id: Math.random(), name: f.name, status: "uploading", warnings: [], chunks: 0, error: "" };
    state.uploads.push(u); renderUploads();
    const ext = "." + extOf(f.name);
    if (!ALLOWED.includes(ext)) { Object.assign(u, { status: "error", error: "Only PDF, DOCX or TXT files are supported." }); }
    else if (f.size > MAX_MB * 1024 * 1024) { Object.assign(u, { status: "error", error: `Larger than ${MAX_MB} MB.` }); }
    else {
      const form = new FormData(); form.append("file", f);
      try {
        const r = await api("/documents/upload", { method: "POST", form });
        Object.assign(u, { status: "done", chunks: r.chunks, warnings: r.warnings || [] });
        if (state.docsStatus !== "empty") toast(`${f.name} is ready (${r.chunks} sections)`, "success"); // the first upload gets the "you can chat now" toast instead
        for (const w of u.warnings) toast(w, { type: "warn", duration: 7000 });
      } catch (e) { Object.assign(u, { status: "error", error: e.message, shown: true }); toast(`${f.name}: ${e.message}`, "error"); }
    }
    renderUploads();
    if (u.status === "error" && !u.shown) toast(`${f.name}: ${u.error}`, "error"); // validation errors; server errors were shown already
    await refreshDocs();
  }
  refreshStats();
  if (state.pendingUnlock) unlockChat();
  setTimeout(() => { state.uploads = state.uploads.filter((u) => u.status === "uploading"); renderUploads(); }, 9000);
}

const pickFiles = () => $("file-input").click();

/* ───────────── statistics ───────────── */
async function refreshStats() {
  try {
    const s = await api("/stats");
    $("st-hits").textContent = fmtNum(s.hits); $("st-misses").textContent = fmtNum(s.misses);
    $("st-rate").textContent = Math.round(s.hit_rate * 100) + "%"; $("st-cached").textContent = fmtNum(s.cached_entries);
    $("st-bar").style.width = s.total ? s.hit_rate * 100 + "%" : "0";
  } catch { /* statistics are optional */ }
}

async function refreshServices() {
  try {
    const x = await api("/health", { auth: false });
    $("services").replaceChildren(...[["Qdrant", x.qdrant_configured], ["Redis", x.redis_configured], ["Gemini", x.gemini_configured]]
      .map(([n, ok]) => h("span", { class: "chip " + (ok ? "ok" : "danger") }, icon(ok ? "check" : "alert", 13), `${n} ${ok ? "connected" : "not configured"}`)));
  } catch { /* ignore */ }
}

/* ───────────── LangSmith dashboard (admins only) ───────────── */
let dashLoading = false;

function setLink(id, url) {
  const a = $(id), safe = safeUrl(url);
  a.hidden = !safe;
  if (safe) a.href = safe;
}

async function loadDashboard(fresh) {
  if (dashLoading) return;
  dashLoading = true;
  const body = $("dash-body");
  body.replaceChildren(h("div", { class: "skeleton" }, h("div"), h("div"), h("div")));
  const days = $("dash-days").value, q = fresh ? "&fresh=true" : "";
  try {
    const [s, r] = await Promise.all([api(`/langsmith/summary?days=${days}${q}`), api(`/langsmith/runs?days=${days}&limit=25${q}`)]);
    if (!s.configured) renderSetup(s.message); else renderDashboard(s, r.runs);
  } catch (e) {
    body.replaceChildren(h("div", { class: "alert alert-danger" }, icon("alert", 18), h("span", { text: e.message })));
  } finally { dashLoading = false; }
}

function renderSetup(message) {
  setLink("dash-open", null);
  $("dash-body").replaceChildren(h("div", { class: "setup-box" },
    h("div", { class: "hero-icon" }, icon("chart", 28)), h("h3", { text: "LangSmith is not connected yet" }),
    h("p", { class: "muted", text: message }),
    h("pre", { text: "LANGSMITH_API_KEY=lsv2_...\nLANGSMITH_PROJECT=semantic-rag\nLANGSMITH_TRACING=true\nADMIN_USERS=your_username" })));
}

function card(num, lbl, sub) {
  return h("div", { class: "card" }, h("div", { class: "num", text: num }), h("div", { class: "lbl", text: lbl }), sub ? h("div", { class: "sub", text: sub }) : null);
}

function renderDashboard(s, runs) {
  setLink("dash-open", s.project_url);
  const t = s.totals, l = s.latency;
  const cards = h("div", { class: "cards" },
    card(fmtNum(t.questions), "Questions", `last ${s.days} day${s.days > 1 ? "s" : ""}`),
    card(fmtNum(t.tokens_total), "Tokens", `${fmtNum(t.tokens_in)} in · ${fmtNum(t.tokens_out)} out`),
    card(fmtNum(t.questions ? Math.round(t.tokens_total / t.questions) : 0), "Tokens per question", "average"),
    card(fmtCost(t.cost), "Estimated cost", "calculated by LangSmith"),
    card(fmtSec(l.avg), "Average speed", `p95 ${fmtSec(l.p95)} · slowest ${fmtSec(l.max)}`),
    card(Math.round(t.cache_hit_rate * 100) + "%", "Cache hit rate", `${t.cache_hits} instant answers`),
    card(Math.round(t.error_rate * 100) + "%", "Error rate", `${t.errors} failed`),
    card(fmtNum(t.blocked), "Blocked by guardrails", "never reached Gemini"));

  const max = Math.max(1, ...s.daily.map((d) => d.tokens_in + d.tokens_out));
  const chart = h("div", { class: "chart" }, s.daily.map((d) => h("div", { class: "bar-col", title: `${d.date}: ${d.questions} questions, ${fmtNum(d.tokens_in)} in / ${fmtNum(d.tokens_out)} out` },
    h("div", { class: "bar-stack" },
      h("div", { class: "seg-in", style: `height:${(d.tokens_in / max) * 100}%` }),
      h("div", { class: "seg-out", style: `height:${(d.tokens_out / max) * 100}%` })),
    h("div", { class: "bar-label", text: s.daily.length > 14 ? d.date.slice(8) : d.date.slice(5) }))));

  const modes = Object.entries(s.modes).sort((a, b) => b[1] - a[1]);
  const modeTotal = Math.max(1, t.questions);
  const modeBox = modes.length ? modes.map(([m, n]) => h("div", { class: "mode-row" },
    h("span", {}, modeChip(m)),
    h("div", { class: "meter" }, h("div", { class: "meter-fill", style: `width:${(n / modeTotal) * 100}%` })),
    h("span", { class: "num", text: n }))) : [h("div", { class: "muted", text: "No questions in this period." })];

  const rows = runs.length ? runs.map((r) => h("tr", { onclick: () => openRun(r.id), title: "Click for details" },
    h("td", { text: timeAgo(Date.parse(r.started) / 1000) }),
    h("td", { class: "q", text: r.question || "–", title: r.question || "" }),
    h("td", {}, modeChip(r.mode)),
    h("td", { text: r.user || "–" }),
    h("td", { class: "num", text: fmtSec(r.latency_s) }),
    h("td", { class: "num", text: fmtNum(r.tokens_total) }),
    h("td", {}, h("span", { class: "chip " + (r.status === "error" ? "danger" : "ok"), text: r.status })))) :
    [h("tr", {}, h("td", { colspan: "7", class: "muted", text: "No traces yet. Ask a question in the chat and refresh." }))];

  $("dash-body").replaceChildren(
    cards,
    h("div", { class: "two-col" },
      h("div", { class: "box" }, h("h3", { text: "Tokens per day" }),
        h("div", { class: "legend" }, h("span", {}, h("i", { style: "background:var(--accent);opacity:.4" }), "input"),
          h("span", {}, h("i", { style: "background:var(--accent)" }), "output (includes thinking)")), chart),
      h("div", { class: "box" }, h("h3", { text: "How questions were answered" }), modeBox)),
    h("div", { class: "box" }, h("h3", { text: "Recent questions" }),
      s.truncated ? h("div", { class: "dash-note", text: "Showing the newest 500 traces of this period." }) : null,
      h("div", { class: "table-wrap" }, h("table", { class: "runs" },
        h("thead", {}, h("tr", {}, ["When", "Question", "Answered by", "User", "Speed", "Tokens", "Status"].map((x, i) => h("th", { class: i === 4 || i === 5 ? "num" : "", text: x })))),
        h("tbody", {}, rows)))));
}

async function openRun(id) {
  const link = h("a", { class: "btn small", target: "_blank", rel: "noopener noreferrer", hidden: true }, "Open in LangSmith", icon("external", 15));
  const modal = openModal({ title: "Trace details", wide: true, extra: link, content: h("div", { class: "skeleton" }, h("div"), h("div"), h("div")) });
  try {
    const d = await api("/langsmith/runs/" + id);
    const r = d.run, total = Math.max(r.latency_s || 0.01, 0.01);
    const url = safeUrl(d.url);
    if (url) { link.href = url; link.hidden = false; }
    modal.body.replaceChildren(
      h("dl", { class: "kv" },
        h("dt", { text: "Question" }), h("dd", { text: r.question || "–" }),
        h("dt", { text: "Answered by" }), h("dd", {}, modeChip(r.mode)),
        h("dt", { text: "User" }), h("dd", { text: r.user || "–" }),
        h("dt", { text: "Started" }), h("dd", { text: new Date(r.started).toLocaleString() }),
        h("dt", { text: "Speed" }), h("dd", { text: fmtSec(r.latency_s) }),
        h("dt", { text: "Tokens" }), h("dd", { text: `${fmtNum(r.tokens_in)} in · ${fmtNum(r.tokens_out)} out · ${fmtNum(r.tokens_total)} total` }),
        h("dt", { text: "Cost" }), h("dd", { text: fmtCost(r.cost) }),
        r.error ? [h("dt", { text: "Error" }), h("dd", { text: r.error })] : null,
        r.guardrail_stage ? [h("dt", { text: "Guardrail" }), h("dd", { text: "stopped at: " + r.guardrail_stage })] : null),
      h("h4", { class: "muted small", style: "margin-bottom:4px;letter-spacing:.06em", text: "STEPS" }),
      ...d.steps.filter((x) => !x.root).map((x) => h("div", { class: "step" },
        h("div", {}, h("div", { text: x.name }), h("div", { class: "meta", text: x.type + (x.model ? " · " + x.model : "") })),
        h("div", {}, h("div", { class: "tl" }, h("i", { style: `width:${Math.min(100, ((x.latency_s || 0) / total) * 100)}%` })),
          x.error ? h("div", { class: "meta", text: x.error }) : null,
          x.tokens_in || x.tokens_out ? h("div", { class: "meta", text: `${fmtNum(x.tokens_in)} in · ${fmtNum(x.tokens_out)} out` }) : null),
        h("div", { class: "num", text: fmtSec(x.latency_s) }))));
  } catch (e) {
    modal.body.replaceChildren(h("div", { class: "alert alert-danger" }, icon("alert", 18), h("span", { text: e.message })));
  }
}

/* ───────────── boot: wire everything up ───────────── */
hydrateIcons();
applyTheme(document.documentElement.dataset.theme || "light");
if (localStorage.getItem("sbCollapsed") === "1" && !isMobile()) $("app").classList.add("collapsed");

// sign in
$$(".seg-btn").forEach((b) => (b.onclick = () => setAuthMode(b.dataset.mode)));
$("switch-link").onclick = () => setAuthMode(authMode === "login" ? "register" : "login");
$("auth-form").addEventListener("submit", submitAuth);
$("pass-toggle").onclick = () => {
  const show = $("auth-pass").type === "password";
  $("auth-pass").type = show ? "text" : "password";
  $("pass-toggle").replaceChildren(icon(show ? "eyeoff" : "eye", 18));
  $("pass-toggle").setAttribute("aria-label", show ? "Hide password" : "Show password");
};

// shell
$("sb-open").onclick = toggleSidebar;
$("sb-close").onclick = toggleSidebar;
$("scrim").onclick = closeDrawer;
$("theme-btn").onclick = toggleTheme;
$("menu-theme").onclick = () => { toggleTheme(); closeUserMenu(); };
$("menu-logout").onclick = () => logout();
$("user-btn").onclick = (e) => { e.stopPropagation(); toggleUserMenu(); };
document.addEventListener("click", (e) => { if (!$("user-menu").hidden && !$("user-menu").contains(e.target)) closeUserMenu(); });
$$(".nav-item").forEach((b) => (b.onclick = () => setView(b.dataset.view)));
$("new-chat").onclick = newChat;
$("top-new").onclick = newChat;
$("chat-search").addEventListener("input", (e) => { state.search = e.target.value; renderChatList(); });

// composer
$("composer").addEventListener("submit", onSubmit);
$("question").addEventListener("input", () => { autoGrow(); updateComposer(); });
$("question").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("composer").requestSubmit(); } });
$("attach-btn").onclick = pickFiles;
$("gate-upload").onclick = pickFiles;
$("composer").addEventListener("dragover", (e) => e.preventDefault());
$("composer").addEventListener("drop", (e) => { e.preventDefault(); if (e.dataTransfer.files.length) uploadFiles([...e.dataTransfer.files]); });

// documents
const dz = $("dropzone");
dz.onclick = pickFiles;
dz.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pickFiles(); } };
$("file-input").onchange = (e) => { uploadFiles([...e.target.files]); e.target.value = ""; };
["dragenter", "dragover"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("drag"); }));
["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("drag"); }));
dz.addEventListener("drop", (e) => uploadFiles([...e.dataTransfer.files]));
$("refresh-stats").onclick = refreshStats;

// dashboard
$("dash-days").onchange = () => loadDashboard(false);
$("dash-refresh").onclick = () => loadDashboard(true);

// keyboard shortcuts
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" && state.token) {
    e.preventDefault();
    if (isMobile()) $("app").classList.add("drawer-open"); else $("app").classList.remove("collapsed");
    $("scrim").hidden = !$("app").classList.contains("drawer-open");
    $("chat-search").focus();
  }
  if (e.key === "Escape") closeUserMenu();
  if (e.key === "/" && state.token && state.view === "chat" && !isLocked() && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName)) {
    e.preventDefault(); $("question").focus();
  }
});
matchMedia("(max-width: 899px)").addEventListener("change", () => { closeDrawer(); updateComposer(); });

if (state.token) showApp(); else showAuth();

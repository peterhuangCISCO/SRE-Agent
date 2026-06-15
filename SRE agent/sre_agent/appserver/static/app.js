"use strict";

const locale = (() => {
  const parts = window.location.pathname.split("/").filter(Boolean);
  return parts.length > 0 ? parts[0] : "en-US";
})();

const API = `/${locale}/splunkd/__raw/servicesNS/nobody/sre_agent/sre_agent_chat`;

const state = {
  sessionId: null,
  sessions: [],
  messages: [],
  reports: [],
  reportId: null,
  config: {},
  sending: false,
  generatingReport: false,
  view: "chat",
};

const el = (id) => document.getElementById(id);

const dom = {
  sessionList: el("sessionList"),
  reportList: el("reportList"),
  chatWindow: el("chatWindow"),
  chatInput: el("chatInput"),
  chatTitle: el("chatTitle"),
  modelBadge: el("modelBadge"),
  toast: el("toast"),
  sendBtn: el("sendBtn"),
  reportDetail: el("reportDetail"),
  generateReportBtn: el("generateReportBtn"),
};

/* ---------- helpers ---------- */

function notify(text, isError = false) {
  dom.toast.textContent = text;
  dom.toast.classList.remove("hidden");
  dom.toast.style.background = isError ? "#b3261e" : "#1f2023";
  clearTimeout(notify._t);
  notify._t = setTimeout(() => dom.toast.classList.add("hidden"), 2800);
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderMarkdown(text) {
  const source = String(text || "");
  const blocks = source.split(/```/);
  let html = "";
  blocks.forEach((block, index) => {
    if (index % 2 === 1) {
      const cleaned = block.replace(/^[a-zA-Z0-9_-]*\n/, "");
      html += `<pre><code>${escapeHtml(cleaned)}</code></pre>`;
      return;
    }
    html += renderInlineMarkdown(block);
  });
  return html || "<p></p>";
}

function renderInlineMarkdown(block) {
  const lines = block.split("\n");
  let html = "";
  let listOpen = false;
  const flushList = () => {
    if (listOpen) {
      html += "</ul>";
      listOpen = false;
    }
  };
  let paragraph = [];
  const flushParagraph = () => {
    if (paragraph.length) {
      html += `<p>${inline(paragraph.join("<br/>"))}</p>`;
      paragraph = [];
    }
  };

  lines.forEach((raw) => {
    const line = raw.trimEnd();
    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    const bullet = line.match(/^[-*]\s+(.*)$/);
    if (heading) {
      flushParagraph();
      flushList();
      const level = Math.min(heading[1].length + 1, 5);
      html += `<h${level}>${inline(escapeHtml(heading[2]))}</h${level}>`;
    } else if (bullet) {
      flushParagraph();
      if (!listOpen) {
        html += "<ul>";
        listOpen = true;
      }
      html += `<li>${inline(escapeHtml(bullet[1]))}</li>`;
    } else if (line.trim() === "") {
      flushParagraph();
      flushList();
    } else {
      paragraph.push(escapeHtml(line));
    }
  });
  flushParagraph();
  flushList();
  return html;
}

function inline(text) {
  return text
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, '<a href="$2" target="_blank">$1</a>');
}

function encodePayloadBody(body) {
  const payload = typeof body === "string" ? body : JSON.stringify(body || {});
  return new URLSearchParams({ payload }).toString();
}

async function api(path, options = {}) {
  const headers = { Accept: "application/json", ...(options.headers || {}) };
  const requestOptions = { ...options };
  const method = (options.method || "GET").toUpperCase();
  if (method !== "GET") {
    headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8";
    headers["X-Splunk-Form-Key"] = getCsrfToken();
    headers["X-Requested-With"] = "XMLHttpRequest";
    requestOptions.body = encodePayloadBody(options.body);
  }
  const response = await fetch(`${API}/${path}`.replace(/\/+$/, ""), {
    credentials: "include",
    ...requestOptions,
    headers,
  });
  let payload = {};
  try {
    payload = await response.json();
  } catch (_) {
    payload = {};
  }
  if (!response.ok) {
    throw new Error(payload.error || `Request failed (${response.status})`);
  }
  return payload;
}

function getCsrfToken() {
  const match = document.cookie.match(/splunkweb_csrf_token[^=]*=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

function formatTimestamp(seconds) {
  if (!seconds) return "";
  try {
    return new Date(Number(seconds) * 1000).toLocaleString();
  } catch (_) {
    return "";
  }
}

/* ---------- rendering ---------- */

function evidenceHtml(evidence) {
  if (!Array.isArray(evidence) || evidence.length === 0) return "";
  return evidence
    .map((item) => {
      if (item.kind === "splunk_rows") {
        const rows = Array.isArray(item.rows) ? item.rows : [];
        const headers = rows.length ? Object.keys(rows[0]) : [];
        const head = headers.map((h) => `<th>${escapeHtml(h)}</th>`).join("");
        const body = rows
          .slice(0, 100)
          .map(
            (row) =>
              `<tr>${headers.map((h) => `<td>${escapeHtml(row[h] ?? "")}</td>`).join("")}</tr>`
          )
          .join("");
        return `
          <details class="evidence" open>
            <summary><span class="badge rows">Splunk</span> ${rows.length} rows · ${escapeHtml(
          item.query || ""
        )}</summary>
            <div class="evidence-body">
              ${
                rows.length
                  ? `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`
                  : "<div>No rows returned.</div>"
              }
            </div>
          </details>`;
      }
      return `<details class="evidence"><summary><span class="badge unknown">tool</span> result</summary><div class="evidence-body"><pre><code>${escapeHtml(
        JSON.stringify(item, null, 2)
      )}</code></pre></div></details>`;
    })
    .join("");
}

function messageRow(msg) {
  const row = document.createElement("div");
  row.className = `msg-row ${msg.role}`;
  const avatar = msg.role === "assistant" ? `<div class="avatar assistant">SRE</div>` : "";
  const inner =
    msg.role === "assistant"
      ? renderMarkdown(msg.content) + evidenceHtml(msg.evidence)
      : `<div>${escapeHtml(msg.content)}</div>`;
  row.innerHTML = `${avatar}<div class="bubble">${inner}</div>`;
  return row;
}

function renderMessages() {
  dom.chatWindow.innerHTML = "";
  if (state.messages.length === 0 && !state.sending) {
    renderEmptyState();
    return;
  }
  state.messages.forEach((msg) => dom.chatWindow.appendChild(messageRow(msg)));
  if (state.sending) {
    const row = document.createElement("div");
    row.className = "msg-row assistant";
    row.innerHTML =
      `<div class="avatar assistant">SRE</div><div class="bubble"><div class="typing"><span></span><span></span><span></span></div></div>`;
    dom.chatWindow.appendChild(row);
  }
  dom.chatWindow.scrollTop = dom.chatWindow.scrollHeight;
}

function renderEmptyState() {
  dom.chatWindow.innerHTML = `
    <div class="empty-state">
      <div class="empty-logo">SRE</div>
      <h1>How can I help with service health?</h1>
      <p>Ask a question and I can run read-only SPL through Splunk MCP to detect anomalies, explain system behavior, and draft operational responses.</p>
      <div class="suggestions">
        <button class="suggestion">Summarize service health in the last 60 minutes</button>
        <button class="suggestion">Detect anomalies in latency, errors, and saturation today</button>
        <button class="suggestion">Find the likely root cause of checkout latency</button>
      </div>
    </div>`;
  bindSuggestions();
}

function bindSuggestions() {
  dom.chatWindow.querySelectorAll(".suggestion").forEach((btn) => {
    btn.onclick = () => {
      dom.chatInput.value = btn.textContent.trim();
      autoGrow();
      dom.chatInput.focus();
    };
  });
}

function renderSessions() {
  dom.sessionList.innerHTML = "";
  state.sessions.forEach((session) => {
    const li = document.createElement("li");
    li.textContent = session.title || "New chat";
    if (session._key === state.sessionId) li.classList.add("active");
    li.onclick = () => openSession(session._key);
    dom.sessionList.appendChild(li);
  });
}

function renderReportList() {
  dom.reportList.innerHTML = "";
  if (state.reports.length === 0) {
    const li = document.createElement("li");
    li.className = "muted";
    li.textContent = "No reports yet";
    dom.reportList.appendChild(li);
    return;
  }
  state.reports.forEach((report) => {
    const li = document.createElement("li");
    li.textContent = report.title || "SRE report";
    if (report._key === state.reportId) li.classList.add("active");
    li.onclick = () => openReport(report._key);
    dom.reportList.appendChild(li);
  });
}

function updateChatHeader() {
  const active = state.sessions.find((s) => s._key === state.sessionId);
  dom.chatTitle.textContent = active ? active.title || "New chat" : "New chat";
  const model = state.config.model || "not set";
  dom.modelBadge.textContent = `model: ${model}`;
}

/* ---------- view switching ---------- */

function switchView(view) {
  state.view = view;
  document.querySelectorAll(".nav-pill").forEach((p) => p.classList.toggle("active", p.dataset.view === view));
  el("sessionsGroup").classList.toggle("hidden", view !== "chat");
  el("reportsGroup").classList.toggle("hidden", view !== "reports");
  el("chatView").classList.toggle("active", view === "chat");
  el("reportsView").classList.toggle("active", view === "reports");
  dom.generateReportBtn.classList.toggle("hidden", view !== "chat");
  if (view === "reports") {
    refreshReports();
  }
}

/* ---------- data flow ---------- */

async function refreshSessions() {
  try {
    const data = await api("sessions");
    state.sessions = data.sessions || [];
    renderSessions();
    updateChatHeader();
  } catch (error) {
    notify(error.message, true);
  }
}

async function openSession(sessionId) {
  state.sessionId = sessionId;
  renderSessions();
  updateChatHeader();
  try {
    const detail = await api(`session?session_id=${encodeURIComponent(sessionId)}`);
    state.messages = detail.messages || [];
    renderMessages();
  } catch (error) {
    notify(error.message, true);
  }
}

function startNewChat() {
  state.sessionId = null;
  state.messages = [];
  switchView("chat");
  renderSessions();
  updateChatHeader();
  renderMessages();
  dom.chatInput.focus();
}

async function sendMessage(text) {
  if (state.sending) return;
  const message = text.trim();
  if (!message) return;

  state.messages.push({ role: "user", content: message });
  state.sending = true;
  setSending(true);
  renderMessages();

  try {
    const data = await api("chat", {
      method: "POST",
      body: JSON.stringify({ session_id: state.sessionId, message }),
    });
    state.sessionId = data.session_id;
    const assistant = data.assistant_message || {};
    state.messages.push({
      role: "assistant",
      content: assistant.content || "",
      evidence: assistant.evidence || data.evidence || [],
    });
    await refreshSessions();
  } catch (error) {
    state.messages.push({ role: "assistant", content: `⚠️ ${error.message}`, evidence: [] });
    notify(error.message, true);
  } finally {
    state.sending = false;
    setSending(false);
    renderMessages();
  }
}

function setSending(isSending) {
  dom.sendBtn.disabled = isSending;
}

/* ---------- reports ---------- */

async function generateReport() {
  if (state.generatingReport) return;
  if (!state.sessionId) {
    notify("Open or start a chat first.", true);
    return;
  }
  state.generatingReport = true;
  dom.generateReportBtn.disabled = true;
  const original = dom.generateReportBtn.innerHTML;
  dom.generateReportBtn.innerHTML = "<span>⏳</span> Generating…";
  try {
    const data = await api("report", {
      method: "POST",
      body: JSON.stringify({ session_id: state.sessionId }),
    });
    notify("Report generated");
    await refreshReports();
    switchView("reports");
    if (data.report && data.report._key) {
      openReportFromData(data.report);
    }
  } catch (error) {
    notify(error.message, true);
  } finally {
    state.generatingReport = false;
    dom.generateReportBtn.disabled = false;
    dom.generateReportBtn.innerHTML = original;
  }
}

async function refreshReports() {
  try {
    const data = await api("reports");
    state.reports = data.reports || [];
    renderReportList();
  } catch (error) {
    notify(error.message, true);
  }
}

async function openReport(reportId) {
  try {
    const data = await api(`report?report_id=${encodeURIComponent(reportId)}`);
    if (data.report) openReportFromData(data.report);
  } catch (error) {
    notify(error.message, true);
  }
}

function openReportFromData(report) {
  state.reportId = report._key;
  renderReportList();
  dom.reportDetail.innerHTML = `
    <article class="report-article">
      <header class="report-header">
        <h1>${escapeHtml(report.title || "SRE report")}</h1>
        <div class="report-meta">Generated ${escapeHtml(formatTimestamp(report.created_at))}</div>
      </header>
      <div class="report-body">${renderMarkdown(report.content || "")}</div>
    </article>`;
  dom.reportDetail.scrollTop = 0;
}

/* ---------- settings ---------- */

async function loadConfig() {
  try {
    const data = await api("config");
    state.config = data.config || {};
    fillConfigForm();
    updateChatHeader();
  } catch (error) {
    notify(error.message, true);
  }
}

function fillConfigForm() {
  const c = state.config;
  el("baseUrl").value = c.base_url || "";
  el("modelName").value = c.model || "";
  el("mcpEndpoint").value = c.mcp_endpoint || "";
  el("modelKeyState").textContent = c.has_model_api_key ? "(set)" : "(not set)";
  el("mcpTokenState").textContent = c.has_mcp_token ? "(set)" : "(not set)";
}

async function saveModelConfig() {
  try {
    const data = await api("config", {
      method: "POST",
      body: JSON.stringify({
        base_url: el("baseUrl").value.trim(),
        model: el("modelName").value.trim(),
        model_api_key: el("modelApiKey").value.trim(),
        mcp_endpoint: el("mcpEndpoint").value.trim(),
        mcp_token: el("mcpToken").value.trim(),
      }),
    });
    state.config = data.config || {};
    el("modelApiKey").value = "";
    el("mcpToken").value = "";
    fillConfigForm();
    updateChatHeader();
    notify("Model settings saved");
  } catch (error) {
    notify(error.message, true);
  }
}

function openSettings() {
  fillConfigForm();
  el("settingsOverlay").classList.remove("hidden");
}

function closeSettings() {
  el("settingsOverlay").classList.add("hidden");
}

/* ---------- composer ---------- */

function autoGrow() {
  dom.chatInput.style.height = "auto";
  dom.chatInput.style.height = Math.min(dom.chatInput.scrollHeight, 200) + "px";
}

/* ---------- wiring ---------- */

function bindEvents() {
  el("newChatBtn").onclick = startNewChat;
  el("openSettingsBtn").onclick = openSettings;
  el("closeSettingsBtn").onclick = closeSettings;
  el("saveModelBtn").onclick = saveModelConfig;
  dom.generateReportBtn.onclick = generateReport;

  document.querySelectorAll(".nav-pill").forEach((pill) => {
    pill.onclick = () => switchView(pill.dataset.view);
  });

  el("settingsOverlay").onclick = (event) => {
    if (event.target === el("settingsOverlay")) closeSettings();
  };

  document.querySelectorAll(".modal-tab").forEach((tab) => {
    tab.onclick = () => {
      document.querySelectorAll(".modal-tab").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".pane").forEach((p) => p.classList.remove("active"));
      tab.classList.add("active");
      el(tab.dataset.pane).classList.add("active");
    };
  });

  el("chatForm").onsubmit = (event) => {
    event.preventDefault();
    const text = dom.chatInput.value;
    dom.chatInput.value = "";
    autoGrow();
    sendMessage(text);
  };

  dom.chatInput.addEventListener("input", autoGrow);
  dom.chatInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      el("chatForm").requestSubmit();
    }
  });
}

(function init() {
  try {
    bindEvents();
    renderMessages();
    refreshSessions();
    loadConfig();
  } catch (error) {
    notify(`Init error: ${error.message}`, true);
  }
})();

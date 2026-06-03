const STATUS_LABELS = {
  working: "Working",
  reconnecting: "Reconnecting",
  stopped: "Stopped",
};

const grid = document.getElementById("agents-grid");
const activeCount = document.getElementById("active-count");
const totalCount = document.getElementById("total-count");
const workspaceFilter = document.getElementById("workspace-filter");
const allWorkspacesCb = document.getElementById("all-workspaces");
const refreshBtn = document.getElementById("refresh-btn");

let agents = [];
let stats = { active: 0, total: 0 };
const cardFingerprints = new Map();

function apiUrl() {
  const params = new URLSearchParams();
  if (allWorkspacesCb.checked || workspaceFilter.value === "") {
    params.set("all_workspaces", "true");
  } else {
    params.set("workspace", workspaceFilter.value);
  }
  return `/api/agents?${params}`;
}

function shortId(id) {
  return id ? id.slice(0, 8) : "";
}

function formatElapsed(seconds) {
  if (seconds == null || seconds < 0) return "";
  if (seconds < 60) return `${seconds}s`;
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  if (m < 60) return s ? `${m}m ${s}s` : `${m}m`;
  const h = Math.floor(m / 60);
  const rm = m % 60;
  return rm ? `${h}h ${rm}m` : `${h}h`;
}

function cardTitle(a) {
  return a.session_name || shortId(a.session_id) || "(unknown)";
}

function statusClass(status) {
  return (status || "stopped").replace(/[^a-z0-9]/g, "_");
}

function statusLabel(a, now = Date.now()) {
  const key = a.status || "stopped";
  const name = STATUS_LABELS[key] || key;
  const t = Date.parse(a.status_updated_at || 0);
  if (!t) return name;
  const sec = Math.max(0, Math.floor((now - t) / 1000));
  return `${name} · ${formatElapsed(sec)}`;
}

async function fetchAgents() {
  const res = await fetch(apiUrl());
  const data = await res.json();
  agents = data.agents || [];
  stats = data.stats || { active: 0, total: agents.length };
  render();
}

function updateWorkspaceFilter() {
  const slugs = [...new Set(agents.map((a) => a.workspace_slug).filter(Boolean))].sort();
  const current = workspaceFilter.value;
  workspaceFilter.innerHTML =
    '<option value="Data,home-XiaqiangTang" selected>Data + home</option><option value="Data">Data only</option><option value="">All workspaces</option>';
  for (const slug of slugs) {
    if (slug === "Data") continue;
    const opt = document.createElement("option");
    opt.value = slug;
    opt.textContent = slug;
    workspaceFilter.appendChild(opt);
  }
  if ([...workspaceFilter.options].some((o) => o.value === current)) {
    workspaceFilter.value = current;
  }
}

function agentFingerprint(a) {
  return JSON.stringify([
    a.status,
    a.session_name,
    a.current_instruction,
    a.task_preview,
    a.last_reply,
    a.last_reply_preview,
    a.last_tool,
    a.activity_at,
    a.instruction_elapsed_s,
    a.is_active,
    a.last_stop_status,
    a.cwd,
    a.model,
    a.workspace_slug,
  ]);
}

function renderReplyBlock(a) {
  const body = a.last_reply || a.last_reply_preview;
  if (!body) return "";
  return `
    <div class="reply-block">
      <p class="reply-label">Agent 回复</p>
      <pre class="reply-body">${escapeHtml(body)}</pre>
    </div>`;
}

function cardHtml(a) {
  const status = a.status || "stopped";
  const label = statusLabel(a);
  const err =
    a.last_stop_status && a.last_stop_status !== "completed"
      ? `<span class="error-badge">${a.last_stop_status}</span>`
      : "";
  const updated = a.activity_at
    ? new Date(a.activity_at).toLocaleString()
    : "—";
  const elapsed =
    a.is_active && a.instruction_elapsed_s != null
      ? `<p class="instruction-elapsed">当前 instruction（运行 ${formatElapsed(a.instruction_elapsed_s)}）</p>`
      : "";
  const instruction = escapeHtml(
    a.current_instruction || a.task_preview || "(no instruction)"
  );
  const dotClass = `status-${statusClass(status)}`;
  return `
    <div class="card-header">
      <span class="status-dot ${dotClass}"></span>
      <div class="card-titles">
        <h2 class="card-title">${escapeHtml(cardTitle(a))}</h2>
        <p class="card-subtitle">${escapeHtml(shortId(a.session_id))} · ${escapeHtml(a.workspace_slug || "")} · ${escapeHtml(a.model || "—")}</p>
      </div>
      <span class="status-label" data-role="status-label">${escapeHtml(label)}</span>
      ${err}
    </div>
    ${elapsed}
    <p class="instruction-body">${instruction}</p>
    ${renderReplyBlock(a)}
    <p class="meta">${escapeHtml(a.cwd || "—")}</p>
    <p class="meta">Tool: ${escapeHtml(a.last_tool || "—")} · 最近交互 ${updated}</p>`;
}

function render() {
  const filter = workspaceFilter.value;
  const allowed = filter ? filter.split(",").map((s) => s.trim()) : null;
  const filtered = (allowed
    ? agents.filter((a) => allowed.includes(a.workspace_slug))
    : agents
  ).slice().sort((a, b) => {
    const ta = Date.parse(a.activity_at || a.updated_at || 0);
    const tb = Date.parse(b.activity_at || b.updated_at || 0);
    return tb - ta;
  });

  const active = filtered.filter((a) => a.is_active);
  activeCount.textContent = allWorkspacesCb.checked
    ? active.length
    : stats.active;
  totalCount.textContent = allWorkspacesCb.checked
    ? filtered.length
    : stats.total;
  updateWorkspaceFilter();

  const emptyEl = grid.querySelector(".empty");
  if (filtered.length === 0) {
    grid.querySelectorAll(".card").forEach((el) => el.remove());
    cardFingerprints.clear();
    if (!emptyEl) {
      const p = document.createElement("p");
      p.className = "empty";
      p.textContent = "No agents found. Start a Cursor CLI session.";
      grid.appendChild(p);
    }
    return;
  }
  if (emptyEl) emptyEl.remove();

  const seen = new Set();
  for (const a of filtered) {
    const id = a.session_id;
    seen.add(id);
    const fp = agentFingerprint(a);
    let card = grid.querySelector(`[data-session-id="${id}"]`);
    if (!card) {
      card = document.createElement("article");
      card.className = "card";
      card.dataset.sessionId = id;
      grid.appendChild(card);
    }
    if (cardFingerprints.get(id) !== fp) {
      card.innerHTML = cardHtml(a);
      cardFingerprints.set(id, fp);
    }
  }

  for (const card of grid.querySelectorAll(".card")) {
    const id = card.dataset.sessionId;
    if (!seen.has(id)) {
      card.remove();
      cardFingerprints.delete(id);
    }
  }

  const ordered = filtered.map((a) =>
    grid.querySelector(`[data-session-id="${a.session_id}"]`)
  );
  for (const el of ordered) {
    if (el) grid.appendChild(el);
  }
}

function escapeHtml(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}

function connectSSE() {
  const es = new EventSource("/api/events");
  es.onmessage = () => fetchAgents();
  es.onerror = () => {
    es.close();
    setTimeout(connectSSE, 3000);
  };
}

refreshBtn.addEventListener("click", fetchAgents);
workspaceFilter.addEventListener("change", fetchAgents);
allWorkspacesCb.addEventListener("change", fetchAgents);

function tickStatusDurations() {
  const filter = workspaceFilter.value;
  const allowed = filter ? filter.split(",").map((s) => s.trim()) : null;
  const filtered = allowed
    ? agents.filter((a) => allowed.includes(a.workspace_slug))
    : agents;
  for (const a of filtered) {
    const el = grid.querySelector(
      `[data-session-id="${a.session_id}"] [data-role="status-label"]`
    );
    if (el) el.textContent = statusLabel(a);
  }
}

fetchAgents();
connectSSE();
setInterval(tickStatusDurations, 1000);

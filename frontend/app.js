// Research Assistant — live multi-agent chat UI.
// Renders the agent conversation WhatsApp-style: bubbles, tool cards, and
// live "thinking" / "running tool" indicators, plus a PDF download at the end.

// ----- Agent presentation metadata -------------------------------------- //
const AGENTS = {
  Researcher: { label: "Researcher", emoji: "🔎", key: "researcher" },
  Organizer: { label: "Organizer", emoji: "🗂️", key: "organizer" },
  Critic: { label: "Critic", emoji: "🧐", key: "critic" },
  ReportGenerator: { label: "Report Generator", emoji: "📄", key: "reportgenerator" },
  Admin: { label: "Tools", emoji: "⚙️", key: "admin" },
  system: { label: "System", emoji: "ℹ️", key: "system" },
  user: { label: "You", emoji: "🧑", key: "user" },
};
const agentInfo = (name) =>
  AGENTS[name] || { label: name, emoji: "🤖", key: "system" };

// ----- DOM handles ------------------------------------------------------- //
const conversation = document.getElementById("conversation");
const emptyState = document.getElementById("empty-state");
const composer = document.getElementById("composer");
const questionEl = document.getElementById("question");
const sendBtn = document.getElementById("send-btn");
const statusPill = document.getElementById("status-pill");
const headerStatus = document.getElementById("header-status");
const headerDownload = document.getElementById("header-download");

let socket = null;
let activeIndicator = null;
let running = false;

// ----- Tiny, safe Markdown renderer ------------------------------------- //
function escapeHtml(s) {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function renderInline(text) {
  let t = escapeHtml(text);
  // links [label](url)
  t = t.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  // citation markers [1], [2][3] -> badges (avoid matching the link label above)
  t = t.replace(/\[(\d{1,3})\]/g, '<sup class="cite">$1</sup>');
  // bold / italic / inline code
  t = t.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  t = t.replace(/(^|[^*])\*([^*]+)\*/g, "$1<em>$2</em>");
  t = t.replace(/`([^`]+)`/g, "<code>$1</code>");
  // bare URLs
  t = t.replace(/(^|\s)(https?:\/\/[^\s<]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
  return t;
}

function renderMarkdown(text) {
  const lines = text.split("\n");
  let html = "";
  let inList = false;
  const closeList = () => {
    if (inList) {
      html += "</ul>";
      inList = false;
    }
  };
  for (const raw of lines) {
    const line = raw.trimEnd();
    const h = line.match(/^(#{1,3})\s+(.*)$/);
    const li = line.match(/^[-*]\s+(.*)$/);
    if (h) {
      closeList();
      const lvl = h[1].length;
      html += `<h${lvl}>${renderInline(h[2])}</h${lvl}>`;
    } else if (li) {
      if (!inList) {
        html += "<ul>";
        inList = true;
      }
      html += `<li>${renderInline(li[1])}</li>`;
    } else if (line === "") {
      closeList();
    } else {
      closeList();
      html += `<p>${renderInline(line)}</p>`;
    }
  }
  closeList();
  return html;
}

// ----- Helpers ----------------------------------------------------------- //
function fmtTime(ts) {
  const d = ts ? new Date(ts) : new Date();
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function scrollToBottom() {
  conversation.scrollTop = conversation.scrollHeight;
}

function hideEmptyState() {
  if (emptyState) emptyState.style.display = "none";
}

function clearIndicator() {
  if (activeIndicator) {
    activeIndicator.remove();
    activeIndicator = null;
  }
}

function avatarEl(info) {
  const a = document.createElement("div");
  a.className = `avatar ${info.key}`;
  a.textContent = info.emoji;
  return a;
}

// ----- Renderers per message type --------------------------------------- //
function addUserMessage(text) {
  hideEmptyState();
  const info = agentInfo("user");
  const row = document.createElement("div");
  row.className = "row right";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML = `<div class="md">${renderMarkdown(text)}</div>` +
    `<span class="time">${fmtTime()}</span>`;
  row.appendChild(bubble);
  row.appendChild(avatarEl(info));
  conversation.appendChild(row);
  scrollToBottom();
}

function addAgentMessage(name, content, ts) {
  hideEmptyState();
  const info = agentInfo(name);
  const row = document.createElement("div");
  row.className = "row left";
  row.appendChild(avatarEl(info));
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML =
    `<span class="name ${info.key}">${info.label}</span>` +
    `<div class="md">${renderMarkdown(content)}</div>` +
    `<span class="time">${fmtTime(ts)}</span>`;
  row.appendChild(bubble);
  conversation.appendChild(row);
  scrollToBottom();
}

function addToolCall(name, content, ts) {
  hideEmptyState();
  const info = agentInfo(name);
  const card = document.createElement("div");
  card.className = "tool-card call";
  card.innerHTML =
    `<span class="ico">🔧</span>` +
    `<div class="body">` +
    `<span class="label">${info.label} is calling a tool</span>` +
    `<span class="detail">${escapeHtml(content)}</span>` +
    `</div>`;
  conversation.appendChild(card);
  scrollToBottom();
}

function addToolResult(content, ts) {
  hideEmptyState();
  const card = document.createElement("div");
  card.className = "tool-card result";
  card.innerHTML =
    `<span class="ico">📄</span>` +
    `<div class="body">` +
    `<span class="label">Tool result</span>` +
    `<span class="detail">${escapeHtml(content)}</span>` +
    `</div>`;
  conversation.appendChild(card);
  scrollToBottom();
}

function showThinking(name) {
  clearIndicator();
  hideEmptyState();
  const info = agentInfo(name);
  const wrap = document.createElement("div");
  wrap.className = "indicator";
  wrap.appendChild(avatarEl(info));
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML =
    `<span class="label">${info.label} is thinking</span>` +
    `<span class="dots"><span></span><span></span><span></span></span>`;
  wrap.appendChild(bubble);
  conversation.appendChild(wrap);
  activeIndicator = wrap;
  scrollToBottom();
}

function showToolRunning(name, tools) {
  clearIndicator();
  hideEmptyState();
  const info = agentInfo("Admin");
  const wrap = document.createElement("div");
  wrap.className = "indicator";
  wrap.appendChild(avatarEl(info));
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML =
    `<span class="spinner"></span>` +
    `<span class="label">Running ${escapeHtml(tools || "tool")}…</span>`;
  wrap.appendChild(bubble);
  conversation.appendChild(wrap);
  activeIndicator = wrap;
  scrollToBottom();
}

function addNotice(text, isError) {
  const n = document.createElement("div");
  n.className = "notice" + (isError ? " error" : "");
  n.textContent = text;
  conversation.appendChild(n);
  scrollToBottom();
}

function addDownloadCard(sessionId) {
  const card = document.createElement("div");
  card.className = "download-card";
  card.innerHTML =
    `<div class="dl-icon">📑</div>` +
    `<h3>Your research report is ready</h3>` +
    `<p>Full report with a cited references section.</p>` +
    `<a class="download-btn" href="/report/${sessionId}" target="_blank" rel="noopener">⬇ Download PDF</a>`;
  conversation.appendChild(card);
  scrollToBottom();
}

// ----- Status helpers ---------------------------------------------------- //
function setStatus(state, headerText) {
  statusPill.className = `status-pill ${state}`;
  const labels = { idle: "Idle", working: "Working…", done: "Done", error: "Error" };
  statusPill.textContent = labels[state] || state;
  if (headerText) headerStatus.textContent = headerText;
}

function setRunning(isRunning) {
  running = isRunning;
  sendBtn.disabled = isRunning;
  questionEl.disabled = isRunning;
}

// ----- WebSocket --------------------------------------------------------- //
function connect(sessionId) {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  socket = new WebSocket(`${proto}://${location.host}/ws/${sessionId}`);

  socket.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    handleEvent(msg, sessionId);
  };
  socket.onerror = () => setStatus("error", "Connection error");
  socket.onclose = () => {
    if (running) setRunning(false);
  };
}

function handleEvent(msg, sessionId) {
  // Any concrete event supersedes a transient indicator.
  if (msg.type !== "thinking" && msg.type !== "tool_running") clearIndicator();

  switch (msg.type) {
    case "thinking":
      showThinking(msg.agent);
      setStatus("working", `${agentInfo(msg.agent).label} is thinking…`);
      break;
    case "tool_running":
      showToolRunning(msg.agent, msg.content);
      setStatus("working", `Running ${msg.content}…`);
      break;
    case "tool_call":
      addToolCall(msg.agent, msg.content, msg.timestamp);
      break;
    case "tool_result":
      addToolResult(msg.content, msg.timestamp);
      break;
    case "message":
      addAgentMessage(msg.agent, msg.content, msg.timestamp);
      break;
    case "status":
      addNotice(msg.content, false);
      break;
    case "error":
      addNotice(msg.content, true);
      setStatus("error", "Something went wrong");
      setRunning(false);
      break;
    case "done":
      setRunning(false);
      if (msg.report_ready) {
        setStatus("done", "Research complete");
        addNotice("✅ Research complete", false);
        addDownloadCard(sessionId);
        headerDownload.href = `/report/${sessionId}`;
        headerDownload.classList.remove("hidden");
      } else {
        setStatus("done", "Finished");
        addNotice(msg.content || "Finished (no PDF produced).", false);
      }
      break;
    default:
      break;
  }
}

// ----- Submit flow ------------------------------------------------------- //
async function startResearch(question) {
  // Reset conversation for a fresh run.
  clearIndicator();
  conversation.querySelectorAll(".row, .tool-card, .indicator, .notice, .download-card")
    .forEach((el) => el.remove());
  headerDownload.classList.add("hidden");
  if (socket) {
    socket.onclose = null;
    socket.close();
  }

  addUserMessage(question);
  setRunning(true);
  setStatus("working", "Starting research…");

  try {
    const resp = await fetch("/research", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error(err.detail || `HTTP ${resp.status}`);
    }
    const data = await resp.json();
    connect(data.session_id);
  } catch (err) {
    addNotice(`Failed to start: ${err.message}`, true);
    setStatus("error", "Failed to start");
    setRunning(false);
  }
}

// ----- Composer behaviour ------------------------------------------------ //
function autoGrow() {
  questionEl.style.height = "auto";
  questionEl.style.height = Math.min(questionEl.scrollHeight, 140) + "px";
}

questionEl.addEventListener("input", autoGrow);
questionEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    composer.requestSubmit();
  }
});

composer.addEventListener("submit", (e) => {
  e.preventDefault();
  if (running) return;
  const question = questionEl.value.trim();
  if (question.length < 3) return;
  questionEl.value = "";
  autoGrow();
  startResearch(question);
});

// Suggestion chips prefill and submit.
document.getElementById("suggestions")?.addEventListener("click", (e) => {
  const chip = e.target.closest(".chip");
  if (!chip || running) return;
  startResearch(chip.textContent.trim());
});

// agent-bridge PWA. Vanilla JS, no build step.
// Three views: session list / session detail / digest.

const TOKEN_KEY = 'agent-bridge-token';
const POLL_MS = 3000;

const $main = document.getElementById('main');
const $title = document.getElementById('title');
const $back = document.getElementById('back-btn');
const $digestBtn = document.getElementById('digest-btn');
const $logout = document.getElementById('logout-btn');

let token = localStorage.getItem(TOKEN_KEY) || '';
let pollTimer = null;
let currentView = null;

$back.onclick = () => showSessions();
$digestBtn.onclick = () => showDigest();
$logout.onclick = () => {
  if (!confirm('Forget the bearer token on this device?')) return;
  localStorage.removeItem(TOKEN_KEY);
  token = '';
  render();
};

async function api(path, opts = {}) {
  const headers = { 'Authorization': `Bearer ${token}`, ...(opts.headers || {}) };
  if (opts.body && !headers['Content-Type']) headers['Content-Type'] = 'application/json';
  const res = await fetch(path, { ...opts, headers });
  if (res.status === 401 || res.status === 403) {
    localStorage.removeItem(TOKEN_KEY);
    token = '';
    render();
    throw new Error('auth failed — token cleared');
  }
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${text}`);
  }
  if (res.status === 204) return null;
  return res.json();
}

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') node.className = v;
    else if (k === 'onclick') node.onclick = v;
    else if (k === 'html') node.innerHTML = v;
    else node.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c == null) continue;
    node.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
  }
  return node;
}

function clearPoll() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
}

function setNav({ back = false, digest = false, logout = true } = {}) {
  $back.style.display = back ? '' : 'none';
  $digestBtn.style.display = digest ? '' : 'none';
  $logout.style.display = logout ? '' : 'none';
}

// ---------- Token gate ----------
function showGate() {
  clearPoll();
  currentView = 'gate';
  $title.textContent = 'agent-bridge';
  setNav({ logout: false });
  $main.replaceChildren(
    el('div', { class: 'gate' },
      el('div', { class: 'muted' }, 'Paste the bearer token from ~/.config/agent-bridge/token on the host:'),
      (() => {
        const input = el('input', { type: 'password', autocomplete: 'off', autocapitalize: 'off', autocorrect: 'off', spellcheck: 'false' });
        const btn = el('button', { class: 'primary', onclick: () => {
          token = input.value.trim();
          if (!token) return;
          localStorage.setItem(TOKEN_KEY, token);
          render();
        } }, 'Save');
        input.addEventListener('keydown', (e) => { if (e.key === 'Enter') btn.click(); });
        const wrap = el('div', {}, input, btn);
        setTimeout(() => input.focus(), 50);
        return wrap;
      })(),
    ),
  );
}

// ---------- Sessions ----------
async function showSessions() {
  clearPoll();
  currentView = 'sessions';
  $title.textContent = 'agents';
  setNav({ digest: true });
  $main.replaceChildren(el('div', { class: 'muted' }, 'loading…'));
  try {
    const sessions = await api('/sessions');
    renderSessions(sessions);
    pollTimer = setInterval(async () => {
      if (currentView !== 'sessions') return;
      try { renderSessions(await api('/sessions')); } catch (e) { /* keep last view */ }
    }, POLL_MS * 2);
  } catch (e) {
    $main.replaceChildren(el('div', { class: 'err' }, String(e.message)));
  }
}

function renderSessions(sessions) {
  if (!sessions.length) {
    $main.replaceChildren(el('div', { class: 'muted' }, 'No tmux sessions. Start one with `agent-start <project> <claude|codex|aider>` on the host.'));
    return;
  }
  const cards = sessions
    .sort((a, b) => b.activity_unix - a.activity_unix)
    .map((s) => el('div', { class: 'session-card', onclick: () => showDetail(s.name) },
      el('div', {},
        el('div', { class: 'name' },
          el('span', { class: 'dot ' + (s.attached ? 'attached' : '') }),
          s.name,
        ),
        el('div', { class: 'meta' },
          `${s.windows} window${s.windows === 1 ? '' : 's'} · ${formatRel(s.activity_unix)}`),
      ),
      el('div', { class: 'muted' }, '›'),
    ));
  $main.replaceChildren(...cards);
}

function formatRel(unix) {
  const sec = Math.max(0, Math.floor(Date.now() / 1000) - unix);
  if (sec < 60) return `${sec}s ago`;
  if (sec < 3600) return `${Math.floor(sec / 60)}m ago`;
  if (sec < 86400) return `${Math.floor(sec / 3600)}h ago`;
  return `${Math.floor(sec / 86400)}d ago`;
}

// ---------- Session detail ----------
async function showDetail(name) {
  clearPoll();
  currentView = 'detail:' + name;
  $title.textContent = name;
  setNav({ back: true });

  const $tail = el('pre', { class: 'tail' }, 'loading…');
  const $textarea = el('textarea', { placeholder: 'message to send (Enter pressed after)…' });
  const $sendBtn = el('button', { class: 'primary', onclick: send }, 'Send');
  const $sendNoEnter = el('button', { onclick: () => send(false) }, 'Send (no Enter)');
  const $err = el('div', { class: 'err' });

  function key(label, keys) {
    return el('button', { onclick: async () => {
      try { await api(`/sessions/${encodeURIComponent(name)}/key`, { method: 'POST', body: JSON.stringify({ keys }) }); }
      catch (e) { $err.textContent = e.message; }
    } }, label);
  }

  async function send(pressEnter = true) {
    const text = $textarea.value;
    if (!text) return;
    $err.textContent = '';
    try {
      await api(`/sessions/${encodeURIComponent(name)}/send`, {
        method: 'POST',
        body: JSON.stringify({ text, press_enter: pressEnter }),
      });
      $textarea.value = '';
      await refreshTail();
    } catch (e) { $err.textContent = e.message; }
  }

  async function refreshTail() {
    try {
      const data = await api(`/sessions/${encodeURIComponent(name)}/tail?lines=300`);
      $tail.textContent = data.text;
      $tail.scrollTop = $tail.scrollHeight;
    } catch (e) { $err.textContent = e.message; }
  }

  $main.replaceChildren(
    $tail,
    el('div', { class: 'compose' }, $textarea, $sendBtn),
    el('div', { class: 'compose' }, $sendNoEnter,
      el('button', { onclick: refreshTail }, 'Refresh')),
    el('div', { class: 'keys' },
      key('Esc', ['Escape']),
      key('Ctrl-C', ['C-c']),
      key('Ctrl-D', ['C-d']),
      key('↑', ['Up']),
      key('↓', ['Down']),
      key('Enter', ['Enter']),
      key('Tab', ['Tab']),
      key('y', ['y', 'Enter']),
      key('n', ['n', 'Enter']),
    ),
    $err,
  );

  await refreshTail();
  pollTimer = setInterval(() => {
    if (currentView === 'detail:' + name) refreshTail();
  }, POLL_MS);
}

// ---------- Digest ----------
async function showDigest() {
  clearPoll();
  currentView = 'digest';
  $title.textContent = 'digest';
  setNav({ back: true });
  $main.replaceChildren(el('div', { class: 'muted' }, 'summarizing all sessions… (uses claude headless, may take a minute)'));
  try {
    const data = await api('/digest');
    const cards = Object.entries(data.summaries).map(([name, body]) =>
      el('div', { class: 'digest-card' },
        el('h3', { onclick: () => showDetail(name) }, name),
        el('div', { class: 'body' }, body),
      ));
    $main.replaceChildren(...(cards.length ? cards : [el('div', { class: 'muted' }, 'no sessions')]));
  } catch (e) {
    $main.replaceChildren(el('div', { class: 'err' }, e.message));
  }
}

// ---------- Boot ----------
async function render() {
  if (!token) { showGate(); return; }
  showSessions();
}
render();

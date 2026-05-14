// agent-bridge PWA. Vanilla JS, no build step.
// Views: session list / session detail / digest.

const TOKEN_KEY = 'agent-bridge-token';
const POLL_MS = 3000;

const $main = document.getElementById('main');
const $title = document.getElementById('title');
const $back = document.getElementById('back-btn');
const $digestBtn = document.getElementById('digest-btn');
const $refreshBtn = document.getElementById('refresh-btn');
const $screenshotFile = document.getElementById('screenshot-file');
const $toast = document.getElementById('toast');
const $logout = document.getElementById('logout-btn');

// Lucide-style "image" icon — inline SVG so iOS Safari doesn't pick an
// inconsistent emoji rendering. Used by the compose row's upload button.
const IMG_ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/></svg>';

let token = localStorage.getItem(TOKEN_KEY) || '';
let pollTimer = null;
let currentView = null;
// Each view sets this to its own refetch fn so the header refresh button
// always knows what "refresh now" means for the current screen.
let currentRefresh = null;

$back.onclick = () => showSessions();
$digestBtn.onclick = () => showDigest();
$refreshBtn.onclick = async () => {
  if (!currentRefresh) return;
  $refreshBtn.classList.add('spinning');
  $refreshBtn.disabled = true;
  // Guarantee a minimum spin so users see the action even if the fetch
  // returns in ~10ms. Without this it can flash too fast to register.
  const minSpin = new Promise((res) => setTimeout(res, 300));
  try {
    await Promise.all([currentRefresh(), minSpin]);
  } catch (e) {
    // refresh fns surface their own errors; show a toast as a backup signal.
    showToast(`refresh failed: ${e.message || e}`, 'err');
  } finally {
    $refreshBtn.classList.remove('spinning');
    $refreshBtn.disabled = false;
  }
};

// --- Screenshot upload (compose-row button on session detail; paste handler global) ----
$screenshotFile.onchange = async () => {
  const file = $screenshotFile.files && $screenshotFile.files[0];
  if (file) await uploadScreenshot(file);
  $screenshotFile.value = '';  // allow re-selecting the same file
};

// Paste handler: works on iOS 16+ and modern Chrome/Android. Anywhere in
// the app — if the clipboard has an image, swallow the paste and upload.
document.addEventListener('paste', async (e) => {
  if (!token) return;
  const items = (e.clipboardData && e.clipboardData.items) || [];
  for (const item of items) {
    if (item.kind === 'file' && item.type.startsWith('image/')) {
      const file = item.getAsFile();
      if (file) {
        e.preventDefault();
        await uploadScreenshot(file);
        return;
      }
    }
  }
});

async function uploadScreenshot(file) {
  const sizeKb = Math.round(file.size / 1024);
  showToast(`uploading ${file.name || 'image'} (${sizeKb} KB)…`);
  try {
    const form = new FormData();
    form.append('file', file, file.name || 'pasted.png');
    const res = await fetch('/screenshots', {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${token}` },  // no Content-Type — browser sets multipart boundary
      body: form,
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(`${res.status} ${res.statusText}: ${text}`);
    }
    const data = await res.json();
    showToast(`saved: ${data.name} (${Math.round(data.bytes / 1024)} KB)`, 'ok');
  } catch (e) {
    showToast(`upload failed: ${e.message}`, 'err');
  }
}

let _toastTimer = null;
function showToast(msg, kind = '') {
  $toast.textContent = msg;
  $toast.className = 'toast' + (kind ? ' ' + kind : '');
  $toast.style.display = '';
  if (_toastTimer) clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => { $toast.style.display = 'none'; }, 4500);
}
$logout.onclick = () => {
  if (!confirm('Sign out? This forgets the bearer token on this device — you\'ll need to paste it again next time.')) return;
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

// Render a tmux pane capture into per-line elements. Lines composed mostly of
// Unicode box-drawing characters (U+2500–U+257F) get a class that clips them
// at the viewport edge instead of wrapping into a fragmented stack — keeps
// rules / dividers / TUI borders looking like rules. Long content lines still
// wrap at the viewport (see CSS for .tail-line).
const BOX_DRAWING_RE = /[─-╿]/g;
function renderTail($pre, text) {
  const lines = text.split('\n');
  const frag = document.createDocumentFragment();
  for (const line of lines) {
    const div = document.createElement('div');
    div.className = 'tail-line';
    if (line.length > 0) {
      const boxCount = (line.match(BOX_DRAWING_RE) || []).length;
      if (boxCount >= 4 && boxCount / line.length > 0.5) {
        div.classList.add('rule');
      }
    }
    div.textContent = line || ' ';  // nbsp so empty lines keep height
    frag.appendChild(div);
  }
  $pre.replaceChildren(frag);
}

function setNav({ back = false, digest = false, refresh = false, logout = true } = {}) {
  $back.style.display = back ? '' : 'none';
  $digestBtn.style.display = digest ? '' : 'none';
  $refreshBtn.style.display = refresh ? '' : 'none';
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
  setNav({ digest: true, refresh: true });
  currentRefresh = async () => {
    try { renderSessions(await api('/sessions')); }
    catch (e) { $main.replaceChildren(el('div', { class: 'err' }, String(e.message))); }
  };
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
    .map((s) => {
      const details = s.hc_number == null ? [
        el('div', { class: 'meta' },
          `${s.windows} window${s.windows === 1 ? '' : 's'} · ${formatRel(s.activity_unix)}`),
      ] : [
        el('div', { class: 'meta hc-line' },
          `#${s.hc_number} · ${s.hc_harness} · ${s.hc_state} · ${formatRel(s.activity_unix)}`),
        el('div', { class: 'meta path' }, s.hc_directory),
        s.hc_focus ? el('div', { class: 'focus' }, s.hc_focus) : null,
      ];
      return el('div', { class: 'session-card tap-card', onclick: () => showDetail(s.name) },
        el('div', { class: 'session-main' },
        el('div', { class: 'name' },
          el('span', { class: 'dot ' + (s.attached ? 'attached' : '') }),
          s.hc_name || s.name,
        ),
        ...details,
      ),
      el('div', { class: 'muted' }, '›'),
      );
    });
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
  setNav({ back: true, refresh: true });

  const $tail = el('pre', { class: 'tail' }, 'loading…');
  const $textarea = el('textarea', { placeholder: 'message to send (Enter sends; ↵ inserts newline)…' });
  const $sendBtn = el('button', { class: 'primary', onclick: () => send() }, 'Send');
  const $newlineBtn = el('button', {
    class: 'icon-btn',
    title: 'Insert newline at cursor (no send)',
    'aria-label': 'insert newline',
    onclick: () => insertNewline(),
  }, '↵');
  const $picBtn = el('button', {
    class: 'icon-btn',
    title: 'Upload a screenshot or photo from your device',
    'aria-label': 'upload image',
    onclick: () => $screenshotFile.click(),
  });
  $picBtn.innerHTML = IMG_ICON_SVG;
  const $sendRawBtn = el('button', { title: 'Send text without trailing Enter — useful for prefilling an input box', onclick: () => send(false) }, 'No-Enter');
  const $err = el('div', { class: 'err' });
  let tailLoaded = false;

  $textarea.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter') return;
    if (e.shiftKey) return;  // desktop convention preserved
    e.preventDefault();
    send();
  });

  function insertNewline() {
    const start = $textarea.selectionStart ?? $textarea.value.length;
    const end = $textarea.selectionEnd ?? $textarea.value.length;
    const v = $textarea.value;
    $textarea.value = v.slice(0, start) + '\n' + v.slice(end);
    const pos = start + 1;
    $textarea.selectionStart = $textarea.selectionEnd = pos;
    $textarea.focus();
  }

  function key(label, keys, opts = {}) {
    const attrs = { onclick: async () => {
      try { await api(`/sessions/${encodeURIComponent(name)}/key`, { method: 'POST', body: JSON.stringify({ keys }) }); }
      catch (e) { $err.textContent = e.message; }
    } };
    if (opts.title) attrs.title = opts.title;
    return el('button', attrs, label);
  }

  function action(label, path, opts = {}) {
    const attrs = { onclick: async () => {
      try {
        await api(path, { method: 'POST' });
        await refreshTail();
      } catch (e) { $err.textContent = e.message; }
    } };
    if (opts.title) attrs.title = opts.title;
    return el('button', attrs, label);
  }

  async function send(pressEnter = true) {
    if (typeof pressEnter !== 'boolean') pressEnter = true;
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
      // Scroll happens inside the tail (it's overflow-y:auto inside the
      // flex column), not the page.
      const nearBottom = $tail.scrollHeight - $tail.scrollTop - $tail.clientHeight < 80;
      const data = await api(`/sessions/${encodeURIComponent(name)}/tail?lines=300`);
      renderTail($tail, data.text);
      if (!tailLoaded || nearBottom) {
        requestAnimationFrame(() => { $tail.scrollTop = $tail.scrollHeight; });
      }
      tailLoaded = true;
    } catch (e) { $err.textContent = e.message; }
  }

  // Build the keystroke drawer (collapsed by default). Native <details> —
  // tap the summary to toggle. No JS state needed.
  const $drawer = document.createElement('details');
  $drawer.className = 'keys-drawer';
  $drawer.appendChild(el('summary', {}, 'keystrokes & extras'));
  $drawer.appendChild(el('div', { class: 'keys-group-label' }, 'navigate'));
  $drawer.appendChild(el('div', { class: 'keys' },
    key('↑', ['Up']),
    key('↓', ['Down']),
    key('←', ['Left']),
    key('→', ['Right']),
    key('Tab', ['Tab']),
    key('Shift-Tab', ['BTab']),
  ));
  $drawer.appendChild(el('div', { class: 'keys-group-label' }, 'modifier'));
  $drawer.appendChild(el('div', { class: 'keys' },
    key('Esc', ['Escape']),
    key('Enter', ['Enter'], { title: 'Press Enter alone (no text)' }),
    key('Ctrl-C', ['C-c'], { title: 'Send SIGINT / cancel' }),
    key('Ctrl-D', ['C-d'], { title: 'EOF / exit' }),
  ));
  $drawer.appendChild(el('div', { class: 'keys-group-label' }, 'prompt shortcuts'));
  $drawer.appendChild(el('div', { class: 'keys' },
    key('y', ['y', 'Enter'], { title: 'Type y + Enter (confirm)' }),
    key('n', ['n', 'Enter'], { title: 'Type n + Enter (decline)' }),
    key('q', ['q'], { title: 'Common pager/REPL quit key' }),
    key('r', ['r'], { title: 'Common reload/refresh key' }),
    key('s', ['s'], { title: 'Common save/skip key' }),
  ));
  $drawer.appendChild(el('div', { class: 'keys-group-label' }, 'session'));
  $drawer.appendChild(el('div', { class: 'keys' },
    action('Open hc cc', `/sessions/${encodeURIComponent(name)}/hc-command-center`,
           { title: 'tmux new-window: hc command center' }),
    action('Detach clients', `/sessions/${encodeURIComponent(name)}/detach-clients`,
           { title: 'tmux detach-client (frees the session)' }),
  ));
  $drawer.appendChild(el('div', { class: 'keys-group-label' }, 'send variants'));
  $drawer.appendChild(el('div', { class: 'keys' }, $sendRawBtn));

  // Detail view layout: a flex column that fills <main>. The tail grows to
  // available space; everything below stays pinned at the bottom.
  $main.replaceChildren(
    el('div', { class: 'detail-wrap' },
      $tail,
      // Primary compose: textarea + Send + ↵ (newline) + image-upload icon.
      el('div', { class: 'compose' }, $textarea, $sendBtn, $newlineBtn, $picBtn),
      $drawer,
      $err,
    ),
  );

  currentRefresh = refreshTail;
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

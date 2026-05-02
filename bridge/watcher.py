"""Idle-prompt watcher for agents that lack first-class hooks (Codex, Aider, …).

Run periodically by a systemd timer (e.g. every 30 s). For each tmux session:

  1. Capture the last N lines of the active pane.
  2. Hash the capture; compare against the previous snapshot on disk.
  3. If the snapshot hasn't changed for >= IDLE_SECS *and* the last non-blank
     line looks like an interactive prompt, POST a notification to ntfy —
     exactly once per idle period.

Per project policy: no silent fallbacks. Any tmux/network error raises and the
systemd unit will surface it.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from dataclasses import dataclass

import httpx

from . import tmux
from .config import NTFY_TOKEN, NTFY_URL, SNAPSHOT_DIR

IDLE_SECS = int(os.environ.get("AGENT_BRIDGE_IDLE_SECS", "120"))
CAPTURE_LINES = int(os.environ.get("AGENT_BRIDGE_CAPTURE_LINES", "60"))

# Heuristic: last non-blank line of the pane looks like an interactive prompt.
# Tuned for Codex, Aider, and generic shells. Claude Code uses its own
# Notification hook so we deliberately don't try to detect its idle state here.
PROMPT_RE = re.compile(
    os.environ.get(
        "AGENT_BRIDGE_PROMPT_RE",
        r"(?:^|[\s\]])(?:>|❯|aider>|\$|#)\s*$",
    )
)


@dataclass
class SessionState:
    hash: str
    first_seen: float
    notified: bool

    def to_json(self) -> str:
        return json.dumps(self.__dict__)

    @classmethod
    def from_json(cls, raw: str) -> "SessionState":
        return cls(**json.loads(raw))


def _state_path(session_name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", session_name)
    return os.path.join(SNAPSHOT_DIR, f"{safe}.json")


def _load_state(path: str) -> SessionState | None:
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return SessionState.from_json(f.read())


def _save_state(path: str, state: SessionState) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(state.to_json())
    os.replace(tmp, path)


def _last_nonblank_line(text: str) -> str:
    for line in reversed(text.splitlines()):
        if line.strip():
            return line
    return ""


def _post_ntfy(title: str, body: str) -> None:
    headers = {"Title": title, "Tags": "hourglass_flowing_sand", "Priority": "default"}
    if NTFY_TOKEN:
        headers["Authorization"] = f"Bearer {NTFY_TOKEN}"
    resp = httpx.post(NTFY_URL, content=body.encode("utf-8"), headers=headers, timeout=10.0)
    resp.raise_for_status()


def check_session(session_name: str, *, now: float | None = None) -> bool:
    """Returns True if a notification was sent for this session."""
    now = now or time.time()
    pane = tmux.capture_pane(session_name, lines=CAPTURE_LINES)
    digest = hashlib.sha256(pane.encode("utf-8")).hexdigest()
    path = _state_path(session_name)
    prev = _load_state(path)

    if prev is None or prev.hash != digest:
        _save_state(path, SessionState(hash=digest, first_seen=now, notified=False))
        return False

    # Same content as last tick.
    if prev.notified:
        return False
    if now - prev.first_seen < IDLE_SECS:
        return False

    last = _last_nonblank_line(pane)
    if not PROMPT_RE.search(last):
        return False

    _post_ntfy(
        title=f"agent waiting: {session_name}",
        body=f"idle ≥ {IDLE_SECS}s at:\n{last[-200:]}",
    )
    _save_state(path, SessionState(hash=digest, first_seen=prev.first_seen, notified=True))
    return True


def run_once() -> int:
    os.makedirs(SNAPSHOT_DIR, exist_ok=True)
    sent = 0
    for s in tmux.list_sessions():
        if check_session(s.name):
            sent += 1
    return sent


def main() -> int:
    sent = run_once()
    if sent:
        print(f"watcher: sent {sent} notification(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

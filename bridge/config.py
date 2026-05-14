"""Bridge configuration. All values fail loudly if misconfigured."""
from __future__ import annotations

import os
from pathlib import Path


def _xdg_config_home() -> Path:
    raw = os.environ.get("XDG_CONFIG_HOME")
    if raw:
        return Path(raw)
    return Path.home() / ".config"


CONFIG_DIR = _xdg_config_home() / "agent-bridge"
TOKEN_PATH = CONFIG_DIR / "token"
SNAPSHOT_DIR = Path(os.environ.get("AGENT_BRIDGE_SNAPSHOT_DIR", "/var/tmp/agent-bridge/snapshots"))

# ntfy endpoint that the bridge itself posts to (digest, watcher).
# Bridge runs on the same box as ntfy, so default to loopback.
NTFY_URL = os.environ.get("AGENT_BRIDGE_NTFY_URL", "http://127.0.0.1:8080/agents")
# Optional bearer token for ntfy (recommended; required if NTFY_AUTH_DEFAULT_ACCESS=deny-all).
NTFY_TOKEN = os.environ.get("AGENT_BRIDGE_NTFY_TOKEN", "")

# Systemd user services do not necessarily inherit interactive shell PATH setup
# such as nvm. Set this to `command -v claude` if claude is not globally visible.
CLAUDE_BIN = os.environ.get("AGENT_BRIDGE_CLAUDE_BIN", "claude")

# TUIs such as Codex can miss an immediate Enter after rapid literal input.
SEND_ENTER_DELAY_SECS = float(os.environ.get("AGENT_BRIDGE_SEND_ENTER_DELAY_SECS", "0.08"))


def load_token() -> str:
    if not TOKEN_PATH.exists():
        raise RuntimeError(
            f"missing auth token at {TOKEN_PATH} — create it with:\n"
            f"  mkdir -p {CONFIG_DIR} && head -c 32 /dev/urandom | base64 > {TOKEN_PATH} && chmod 600 {TOKEN_PATH}"
        )
    token = TOKEN_PATH.read_text().strip()
    if not token:
        raise RuntimeError(f"auth token at {TOKEN_PATH} is empty")
    return token

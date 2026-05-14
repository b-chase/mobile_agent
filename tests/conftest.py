"""Shared pytest config: ensure the bridge package can import without a real
auth token by writing a temp one before the auth module loads."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

# Provide a stub token before any `bridge.auth` import.
_STUB_DIR = Path(os.environ.setdefault("XDG_CONFIG_HOME", "/tmp/agent-bridge-test")) / "agent-bridge"
_STUB_DIR.mkdir(parents=True, exist_ok=True)
_TOKEN_FILE = _STUB_DIR / "token"
if not _TOKEN_FILE.exists():
    _TOKEN_FILE.write_text(secrets.token_urlsafe(32))

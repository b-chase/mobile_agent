"""Read optional Hero Code session metadata."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class HeroCodeSession:
    number: int
    name: str
    harness: str
    directory: str
    tmux_session: str
    focus: str


def state_path() -> Path:
    override = os.environ.get("HC_STATE_HOME")
    if override:
        return Path(override).expanduser() / "sessions.json"
    base = os.environ.get("XDG_STATE_HOME")
    if base:
        return Path(base).expanduser() / "hero_code" / "sessions.json"
    return Path.home() / ".local" / "state" / "hero_code" / "sessions.json"


def session_index() -> dict[str, HeroCodeSession]:
    path = state_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    index: dict[str, HeroCodeSession] = {}
    for raw in data.get("sessions", []):
        session = _parse_session(raw)
        if session is not None:
            index[session.tmux_session] = session
    return index


def _parse_session(raw: Any) -> HeroCodeSession | None:
    if not isinstance(raw, dict):
        return None
    try:
        return HeroCodeSession(
            number=int(raw["number"]),
            name=str(raw["name"]),
            harness=str(raw["harness"]),
            directory=str(raw["directory"]),
            tmux_session=str(raw["tmux_session"]),
            focus=str(raw.get("status", "")),
        )
    except (KeyError, TypeError, ValueError):
        return None

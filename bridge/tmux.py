"""Thin tmux wrapper. All errors propagate — no silent fallbacks."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass


class TmuxError(RuntimeError):
    pass


def _run(args: list[str], *, input_: str | None = None) -> str:
    proc = subprocess.run(
        ["tmux", *args],
        input=input_,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise TmuxError(f"tmux {' '.join(args)} failed ({proc.returncode}): {proc.stderr.strip()}")
    return proc.stdout


@dataclass(frozen=True)
class Session:
    name: str
    attached: bool
    activity_unix: int
    windows: int


def list_sessions() -> list[Session]:
    try:
        out = _run([
            "list-sessions",
            "-F",
            "#{session_name}\t#{session_attached}\t#{session_activity}\t#{session_windows}",
        ])
    except TmuxError as e:
        msg = str(e).lower()
        # Different tmux versions phrase "the server isn't running" differently.
        if "no server running" in msg or "error connecting" in msg or "no such file" in msg:
            return []
        raise
    sessions: list[Session] = []
    for line in out.strip().splitlines():
        name, attached, activity, windows = line.split("\t")
        sessions.append(Session(
            name=name,
            attached=attached != "0",
            activity_unix=int(activity),
            windows=int(windows),
        ))
    return sessions


def session_exists(name: str) -> bool:
    try:
        _run(["has-session", "-t", f"={name}"])
        return True
    except TmuxError:
        return False


def capture_pane(target: str, lines: int = 200) -> str:
    if lines <= 0:
        raise ValueError("lines must be positive")
    return _run(["capture-pane", "-t", target, "-p", "-S", f"-{lines}"])


def send_text(target: str, text: str, press_enter: bool = True) -> None:
    # `-l` = literal: do not interpret keynames in `text`.
    _run(["send-keys", "-t", target, "-l", "--", text])
    if press_enter:
        _run(["send-keys", "-t", target, "Enter"])


def send_keys(target: str, keys: list[str]) -> None:
    if not keys:
        raise ValueError("keys list must be non-empty")
    _run(["send-keys", "-t", target, *keys])

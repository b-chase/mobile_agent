"""Thin tmux wrapper. All errors propagate — no silent fallbacks."""
from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass

from .config import SEND_ENTER_DELAY_SECS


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


def _session_target(name: str) -> str:
    return f"={name}"


def _pane_target(name: str) -> str:
    return name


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
        _run(["has-session", "-t", _session_target(name)])
        return True
    except TmuxError:
        return False


def capture_pane(session_name: str, lines: int = 200) -> str:
    if lines <= 0:
        raise ValueError("lines must be positive")
    return _run([
        "capture-pane",
        "-t",
        _pane_target(session_name),
        "-p",
        "-S",
        f"-{lines}",
    ])


def send_text(session_name: str, text: str, press_enter: bool = True) -> None:
    # `-l` = literal: do not interpret keynames in `text`.
    target = _pane_target(session_name)
    _run(["send-keys", "-t", target, "-l", "--", text])
    if press_enter:
        if SEND_ENTER_DELAY_SECS > 0:
            time.sleep(SEND_ENTER_DELAY_SECS)
        _run(["send-keys", "-t", target, "Enter"])


def send_keys(session_name: str, keys: list[str]) -> None:
    if not keys:
        raise ValueError("keys list must be non-empty")
    # `--` separates user-supplied keys from tmux's own option parsing.
    # Without it, a key like "-X" would be parsed as a `send-keys` flag and
    # could invoke copy-mode commands (e.g. `copy-pipe`) that execute
    # arbitrary shell — privilege escalation past the documented "token
    # holder can type into a pane" threat model. `send_text` already uses
    # this guard on the literal-text path.
    _run(["send-keys", "-t", _pane_target(session_name), "--", *keys])


def open_hc_command_center(session_name: str) -> None:
    _run([
        "new-window",
        "-t",
        _pane_target(session_name),
        "-n",
        "hc-command-center",
        "hc cc",
    ])


def detach_clients(session_name: str) -> None:
    try:
        _run(["detach-client", "-s", _pane_target(session_name)])
    except TmuxError as e:
        if "no clients" in str(e).lower():
            return
        raise

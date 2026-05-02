"""Per-session activity summarizer. Uses `claude -p` headless."""
from __future__ import annotations

import subprocess

from . import tmux

SUMMARY_PROMPT = (
    "Summarize what this terminal session has been doing in 3 short bullets. "
    "Focus on actions taken and current state. If the agent appears idle or "
    "waiting for input, say so explicitly. Do not add commentary."
)


class SummarizerError(RuntimeError):
    pass


def summarize_session(session_name: str, lines: int = 400) -> str:
    pane = tmux.capture_pane(session_name, lines=lines)
    proc = subprocess.run(
        ["claude", "-p", "--output-format", "text", SUMMARY_PROMPT],
        input=pane,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    if proc.returncode != 0:
        raise SummarizerError(
            f"claude headless summarizer failed ({proc.returncode}): {proc.stderr.strip()}"
        )
    return proc.stdout.strip()


def digest_all() -> dict[str, str]:
    return {s.name: summarize_session(s.name) for s in tmux.list_sessions()}

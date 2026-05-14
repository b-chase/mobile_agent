"""Per-session activity summarizer. Uses `claude -p` headless."""
from __future__ import annotations

import subprocess
import sys

from . import tmux
from .config import CLAUDE_BIN
from .notify import post_ntfy

SUMMARY_PROMPT = (
    "Summarize what this terminal session has been doing in 3 short bullets. "
    "Focus on actions taken and current state. If the agent appears idle or "
    "waiting for input, say so explicitly. Do not add commentary."
)


class SummarizerError(RuntimeError):
    pass


def summarize_session(session_name: str, lines: int = 400) -> str:
    pane = tmux.capture_pane(session_name, lines=lines)
    try:
        proc = subprocess.run(
            [CLAUDE_BIN, "-p", "--output-format", "text", SUMMARY_PROMPT],
            input=pane,
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
    except FileNotFoundError as exc:
        raise SummarizerError(
            f"claude executable not found: {CLAUDE_BIN!r}; set AGENT_BRIDGE_CLAUDE_BIN "
            "to the absolute path from `command -v claude`"
        ) from exc
    if proc.returncode != 0:
        raise SummarizerError(
            f"claude headless summarizer failed ({proc.returncode}): {proc.stderr.strip()}"
        )
    return proc.stdout.strip()


def digest_all() -> dict[str, str]:
    summaries: dict[str, str] = {}
    for session in tmux.list_sessions():
        try:
            summaries[session.name] = summarize_session(session.name)
        except SummarizerError as exc:
            summaries[session.name] = f"digest unavailable: {exc}"
    return summaries


def format_digest(summaries: dict[str, str]) -> str:
    if not summaries:
        return "(no sessions)"
    return "\n\n".join(f"=== {name} ===\n{summary}" for name, summary in summaries.items())


def send_digest() -> None:
    post_ntfy(
        title="agents-hourly-digest",
        body=format_digest(digest_all()),
        tags="bar_chart",
        priority="low",
    )


def main() -> int:
    send_digest()
    print("digest: sent notification")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# Roadmap

Living doc. Each item has a short rationale and a rough size (S/M/L/XL).
Mark items done by deleting them, not editing this list — git history is
the log. New ideas append at the bottom of the relevant section.

## Mobile UX (PWA)

- **ANSI color rendering** *(M)* — capture panes with tmux escape sequences
  preserved and render common ANSI SGR styles in the PWA. Start with colors,
  bold, dim, reset. Do not treat this as full terminal emulation; cursor
  movement and alternate-screen behavior need a different approach.
- **Smarter live tail** *(S)* — refresh faster immediately after sends/keys,
  then settle back to the normal polling interval. Preserve scroll position
  when the user scrolls up, auto-scroll only when already near the bottom.
- **Terminal mode** *(XL)* — optional high-fidelity mode using a browser
  terminal emulator (xterm.js) plus a websocket backend. Implementation
  paths: tmux control mode or a dedicated PTY bridge. Must handle raw key
  capture, resize, ANSI/cursor state, reconnects, websocket auth.
- **Tail wrap toggle** *(S)* — header chip on session-detail to switch
  between wrap (default, mobile-friendly) and scroll (current behavior of
  rule lines: clip at viewport). Persist to localStorage. Useful if a TUI
  is so wide that wrapping mangles its content.
- **Web Share Target for screenshots** *(M)* — register a service worker
  + `share_target` in the PWA manifest so the system share sheet routes
  iOS/Android screenshots straight into the bridge upload endpoint. Slick
  UX but introduces a service worker we'd then own forever.

## Bridge — known bugs / debt

Found during a 2026-05-05 codebase audit; not blocking but worth fixing
the next time the area is touched.

- **`bridge/hero_code.py`** — silent JSON swallowing. Returns `{}` on
  `OSError`/`JSONDecodeError`; returns `None` on malformed entries.
  Violates "fail noisily." Either log + raise, or expose the parse error
  in the session card.
- **`bridge/digest.py`** — embeds `SummarizerError` text as the summary
  itself. Hourly digest pushes can quietly carry failure messages instead
  of paging. Should bubble to ntfy with `tags=warning`.
- **`bridge/static/app.js`** session-list polling — catches errors and
  silently keeps the last view. Stale list looks identical to a healthy
  one. Add a small "(stale)" indicator on consecutive failures.
- **tmux targeting inconsistency** *(`bridge/tmux.py`)* — `has-session`
  uses exact-match (`={name}`) but `send-keys` / `capture-pane` /
  `new-window` / `detach-client` use the bare name, so a session named
  `foo:1` resolves to session `foo`, window `1`. Either use exact-match
  everywhere or validate `name` at the API boundary.
- **Watcher prompt regex false positives** *(`bridge/watcher.py`)* —
  `(?:^|[\s\]])(?:>|❯|aider>|\$|#)\s*$` matches git log output ending in
  `>`, markdown blockquotes, lines ending in `#`/`$`. Combined with a
  hash-stable pane (`git log` paged), fires spurious idle pings.
- **`/digest` blocks the FastAPI thread** — runs `claude -p` synchronously
  per session inside the request handler. With many sessions the request
  blocks for minutes. Move to a background task + cached results, or
  return 202 with a job id.
- **`/healthz` is a lie** — always returns 200, doesn't probe tmux or
  ntfy reachability. Either probe or rename to `/ping`.

## Setup hardening

- **Guided ntfy bootstrap** *(S)* — doctor check that verifies
  `~/.config/agent-bridge/env`, `AGENT_BRIDGE_NTFY_TOKEN`, ntfy auth, a
  test push. Helpful first-run experience for someone cloning the repo.
- **Digest doctor** *(S)* — validate `AGENT_BRIDGE_CLAUDE_BIN`, run one
  headless summary against a small sample, report actionable errors
  before the hourly timer fails.
- **Docker group detection** *(S)* — detect when the current login shell
  has not picked up new `docker` group membership; print a clear "log
  out and back in or `newgrp docker`" message instead of a permission
  error.
- **Least-privilege ntfy publish user** *(S)* — currently the bridge
  publishes via the `admin` token, which can read everything. Mint a
  non-admin `bridge` user with rw-only on `agents`, swap the env file
  to use that token. Limits blast radius if the env file leaks. Not
  worth doing on a single-user tailnet but cheap before any external
  sharing.

## Activity surface (eventual)

- **Runs / activity view** *(L)* — read-only view for long-running
  background jobs (eval / bench progress). Endpoints: `GET /runs`,
  `GET /runs/{id}/events`, `GET /runs/{id}/logs/stream`, `GET /events`.
  Show round/case, score, token usage, elapsed time, last heartbeat,
  recent errors.
- **Unified activity bus** *(M)* — single event envelope
  `{id, timestamp, type, run_id, scope, data}` covering tmux sessions,
  eval progress, subprocess status. SSE for live, JSONL for replay.
- **Richer session metadata** *(S)* — first prompt/summary, turn count,
  model/provider when known, last activity, source project — all in the
  session card. Keep tmux as the universal control plane; don't let the
  bridge become coupled to one agent CLI.

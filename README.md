# mobile_agent — bridge to long-running agents from your phone

**Status:** personal tool; public for reference and discussion. Not actively
maintained as a product, but the code is intended to be readable, runnable, and
borrowable.

Long-running coding agents (`claude`, `codex`, `aider`, etc.) live well in
tmux on a home box. What they lack is a way for you to check in on them
from a phone — see what they're up to, answer a permission prompt, nudge
them along. `mobile_agent` is a thin FastAPI bridge plus a no-build PWA
that gives you that, over a private Tailscale network, with push
notifications via self-hosted ntfy. No third party sees your prompts or
code.

## Architecture

```
┌──── Phone (Tailscale client) ─────┐
│  ntfy app  → push                 │
│  Browser   → PWA (chat/tail/send) │
│  Blink/Termux → ssh+tmux attach   │
└─────────────┬─────────────────────┘
              │ WireGuard (Tailscale)
┌─────────────┴─────────────────────┐
│ Home box                          │
│  • tailscaled + tailscale serve   │
│  • tmux: one session per project  │
│  • bridge/ FastAPI service :8787  │
│  • ntfy in Docker        :8080    │
│  • Claude hooks → curl ntfy       │
│  • watcher.timer (Codex/Aider)    │
│  • digest.timer (hourly summary)  │
└───────────────────────────────────┘
```

## One-time setup on the box

### 1. Tailscale

```bash
# install per https://tailscale.com/download/linux
sudo tailscale up
sudo tailscale set --ssh                       # so you can ssh in from the phone
# enable MagicDNS in the admin console; your box is now <hostname>.<tailnet>.ts.net
```

### 2. Python deps + token

```bash
cd ~/projects/mobile_agent
python3 -m venv .venv
.venv/bin/pip install -e .

mkdir -p ~/.config/agent-bridge
head -c 32 /dev/urandom | base64 > ~/.config/agent-bridge/token
chmod 600 ~/.config/agent-bridge/token
```

### 3. ntfy

```bash
cd deploy
docker compose up -d
# follow deploy/ntfy-bootstrap.md to create the admin user, mint a token, and
# put NTFY_TOKEN into ~/.config/agent-bridge/env
```

### 4. systemd units

See [`systemd/install.md`](systemd/install.md). TL;DR: `loginctl enable-linger`, link the unit files, `daemon-reload`, enable+start.

### 5. Tailscale Serve (TLS on the tailnet)

```bash
# Bridge on /  ; ntfy on /ntfy/. Tailscale handles HTTPS certs automatically.
sudo tailscale serve --bg --https=443 --set-path=/      http://127.0.0.1:8787
sudo tailscale serve --bg --https=443 --set-path=/ntfy  http://127.0.0.1:8080
sudo tailscale serve status   # confirm: serve only, no funnel
```

Phone can now reach `https://<your-host>.<your-tailnet>.ts.net/` (PWA) and
`https://<your-host>.<your-tailnet>.ts.net/ntfy/agents` (push topic).

### 6. Claude Code hooks

Merge [`docs/claude-hooks.json`](docs/claude-hooks.json) into `~/.claude/settings.json`. Make sure the env file has the ntfy URL/token:

```bash
cat >> ~/.config/agent-bridge/env <<EOF
AGENT_BRIDGE_NTFY_URL=http://127.0.0.1:8080/agents
AGENT_BRIDGE_NTFY_TOKEN=tk_xxx_from_ntfy_token_add
# If `claude` is installed via nvm, systemd may need the absolute path:
# AGENT_BRIDGE_CLAUDE_BIN=$(command -v claude)
EOF
```

Hooks run from Claude Code's process, so they need the env vars exported in the shell that launches `claude` — either source the env file from your `~/.bashrc` / `~/.zshrc` or wrap `claude` in a script. The same `~/.config/agent-bridge/env` file is consumed by all three systemd units (see [`systemd/install.md`](systemd/install.md)) — single source of truth.

## Daily use

### Start an agent under tmux

```bash
~/projects/mobile_agent/bin/agent-start my-project claude
~/projects/mobile_agent/bin/agent-start other-project codex
tmux ls                       # see what's running
tmux attach -t my-project     # local attach
```

### From the phone

- **Chat / tail / send**: Open `https://<your-host>.<your-tailnet>.ts.net/` in Safari/Chrome. Paste your bearer token (one time; stored in localStorage). Tap a session → see the live tail, type a message, tap send. Use the key buttons (Esc, Ctrl-C, ↑, y, n, …) for TUI prompts. Add to home screen for app-like UX.
- **Push**: Install the [ntfy](https://ntfy.sh/) app, set Default Server to `https://<your-host>.<your-tailnet>.ts.net/ntfy`, sign in, subscribe to topic `agents`. You'll get pinged when Claude needs input or finishes a turn, and when a non-Claude agent has been idle at a prompt for >2 min.
- **Hourly digest**: Push notification each hour 08:00–23:00 with a 3-bullet summary per session (uses `claude -p` headless on the box).
- **Screenshots**: Tap the image icon next to the compose box to upload a screenshot (or paste one — works on iOS 16+ and recent Chrome). Files land under `screenshots/` on the box.
- **Terminal escape hatch**:
  - **iOS — Blink Shell**: Add a host (`~`) named `box` with the tailnet hostname, paste your SSH key. `mosh box` then `tmux attach -t my-project`.
  - **Android — Termux**: `pkg install openssh tmux`, then install the Tailscale Android app, sign in, then `ssh box.<your-tailnet>.ts.net` and `tmux attach`.

## API

All endpoints (except `/healthz`) require `Authorization: Bearer <token>`.

| Method | Path                          | Body / params                          | Returns                                |
| ------ | ----------------------------- | -------------------------------------- | -------------------------------------- |
| GET    | `/healthz`                    | —                                      | `{"status":"ok"}`                      |
| GET    | `/sessions`                   | —                                      | `[{name, attached, activity_unix, windows, hc_*?}]` (hc_* populated when [hero_code](#hero_code) is installed) |
| GET    | `/sessions/{name}/tail`       | `?lines=200` (1–5000)                  | `{session, text, lines}`               |
| POST   | `/sessions/{name}/send`       | `{text, press_enter?:true}`            | 204                                    |
| POST   | `/sessions/{name}/key`        | `{keys:["Escape","C-c","Up",…]}`       | 204                                    |
| GET    | `/digest`                     | —                                      | `{summaries:{name:"…"}}`               |
| POST   | `/screenshots`                | `multipart/form-data; file=…`          | 201 `{name, bytes}`                    |
| GET    | `/screenshots`                | —                                      | `[{name, bytes, mtime_unix}]`          |

## Verification (end-to-end)

1. Phone on cellular only, browse `https://<your-host>.<your-tailnet>.ts.net/` → PWA loads, paste token, sessions list shows.
2. From the phone, send a message to a tmux session → watch it appear and the agent respond on the box.
3. Trigger a Claude permission prompt → push lands on phone within seconds.
4. Stop the bridge: `systemctl --user stop bridge.service` → API returns connection refused (loud failure, no fallback).
5. SSH from Blink/Termux over Tailscale → `tmux attach -t my-project`.
6. Wait an hour with an agent running → digest push arrives.

## Layout

```
bin/agent-start            # tmux session wrapper
bridge/
  app.py                   # FastAPI service
  auth.py                  # bearer-token dependency
  tmux.py                  # subprocess wrappers around tmux CLI
  digest.py                # claude -p headless summarizer
  watcher.py               # idle-prompt detector for non-Claude agents
  config.py                # token/env loading (loud failure on missing token)
  notify.py                # ntfy publish helper
  hero_code.py             # optional hero_code session metadata enrichment
  static/                  # PWA (no build step)
deploy/
  docker-compose.yml       # ntfy
  ntfy-bootstrap.md
systemd/
  bridge.service           # uvicorn under systemd --user
  watcher.{service,timer}  # 30s tick
  digest.{service,timer}   # hourly waking-hours summary
  install.md
docs/
  claude-hooks.json        # merge into ~/.claude/settings.json
  roadmap.md               # follow-up improvements and known setup hardening
tests/                     # pytest, run from .venv
```

## Design notes

- **tmux is the universal control plane.** Every agent (Claude, Codex, Aider, plain shell) speaks `send-keys` and `capture-pane`. The bridge stays agent-agnostic.
- **No silent fallbacks.** The bridge fails loudly on every error path (missing token, tmux server down, missing session, ntfy 5xx) so bugs don't hide.
- **Two factors of auth on the API**: Tailscale ACL (network) + bearer token (application). Both are required.
- **No third party in the data path.** Tailscale is an E2E WireGuard mesh; ntfy and the bridge are self-hosted and bound to loopback, fronted by Tailscale Serve.

See [`docs/roadmap.md`](docs/roadmap.md) for planned interaction-fidelity and setup-hardening work.

## Optional integrations

### `hero_code`

If you also run [`hero_code`](https://github.com/b-chase/hero_code) — a sibling
tool that spawns named tmux agent sessions and tracks them in
`~/.local/state/hero_code/sessions.json` — the bridge will pick up the state
file automatically and enrich the `/sessions` response with extra fields:
`hc_number`, `hc_name`, `hc_harness`, `hc_state`, `hc_directory`, `hc_focus`.
The PWA's session cards render these when present (so an `hc`-launched session
shows e.g. `#3 · claude · running · /home/you/projects/foo` instead of just
the bare tmux session name).

The session detail view also offers an **Open hc cc** button (under the
keystrokes drawer) that opens hero_code's command center in a new tmux
window. If `hc` isn't on the bridge service's PATH the new window will show
`hc: command not found` — no bridge-side error, just an unhelpful window.

No setup needed on the bridge side. Either install hero_code or ignore the
integration entirely; the `hc_*` fields simply stay null when absent.

## License

MIT. See [`LICENSE`](LICENSE).

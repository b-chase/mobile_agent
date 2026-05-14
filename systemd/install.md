# Installing the systemd --user units

```bash
# 1. one-time: keep user services alive after logout
loginctl enable-linger "$USER"

# 2. link the units (don't copy — keeps them tracked by this repo)
mkdir -p ~/.config/systemd/user
ln -sf "$PWD"/systemd/bridge.service  ~/.config/systemd/user/
ln -sf "$PWD"/systemd/watcher.service ~/.config/systemd/user/
ln -sf "$PWD"/systemd/watcher.timer   ~/.config/systemd/user/
ln -sf "$PWD"/systemd/digest.service  ~/.config/systemd/user/
ln -sf "$PWD"/systemd/digest.timer    ~/.config/systemd/user/

# 3. environment file (required for ntfy auth with the bundled deny-all config)
mkdir -p ~/.config/agent-bridge
cat > ~/.config/agent-bridge/env <<'EOF'
AGENT_BRIDGE_NTFY_URL=http://127.0.0.1:8080/agents
AGENT_BRIDGE_NTFY_TOKEN=tk_xxx_from_ntfy_token_add
# Needed when claude is installed by nvm or another shell-only PATH setup:
# AGENT_BRIDGE_CLAUDE_BIN=/home/you/.nvm/versions/node/vX.Y.Z/bin/claude
# AGENT_BRIDGE_IDLE_SECS=120
EOF

# 4. start things
systemctl --user daemon-reload
systemctl --user enable --now bridge.service
systemctl --user enable --now watcher.timer
systemctl --user enable --now digest.timer

# 5. check
systemctl --user status bridge.service
journalctl --user -u bridge.service -f
```

To uninstall: `systemctl --user disable --now bridge.service watcher.timer digest.timer && rm ~/.config/systemd/user/{bridge,watcher,digest}.{service,timer}`.

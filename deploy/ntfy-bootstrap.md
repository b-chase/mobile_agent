# ntfy bootstrap

After `docker compose up -d`, create a user and grant access to the `agents` topic.
We deny-all by default so a misconfigured port forward can't be abused by a third party.

```bash
cd deploy
docker compose exec ntfy ntfy user add --role=admin admin
# (prompts for password — store it in your password manager)

# Create a write-only token for hooks/watcher (used in NTFY_TOKEN env var):
docker compose exec ntfy ntfy token add admin
# Copy the printed token. Use it as the bearer for POSTs from the bridge/hooks.

# Allow the admin user to publish/subscribe on the agents topic:
docker compose exec ntfy ntfy access admin agents rw
```

On the phone: install the **ntfy** app (Play / App Store), Settings → Default server →
`https://<box>.<tailnet>.ts.net/ntfy`, sign in as `admin`, then **Subscribe** to topic `agents`.

Smoke test from the phone's browser (must be on Tailscale):

```bash
curl -u admin:PASSWORD -d "hello from box" \
  https://<box>.<tailnet>.ts.net/ntfy/agents
```

# ntfy bootstrap

After `docker compose up -d`, create a user and grant access to the `agents` topic.
We deny-all by default so a misconfigured port forward can't be abused by a third party.

```bash
cd deploy
docker compose exec ntfy ntfy user add --role=admin admin
# (prompts for password — store it in your password manager)

# Create a token for hooks/watcher (used in NTFY_TOKEN env var):
docker compose exec ntfy ntfy token add admin
# Copy the printed token. Use it as the bearer for POSTs from the bridge/hooks.

# Admin users get implicit rw on every topic, so no per-topic ACLs needed.
# (If you mint a non-admin `bridge` user instead, grant it explicitly:)
#   docker compose exec ntfy ntfy access bridge agents rw
```

On the phone: install the **ntfy** app (Play / App Store), Settings → Default server →
`https://<your-host>.<your-tailnet>.ts.net/ntfy`, sign in as `admin`, then **Subscribe** to topic
`agents`.

Smoke test from the phone's browser (must be on Tailscale):

```bash
curl -u admin:PASSWORD -d "hello from box" \
  https://<your-host>.<your-tailnet>.ts.net/ntfy/agents
```

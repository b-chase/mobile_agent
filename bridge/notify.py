"""ntfy notification helper."""
from __future__ import annotations

import httpx

from .config import NTFY_TOKEN, NTFY_URL


def post_ntfy(
    *,
    title: str,
    body: str,
    tags: str,
    priority: str = "default",
    url: str | None = None,
) -> None:
    headers = {"Title": title, "Tags": tags, "Priority": priority}
    if NTFY_TOKEN:
        headers["Authorization"] = f"Bearer {NTFY_TOKEN}"
    resp = httpx.post(
        url or NTFY_URL,
        content=body.encode("utf-8"),
        headers=headers,
        timeout=10.0,
    )
    resp.raise_for_status()

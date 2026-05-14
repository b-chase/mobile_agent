"""Bearer-token auth dependency. Shared by all routers."""
from __future__ import annotations

import hmac

from fastapi import HTTPException, Request, status

from .config import load_token

TOKEN = load_token()  # raises at import time if missing — loud failure on boot.


def require_token(request: Request) -> None:
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    presented = auth.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(presented, TOKEN):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "invalid token")

"""FastAPI bridge: HTTP API over tmux + per-session digest.

Auth: single bearer token read from ~/.config/agent-bridge/token. Combined with
Tailscale-only network exposure, this is the second factor.
"""
from __future__ import annotations

import hmac
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import digest, tmux
from .config import load_token

TOKEN = load_token()  # raises at import time if missing — loud failure on boot.

app = FastAPI(title="agent-bridge", version="0.1.0")


def require_token(request: Request) -> None:
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    presented = auth.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(presented, TOKEN):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "invalid token")


class SessionOut(BaseModel):
    name: str
    attached: bool
    activity_unix: int
    windows: int


class TailOut(BaseModel):
    session: str
    text: str
    lines: int


class SendIn(BaseModel):
    text: str = Field(min_length=1)
    press_enter: bool = True


class KeysIn(BaseModel):
    keys: list[str] = Field(min_length=1)


class DigestOut(BaseModel):
    summaries: dict[str, str]


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/sessions", response_model=list[SessionOut], dependencies=[Depends(require_token)])
def get_sessions() -> list[SessionOut]:
    return [SessionOut(**s.__dict__) for s in tmux.list_sessions()]


@app.get(
    "/sessions/{name}/tail",
    response_model=TailOut,
    dependencies=[Depends(require_token)],
)
def get_tail(name: str, lines: int = 200) -> TailOut:
    if lines < 1 or lines > 5000:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "lines must be in [1, 5000]")
    if not tmux.session_exists(name):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no such session: {name}")
    text = tmux.capture_pane(name, lines=lines)
    return TailOut(session=name, text=text, lines=lines)


@app.post(
    "/sessions/{name}/send",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_token)],
)
def post_send(name: str, body: SendIn) -> None:
    if not tmux.session_exists(name):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no such session: {name}")
    tmux.send_text(name, body.text, press_enter=body.press_enter)


@app.post(
    "/sessions/{name}/key",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_token)],
)
def post_keys(name: str, body: KeysIn) -> None:
    if not tmux.session_exists(name):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no such session: {name}")
    tmux.send_keys(name, body.keys)


@app.get("/digest", response_model=DigestOut, dependencies=[Depends(require_token)])
def get_digest() -> DigestOut:
    return DigestOut(summaries=digest.digest_all())


# --- Static PWA ---------------------------------------------------------------
STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.is_dir():
    app.mount("/ui", StaticFiles(directory=STATIC_DIR, html=True), name="ui")

    @app.get("/")
    def root() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

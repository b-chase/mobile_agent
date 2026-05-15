"""FastAPI bridge: HTTP API over tmux + per-session digest.

Auth: single bearer token read from ~/.config/agent-bridge/token. Combined with
Tailscale-only network exposure, this is the second factor.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import digest, hero_code, tmux
from .auth import require_token

# Screenshots uploaded from the phone land here. Gitignored. No retention —
# user prunes manually. See POST /screenshots below.
SCREENSHOTS_DIR = Path(__file__).resolve().parent.parent / "screenshots"
# Conservative cap to avoid DoSing the box by pasting a huge image.
SCREENSHOT_MAX_BYTES = 10 * 1024 * 1024  # 10 MB
# Phone screenshots are PNG (iOS) or PNG/WebP (Android). Allow common image
# types but reject anything else loudly.
SCREENSHOT_ALLOWED_TYPES = frozenset({
    "image/png", "image/jpeg", "image/webp", "image/heic", "image/heif", "image/gif",
})

# Disable the default `/docs`, `/redoc`, and `/openapi.json` surfaces. The
# bridge has exactly one client (the bundled PWA), so a public schema
# endpoint serves nobody except a casual prober. The README + this source
# file are the API reference. Setting these to None contracts the
# documented "all endpoints except /healthz require auth" invariant.
app = FastAPI(
    title="agent-bridge",
    version="0.1.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


class SessionOut(BaseModel):
    name: str
    attached: bool
    activity_unix: int
    windows: int
    hc_number: int | None = None
    hc_name: str | None = None
    hc_harness: str | None = None
    hc_state: str | None = None
    hc_directory: str | None = None
    hc_focus: str | None = None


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
    hc_sessions = hero_code.session_index()
    out: list[SessionOut] = []
    for session in tmux.list_sessions():
        row = SessionOut(**session.__dict__)
        hc = hc_sessions.get(session.name)
        if hc is not None:
            row.hc_number = hc.number
            row.hc_name = hc.name
            row.hc_harness = hc.harness
            row.hc_state = "attached" if session.attached else "running"
            row.hc_directory = hc.directory
            row.hc_focus = hc.focus
        out.append(row)
    return out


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


@app.post(
    "/sessions/{name}/hc-command-center",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_token)],
)
def post_hc_command_center(name: str) -> None:
    if not tmux.session_exists(name):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no such session: {name}")
    tmux.open_hc_command_center(name)


@app.post(
    "/sessions/{name}/detach-clients",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_token)],
)
def post_detach_clients(name: str) -> None:
    if not tmux.session_exists(name):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no such session: {name}")
    tmux.detach_clients(name)


@app.get("/digest", response_model=DigestOut, dependencies=[Depends(require_token)])
def get_digest() -> DigestOut:
    return DigestOut(summaries=digest.digest_all())


class ScreenshotOut(BaseModel):
    # Deliberately no absolute `path` field — the server-side filesystem
    # layout is none of the client's business and shouldn't appear in an
    # API response that might be logged or screenshotted.
    name: str
    bytes: int


@app.post(
    "/screenshots",
    response_model=ScreenshotOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_token)],
)
async def post_screenshot(file: UploadFile = File(...)) -> ScreenshotOut:
    """Accept a phone screenshot upload (camera roll or pasted clipboard).
    Stores it under SCREENSHOTS_DIR with a timestamped filename.

    Loud failure on bad content type or oversize. No silent re-encoding —
    the bytes land on disk as-is.
    """
    if file.content_type not in SCREENSHOT_ALLOWED_TYPES:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"unsupported content type: {file.content_type!r}; allowed: {sorted(SCREENSHOT_ALLOWED_TYPES)}",
        )
    body = await file.read()
    if len(body) == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "empty upload")
    if len(body) > SCREENSHOT_MAX_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"upload exceeds {SCREENSHOT_MAX_BYTES} bytes ({len(body)} received)",
        )
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    ext = _ext_for_content_type(file.content_type)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%S")
    name = f"{stamp}{ext}"
    path = SCREENSHOTS_DIR / name
    # Avoid clobbering if two uploads hit the same second.
    i = 1
    while path.exists():
        name = f"{stamp}-{i}{ext}"
        path = SCREENSHOTS_DIR / name
        i += 1
    path.write_bytes(body)
    return ScreenshotOut(name=name, bytes=len(body))


def _ext_for_content_type(ct: str | None) -> str:
    return {
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/webp": ".webp",
        "image/heic": ".heic",
        "image/heif": ".heif",
        "image/gif": ".gif",
    }.get(ct or "", ".bin")


class ScreenshotListItem(BaseModel):
    name: str
    bytes: int
    mtime_unix: int


@app.get(
    "/screenshots",
    response_model=list[ScreenshotListItem],
    dependencies=[Depends(require_token)],
)
def list_screenshots() -> list[ScreenshotListItem]:
    if not SCREENSHOTS_DIR.is_dir():
        return []
    rows: list[ScreenshotListItem] = []
    for p in SCREENSHOTS_DIR.iterdir():
        if not p.is_file():
            continue
        st = p.stat()
        rows.append(ScreenshotListItem(name=p.name, bytes=st.st_size, mtime_unix=int(st.st_mtime)))
    rows.sort(key=lambda r: r.mtime_unix, reverse=True)
    return rows


# --- Static PWA ---------------------------------------------------------------
STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.is_dir():
    app.mount("/ui", StaticFiles(directory=STATIC_DIR, html=True), name="ui")

    @app.get("/")
    def root() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

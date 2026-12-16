"""Phones follow the lyrics the TV is showing.

Other devices reach only what is under /phone: the page, its code and the live state, all read-only, and
the lyrics only with the token from the QR code. Publishing and the QR code answer only to this Mac.
"""

import io
import secrets
import socket
import time
from urllib.parse import urlsplit

import segno
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from karaoke import library
from karaoke.server import routes_player
from karaoke.server.app import LOCAL_HOSTS, WEB_DIR

router = APIRouter()
PUBLIC_PREFIXES = ("/phone",)

STALE = 5.0  # seconds without news from the TV before phones are told to wait
FILES = ("common.css", "player.css", "player_core.js", "phone.css", "phone.js")


class State(BaseModel):
    song_id: str | None = None
    position: float = Field(0.0, ge=-60, le=86400)
    playing: bool = False
    mode: str = Field("words", pattern="^(words|lines)$")


def _token(app):
    """One secret per start of the app."""
    if not hasattr(app.state, "phone_token"):
        app.state.phone_token = secrets.token_urlsafe(12)
    return app.state.phone_token


def _check(request, token):
    if not secrets.compare_digest(token.encode(), _token(request.app).encode()):
        raise HTTPException(403, "Scan the QR code on the TV again.")


def lan_address():
    """This Mac's address on the home network, or None."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))  # a UDP connect sends nothing
            address = probe.getsockname()[0]
    except OSError:
        return None
    return None if address.startswith("127.") or address == "0.0.0.0" else address


def _url(request):
    address = lan_address()
    return address and f"http://{address}:{request.url.port or 80}/phone?t={_token(request.app)}"


# This Mac only

@router.post("/api/phone/state")
def publish(state: State, request: Request):
    origin = request.headers.get("origin")
    if origin is not None and urlsplit(origin).hostname not in LOCAL_HOSTS:
        raise HTTPException(403, "Only the player on this Mac can publish.")
    request.app.state.phone_live = (state, time.monotonic())
    return {}


@router.get("/api/phone/info")
def info(request: Request):
    return {"url": _url(request)}


@router.get("/api/phone/qr.svg")
def qr(request: Request):
    url = _url(request)
    if not url:
        raise HTTPException(404, "no network")
    out = io.BytesIO()
    segno.make(url).save(out, kind="svg", scale=6, border=3, dark="#000", light="#fff")
    return Response(out.getvalue(), media_type="image/svg+xml")


# Every device

@router.get("/phone")
def page(request: Request, t: str = ""):
    _check(request, t)
    return FileResponse(WEB_DIR / "phone.html")


@router.get("/phone/static/{name}")
def static(name: str):
    if name not in FILES:
        raise HTTPException(404, "no such file")
    return FileResponse(WEB_DIR / name)


@router.get("/phone/api/state")
def state(request: Request, t: str = "", have: str = ""):
    """What the TV shows now. The lyrics are sent only when the phone does not `have` them yet."""
    _check(request, t)
    waiting = JSONResponse({"song": None}, headers={"Cache-Control": "no-store"})
    live = getattr(request.app.state, "phone_live", None)
    if not live:
        return waiting
    sent, at = live
    age = time.monotonic() - at
    if not sent.song_id or age > STALE or not routes_player.SONG_ID.fullmatch(sent.song_id):
        return waiting
    path = library.songs_dir() / sent.song_id / "project.json"
    try:
        key = f"{sent.song_id}:{path.stat().st_mtime_ns}"
        detail = None if key == have else routes_player.song(sent.song_id)
    except (OSError, HTTPException):
        return waiting
    answer = {"song": key, "playing": sent.playing, "mode": sent.mode,
              "position": sent.position + (age if sent.playing else 0.0)}
    if detail:
        answer["lyrics"] = {name: detail[name] for name in ("title", "language", "dir", "lines")}
    return JSONResponse(answer, headers={"Cache-Control": "no-store"})

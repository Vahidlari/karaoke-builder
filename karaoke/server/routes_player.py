"""Song list, song data and stems for the TV player."""

import mimetypes
import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from karaoke import library
from karaoke.server.app import WEB_DIR

router = APIRouter()
HOME = ("/player", 0)

SONG_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
STEMS = ("vocals", "instrumental")
LABELS = {"needs_lyrics": "Needs lyrics", "queued": "Queued", "processing": "Processing", "failed": "Failed"}


def _folder(song_id):
    """The song's folder, or 404."""
    if SONG_ID.fullmatch(song_id):
        folder = library.songs_dir() / song_id
        inside = folder.resolve().parent == library.songs_dir().resolve()
        if inside and (folder / "project.json").is_file():
            return folder
    raise HTTPException(404, "no such song")


def _source(folder):
    return next((path for path in sorted(folder.glob("source.*")) if path.is_file()), None)


def _has_voice(folder):
    return all((folder / f"{stem}.flac").is_file() for stem in STEMS)


def _load(folder):
    """(summary, project); project is None when project.json cannot be read."""
    summary = {"id": folder.name, "title": folder.name, "artist": "", "language": "", "dir": "ltr",
               "status": None, "reviewed": False, "playable": False, "label": "Cannot be read",
               "action": None}
    try:
        project = library.read(folder / "project.json")
    except library.ProjectError:
        return summary, None
    status, reviewed = project["status"], project["reviewed"]
    ends = [word["end"] for line in project["lines"] for word in line["words"]]
    audio = _has_voice(folder) or _source(folder) is not None
    playable = status == "ready" and max(ends, default=0) > 0 and audio
    if status != "ready":
        label = LABELS[status]
    elif not playable:
        label = "Audio missing"
    else:
        label = "Ready" if reviewed else "Not fixed yet"
    summary.update(
        title=project["title"], artist=project["artist"], language=project["language"],
        dir="rtl" if project["language"] == "fa" else "ltr", status=status, reviewed=reviewed,
        playable=playable, label=label,
        action=("words" if reviewed else "lines") if playable else None,
    )
    return summary, project


@router.get("/player")
def list_page():
    return FileResponse(WEB_DIR / "player_list.html")


@router.get("/player/{song_id}")
def player_page(song_id: str):
    _folder(song_id)
    return FileResponse(WEB_DIR / "player.html")


@router.get("/api/player/songs")
def songs():
    root = library.songs_dir()
    folders = root.iterdir() if root.is_dir() else []
    found = [_load(f)[0] for f in folders if SONG_ID.fullmatch(f.name) and (f / "project.json").is_file()]
    return {"songs": sorted(found, key=lambda s: (s["title"].casefold(), s["id"]))}


@router.get("/api/player/songs/{song_id}")
def song(song_id: str):
    folder = _folder(song_id)
    summary, project = _load(folder)
    has_voice = _has_voice(folder)
    stems = STEMS if has_voice else (("source",) if _source(folder) else ())
    lines = [
        {"start": line["start"], "end": line["end"], "flagged": line["flagged"],
         "words": [{"text": w["text"], "start": w["start"], "end": w["end"]} for w in line["words"]]}
        | ({"countdown": line["countdown"]} if "countdown" in line else {})
        for line in (project["lines"] if project else [])
    ]
    return summary | {
        "default_mode": "words" if summary["reviewed"] else "lines",
        "has_voice": has_voice,
        "audio": {stem: f"/api/player/songs/{song_id}/audio/{stem}" for stem in stems},
        "lines": lines,
    }


@router.get("/api/player/songs/{song_id}/audio/{stem}")
def audio(song_id: str, stem: str):
    folder = _folder(song_id)
    if stem in STEMS:
        path, media_type = folder / f"{stem}.flac", "audio/flac"
    elif stem == "source" and (path := _source(folder)):
        media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    else:
        raise HTTPException(404, "no such audio")
    if not path.is_file():
        raise HTTPException(404, "no such audio")
    return FileResponse(path, media_type=media_type)

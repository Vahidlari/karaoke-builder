"""Timing editor: song list, song data, audio and saving. Only this Mac may use these routes."""

import hashlib
import json
import mimetypes
import re
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from karaoke import library
from karaoke.lyrics.normalize import normalize_text
from karaoke.server.app import LOCAL_HOSTS, WEB_DIR

router = APIRouter()

SONG_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
STATUS_REASONS = {
    "needs_lyrics": "Needs lyrics first.",
    "queued": "Waiting to be processed.",
    "processing": "Being processed. Try again when it is ready.",
}
BAD_WORDS = "Every line needs words, and no word may be empty or contain a space."
CHANGED = "The song changed since this page was loaded. Reload the page."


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


def _load(folder):
    """(summary, project); project is None when project.json cannot be read."""
    summary = {"id": folder.name, "title": folder.name, "artist": "", "language": "", "status": None,
               "reviewed": False, "editable": False, "reason": "Cannot be read.", "flagged": 0,
               "label": "Cannot be read."}
    try:
        project = library.read(folder / "project.json")
    except library.ProjectError:
        return summary, None
    status, reviewed = project["status"], project["reviewed"]
    if status in STATUS_REASONS:
        reason = STATUS_REASONS[status]
    elif not any(line["words"] for line in project["lines"]):
        reason = "No words to time."
    elif not ((folder / "vocals.flac").is_file() or _source(folder)):
        reason = "Audio missing."
    else:
        reason = None
    if reason:
        label = reason
    elif status == "failed":
        label = "Processing failed: time it by hand"
    else:
        label = "Fixed" if reviewed else "Not fixed yet"
    summary.update(
        title=project["title"], artist=project["artist"], language=project["language"], status=status,
        reviewed=reviewed, editable=reason is None, reason=reason, label=label,
        flagged=sum(line["flagged"] for line in project["lines"]),
    )
    return summary, project


def _version(folder):
    try:
        return hashlib.sha256((folder / "project.json").read_bytes()).hexdigest()
    except OSError:
        return None


def _is_time(value):
    # The range check also refuses NaN, infinity and integers too large for a float.
    return isinstance(value, (int, float)) and not isinstance(value, bool) and -1e9 < value < 1e9


def timing_problems(lines) -> list[str]:
    """What is wrong with the times of the words, in song order; an empty list means they can be saved."""
    problems = []
    previous_end = 0
    for i, line in enumerate(lines):
        for j, word in enumerate(line["words"]):
            at = f"Line {i + 1}, word {j + 1}"
            start, end = word.get("start"), word.get("end")
            if not (_is_time(start) and _is_time(end)):
                problems.append(f"{at}: a time is not a number.")
                continue
            if start < 0:
                problems.append(f"{at}: starts before the song does.")
            elif end <= 0:
                problems.append(f"{at}: not timed yet.")
            elif start > end:
                problems.append(f"{at}: starts after it ends.")
            elif start < previous_end:
                problems.append(f"{at}: starts before the word before it ends.")
            previous_end = end
    return problems


def _local_origin(value):
    try:
        parts = urlsplit(value)
        return parts.scheme == "http" and parts.hostname in LOCAL_HOSTS
    except ValueError:
        return False


@router.get("/editor")
def list_page():
    return FileResponse(WEB_DIR / "editor_list.html")


@router.get("/editor/{song_id}")
def editor_page(song_id: str):
    _folder(song_id)
    return FileResponse(WEB_DIR / "editor.html")


@router.get("/api/editor/songs")
def songs():
    root = library.songs_dir()
    folders = root.iterdir() if root.is_dir() else []
    found = [_load(f)[0] for f in folders if SONG_ID.fullmatch(f.name) and (f / "project.json").is_file()]
    return {"songs": sorted(found, key=lambda s: (s["title"].casefold(), s["id"]))}


@router.get("/api/editor/songs/{song_id}")
def song(song_id: str):
    folder = _folder(song_id)
    version = _version(folder)
    summary, project = _load(folder)
    base = f"/api/editor/songs/{song_id}/audio"
    if (folder / "vocals.flac").is_file():
        audio = {"kind": "voice", "url": f"{base}/vocals"}
    elif _source(folder):
        audio = {"kind": "original", "url": f"{base}/source"}
    else:
        audio = None
    lines = [
        {"text": line["text"], "flagged": line["flagged"], "start": line["start"], "end": line["end"],
         "words": [{"text": w["text"], "start": w["start"], "end": w["end"]} for w in line["words"]]}
        | ({"countdown": line["countdown"]} if "countdown" in line else {})
        for line in (project["lines"] if project else [])
    ]
    direction = library.text_direction(project) if project else "ltr"
    chosen = project.get("direction") if project else None
    return summary | {"dir": direction, "direction": chosen, "version": version, "audio": audio,
                      "lines": lines}


@router.get("/api/editor/songs/{song_id}/audio/{stem}")
def audio(song_id: str, stem: str):
    folder = _folder(song_id)
    if stem == "vocals":
        path, media_type = folder / "vocals.flac", "audio/flac"
    elif stem == "source" and (path := _source(folder)):
        media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    else:
        raise HTTPException(404, "no such audio")
    if not path.is_file():
        raise HTTPException(404, "no such audio")
    return FileResponse(path, media_type=media_type)


def _clean_lines(sent, language):
    """The sent lines with their words normalized, or None when they are not usable."""
    if not sent:
        return None
    out = []
    for line in sent:
        if not (isinstance(line, dict) and isinstance(line.get("flagged"), bool)
                and isinstance(line.get("words"), list) and line["words"]):
            return None
        words = []
        for word in line["words"]:
            if not (isinstance(word, dict) and isinstance(word.get("text"), str)):
                return None
            text = normalize_text(word["text"], language)
            # One word: not empty, and no space or line break left.
            if text.split() != [text]:
                return None
            words.append({"text": text, "start": word.get("start"), "end": word.get("end")})
        clean = {"flagged": line["flagged"], "words": words}
        if "countdown" in line:
            if not isinstance(line["countdown"], bool):
                return None
            clean["countdown"] = line["countdown"]
        out.append(clean)
    return out


def _texts(lines):
    return [[word["text"] for word in line["words"]] for line in lines]


@router.put("/api/editor/songs/{song_id}")
async def save(song_id: str, request: Request):
    # Another web site cannot save: its PUT needs a preflight, which this server never grants.
    origin = request.headers.get("origin")
    if origin is not None and not _local_origin(origin):
        raise HTTPException(403, "Saving is only possible from the editor on this Mac.")
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Send the times as JSON.")
    folder = _folder(song_id)
    try:
        sent = json.loads(await request.body())
    except (ValueError, RecursionError):
        sent = None
    if not (isinstance(sent, dict) and isinstance(sent.get("version"), str)
            and isinstance(sent.get("lines"), list)):
        raise HTTPException(422, "The saved data is not complete.")
    # No await from here on, so two saves cannot interleave.
    path = folder / "project.json"
    summary, project = _load(folder)
    if project is None or not summary["editable"]:
        raise HTTPException(409, summary["reason"])
    if sent["version"] != _version(folder):
        raise HTTPException(409, CHANGED)
    lines = _clean_lines(sent["lines"], project["language"])
    if lines is None:
        raise HTTPException(422, BAD_WORDS)
    if problems := timing_problems(lines):
        count = len(problems)
        raise HTTPException(422, f"{problems[0]} ({count} timing problem{'s' if count > 1 else ''})")
    try:
        saved = library.replace_lines(project, lines) | {"reviewed": True, "status": "ready"}
    except library.ProjectError as error:
        raise HTTPException(422, BAD_WORDS) from error
    # Absent keeps the choice, null goes back to automatic.
    if "direction" in sent:
        if sent["direction"] is None:
            saved.pop("direction", None)
        elif sent["direction"] in library.DIRECTIONS:
            saved["direction"] = sent["direction"]
        else:
            raise HTTPException(422, "The text direction must be right to left or left to right.")
    original = path.read_bytes()
    automatic = folder / "project.auto.json"
    if not automatic.exists():
        automatic.write_bytes(original)
    if _texts(saved["lines"]) != _texts(project["lines"]):
        (folder / "project.previous.json").write_bytes(original)
    library.write(path, saved)
    return {"version": _version(folder), "status": "ready", "reviewed": True, "words": _texts(saved["lines"])}

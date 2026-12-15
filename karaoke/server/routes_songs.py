"""Adding songs: the song list, the add and lyrics screens, and the job queue's controls."""

import contextlib
import math
import shutil
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from karaoke import download, library
from karaoke.lyrics import lrclib
from karaoke.lyrics.normalize import tokenize
from karaoke.runners import job
from karaoke.server import jobs
from karaoke.server.app import WEB_DIR
from karaoke.server.routes_player import SONG_ID, _folder, _load, _source

UPLOAD_LIMIT = 300 * 1024 * 1024
UPLOAD_SLACK = 1024 * 1024  # the multipart wrapping around the file
SUFFIXES = (".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus", ".webm", ".mp4", ".mkv", ".mov",
            ".aif", ".aiff")
SEARCH_BASE = "https://www.google.com/search?q="
NOT_EDITABLE = "This song is being made or is already fixed."
_creating = threading.Lock()


class Refused(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def _error(status, message):
    return JSONResponse({"error": message}, status_code=status)


class ApiRoute(APIRoute):
    """Errors of these routes are {"error": "<text for the host>"}."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request):
            try:
                return await handler(request)
            except Refused as error:
                return _error(error.status, error.message)
            except HTTPException as error:
                return _error(error.status_code, str(error.detail))
            except RequestValidationError:
                return _error(400, "The request is not complete or has a wrong value.")

        return handle


router = APIRouter(route_class=ApiRoute)
HOME = ("/songs", 10)


def same_origin(request: Request):
    """A page of another site must not make the app download or queue anything."""
    origin = request.headers.get("origin")
    if not origin or urlsplit(origin).netloc != request.headers.get("host"):
        raise Refused(403, "Refused: this request did not come from the Karaoke page.")


SameOrigin = Annotated[None, Depends(same_origin)]


def get_queue(app):
    with _creating:
        if getattr(app.state, "songs_queue", None) is None:
            app.state.songs_queue = jobs.SongQueue()
    return app.state.songs_queue


@contextlib.asynccontextmanager
async def lifespan(app):
    app.state.songs_queue = queue = jobs.SongQueue()
    queue.start()
    try:
        yield
    finally:
        queue.close()


def _candidates(app):
    """Lookup results per song, kept for "Looks right"."""
    if not hasattr(app.state, "songs_candidates"):
        app.state.songs_candidates = {}
    return app.state.songs_candidates


def _now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def _added(project):
    added = (project or {}).get("added")
    return added if isinstance(added, dict) else {}


def _editable(project):
    """May the lyrics be confirmed? Never once the song has been fixed by hand."""
    return bool(project) and not project["reviewed"] and project["status"] in (
        "needs_lyrics", "failed", "ready")


def _has_lines(project):
    return any(line["words"] for line in project["lines"])


def _audio_seconds(folder, project):
    duration = _added(project).get("duration")
    if duration:
        return duration
    source = _source(folder)
    return download.audio_duration(source) if source else None


def _newest_job(song_id, states, **wanted):
    found = [s for _, s in states if s.get("song_id") == song_id
             and all(s.get(key) == value for key, value in wanted.items())]
    return max(found, key=lambda s: (s.get("queued_at") or "", s.get("updated_at") or ""), default=None)


def _failure(song_id, states):
    state = _newest_job(song_id, states, state="failed", queue=True) or _newest_job(
        song_id, states, state="failed")
    lines = str((state or {}).get("error") or "").splitlines()
    return lines[0][:160] if lines else ""


def progress_text(current, estimate):
    elapsed = current["elapsed_s"]
    if estimate and elapsed < estimate:
        return f"{current['stage']}… about {math.ceil((estimate - elapsed) / 60)} min left"
    return f"{current['stage']}… {int(elapsed // 60)} min so far"


class Context:
    """What all rows of one answer share."""

    def __init__(self, queue):
        self.queue = queue
        self.cloud = queue.snapshot()
        self.jobs = jobs.all_jobs()
        self.past = jobs.history(library.jobs_dir())

    def estimate(self, kind, stages, audio_seconds):
        return jobs.estimate_seconds(self.past, self.queue.runner_name, kind, stages, audio_seconds)

    def detail(self, folder, project):
        if project is None:
            return ""
        song_id, status = folder.name, project["status"]
        current, pending = self.cloud["current"], self.cloud["pending"]
        if status == "processing":
            if not current or current["song_id"] != song_id:
                return ""
            state = _newest_job(song_id, self.jobs, id=current["job"]) or {}
            estimate = self.estimate(current["kind"], state.get("stages", []),
                                     _audio_seconds(folder, project))
            return progress_text(current, estimate)
        if status == "queued":
            places = [i for i, p in enumerate(pending) if p["song_id"] == song_id]
            if not places:
                return ""
            if self.cloud["state"] == "unavailable":
                return f"Waiting for the cloud: {self.cloud['message']}"
            before = places[0] + bool(current)
            return "Next" if not before else f"{before} song{'s' if before > 1 else ''} before it"
        if status == "needs_lyrics":
            if any(p["song_id"] == song_id and p["kind"] == "draft" for p in pending):
                return "Draft is being made…"
            return "Draft ready" if (folder / "draft_lyrics.txt").is_file() else ""
        return _failure(song_id, self.jobs) if status == "failed" else ""

    def actions(self, summary, project):
        song_id, status = summary["id"], summary["status"]
        edit = {"kind": "edit", "label": "Edit lyrics", "href": f"/songs/{song_id}/lyrics"}
        if status == "ready" and summary["playable"]:
            if summary["reviewed"]:
                return [{"kind": "play", "label": "Play", "href": f"/player/{song_id}?mode=words"}]
            play = {"kind": "play", "label": "Play line by line", "href": f"/player/{song_id}?mode=lines"}
            return [play, edit]
        if status == "needs_lyrics":
            return [{"kind": "find", "label": "Find", "href": f"/songs/{song_id}/lyrics?find=1"},
                    {"kind": "paste", "label": "Paste", "href": f"/songs/{song_id}/lyrics"}]
        if status == "failed" and _editable(project):
            actions = [edit]
            if _newest_job(song_id, self.jobs, state="failed", queue=True):
                actions.insert(0, {"kind": "retry", "label": "Retry", "post": f"/api/songs/{song_id}/retry"})
            return actions
        return []


# Pages

@router.get("/songs")
def list_page():
    return FileResponse(WEB_DIR / "songs.html")


@router.get("/songs/add")
def add_page():
    return FileResponse(WEB_DIR / "songs_add.html")


@router.get("/songs/{song_id}/lyrics")
def lyrics_page(song_id: str):
    _folder(song_id)
    return FileResponse(WEB_DIR / "songs_lyrics.html")


# Reading

@router.get("/api/songs")
def songs(request: Request):
    context = Context(get_queue(request.app))
    root = library.songs_dir()
    folders = root.iterdir() if root.is_dir() else []
    rows = []
    for folder in folders:
        if not (SONG_ID.fullmatch(folder.name) and (folder / "project.json").is_file()):
            continue
        summary, project = _load(folder)
        row = {key: summary[key] for key in ("id", "title", "artist", "language", "dir", "status", "label")}
        rows.append(row | {"detail": context.detail(folder, project),
                           "actions": context.actions(summary, project)})
    rows.sort(key=lambda row: (row["title"].casefold(), row["id"]))
    return {"songs": rows, "cloud": context.cloud}


@router.get("/api/songs/{song_id}")
def song(song_id: str, request: Request):
    folder = _folder(song_id)
    summary, project = _load(folder)
    context = Context(get_queue(request.app))
    seconds = _audio_seconds(folder, project)
    draft = folder / "draft_lyrics.txt"
    made = _newest_job(song_id, context.jobs, state="done", kind="make")
    added_at, ready_at = _added(project).get("at"), made and made.get("updated_at")
    minutes = None
    if added_at and ready_at:
        with contextlib.suppress(TypeError, ValueError):
            apart = datetime.fromisoformat(ready_at) - datetime.fromisoformat(added_at)
            minutes = round(apart.total_seconds() / 60, 1)
    stages = jobs.make_stages(song_id) or job.KIND_STAGES["make"]
    return {
        "title": summary["title"], "artist": summary["artist"], "language": summary["language"],
        "status": summary["status"], "reviewed": summary["reviewed"],
        "lyrics": "\n".join(line["text"] for line in project["lines"]) if project else "",
        "draft": draft.read_text(encoding="utf-8") if draft.is_file() else None,
        "drafting": context.queue.has_draft(song_id),
        "added": _added(project),
        "editable": _editable(project),
        "search_base": SEARCH_BASE,
        "estimate_s": {"draft": context.estimate("draft", job.KIND_STAGES["draft"], seconds),
                       "make": context.estimate("make", stages, seconds)},
        "detail": context.detail(folder, project),
        "timeline": {"added_at": added_at, "confirmed_at": (project or {}).get("confirmed_at"),
                     "ready_at": ready_at, "minutes_add_to_ready": minutes},
    }


# Adding

def _create(audio, title, artist, added):
    """A new song that still needs its lyrics."""
    title = title or "Untitled"
    language = download.guess_language(f"{title} {artist}")
    song_id = job.create_song(audio, None, language, title, artist)
    path = job.project_path(song_id)
    library.write(path, library.read(path) | {"added": added | {"at": _now()}})
    return {"id": song_id, "title": title, "artist": artist, "language": language}


class Link(BaseModel):
    url: str


@router.post("/api/songs")
def add_link(body: Link, _: SameOrigin):
    try:
        url = download.check_url(body.url)
    except download.DownloadFailed as error:
        raise Refused(400, str(error)) from error
    with tempfile.TemporaryDirectory() as folder:
        try:
            got = download.fetch(url, folder)
        except Exception as error:  # whatever yt-dlp does, the host can still drop in a file
            message = str(error).rstrip(". ")
            raise Refused(502, f"Download failed: {message}. Drop in an audio file instead.") from error
        answer = _create(got.path, got.title, got.artist,
                         {"via": "link", "url": url, "file_name": None, "duration": got.duration})
    return answer | {"warnings": got.warnings}


def _save_upload(upload, name, suffix):
    with tempfile.TemporaryDirectory() as folder:
        audio = Path(folder) / f"upload{suffix}"
        with open(audio, "wb") as f:
            shutil.copyfileobj(upload.file, f)
        title, artist = download.guess_from_filename(name)
        added = {"via": "file", "url": None, "file_name": name, "duration": download.audio_duration(audio)}
        return _create(audio, title, artist, added) | {"warnings": []}


@router.post("/api/songs/upload")
async def add_file(request: Request, _: SameOrigin):
    length = request.headers.get("content-length", "")
    if not length.isdigit():
        raise Refused(411, "The upload has no length.")
    if int(length) > UPLOAD_LIMIT + UPLOAD_SLACK:
        raise Refused(413, "The file is larger than 300 MB.")
    async with request.form() as form:
        upload = form.get("file")
        if not isinstance(upload, UploadFile) or not upload.filename:
            raise Refused(400, "Choose an audio file.")
        name = Path(upload.filename).name
        suffix = Path(name).suffix.lower()
        if suffix not in SUFFIXES:
            raise Refused(400, "This is not an audio or video file Karaoke knows.")
        return await run_in_threadpool(_save_upload, upload, name, suffix)


# Lyrics

@router.get("/api/songs/{song_id}/lrclib")
def lookup(song_id: str, request: Request, title: str | None = None, artist: str | None = None):
    folder = _folder(song_id)
    summary, project = _load(folder)
    title = summary["title"] if title is None else title
    artist = summary["artist"] if artist is None else artist
    try:
        found = lrclib.rank(lrclib.search(title.strip(), artist.strip()), _added(project).get("duration"))
    except lrclib.LookupFailed as error:
        return {"results": [], "error": str(error)}  # 200: pasting must stay possible
    _candidates(request.app)[song_id] = {c.id: c for c in found}
    return {"results": [{"id": c.id, "track": c.track, "artist": c.artist, "album": c.album,
                         "duration": c.duration, "synced": c.synced, "language": c.language, "text": c.text}
                        for c in found],
            "error": None}


class Confirm(BaseModel):
    title: str = ""
    artist: str = ""
    language: str
    lyrics: str
    lrclib_id: int | None = None
    source: Literal["lrclib", "draft", "typed"]


@router.post("/api/songs/{song_id}/confirm")
def confirm(song_id: str, body: Confirm, request: Request, _: SameOrigin):
    """ "Looks right": the only way a `make` job starts."""
    folder = _folder(song_id)
    queue = get_queue(request.app)
    with queue.lock:  # no second confirm between the check and the job
        _, project = _load(folder)
        if not _editable(project):
            raise Refused(409, NOT_EDITABLE)
        if body.language not in library.LANGUAGES:
            raise Refused(400, "Choose Persian, German or English.")
        lines = tokenize(body.lyrics, body.language)
        if not lines:
            raise Refused(400, "Add the lyrics first: one sung line per line.")
        title = body.title.strip() or project["title"]
        fresh = library.new_project(title, body.artist.strip(), body.language, lines, "queued")
        path = folder / "project.json"
        library.write(path, project | fresh | {"confirmed_at": _now(), "lyrics_source": body.source})
        chosen = _candidates(request.app).get(song_id, {}).get(body.lrclib_id)
        starts = lrclib.line_starts_for(body.lyrics, body.language, chosen, _audio_seconds(folder, project))
        try:
            queue.enqueue_make(song_id, starts)
        except job.JobFailed as error:
            library.write(path, project)
            raise Refused(409, str(error)) from error
        cloud = queue.snapshot()
    position = max(0, len(cloud["pending"]) - 1 + bool(cloud["current"]))
    return {"status": "queued", "position": position}


@router.post("/api/songs/{song_id}/draft")
def draft(song_id: str, request: Request, _: SameOrigin):
    folder = _folder(song_id)
    queue = get_queue(request.app)
    with queue.lock:
        _, project = _load(folder)
        allowed = _editable(project) and (
            project["status"] == "needs_lyrics"
            or (project["status"] == "failed" and not _has_lines(project)))
        if not allowed or queue.has_draft(song_id):
            raise Refused(409, "A draft is already being made, or this song does not need one.")
        try:
            queue.enqueue_draft(song_id)
        except job.JobFailed as error:
            raise Refused(409, str(error)) from error
    return {"status": "queued"}


@router.post("/api/songs/{song_id}/retry")
def retry(song_id: str, request: Request, _: SameOrigin):
    folder = _folder(song_id)
    queue = get_queue(request.app)
    with queue.lock:
        _, project = _load(folder)
        # A song tapped by hand is ready and reviewed; running it again would mark it failed.
        if not (_editable(project) and project["status"] == "failed"):
            raise Refused(409, "Only a failed song can be tried again.")
        try:
            queue.retry(song_id)
        except LookupError as error:
            raise Refused(409, "There is no failed job to try again.") from error
    return {"status": "queued"}


# The cloud

@router.get("/api/cloud")
def cloud(request: Request):
    return get_queue(request.app).snapshot()


@router.post("/api/cloud/warmup")
def warm_up(request: Request, _: SameOrigin):
    queue = get_queue(request.app)
    queue.request_warm_up()
    return queue.snapshot()


@router.post("/api/cloud/stop")
def stop(request: Request, _: SameOrigin):
    queue = get_queue(request.app)
    try:
        queue.request_stop()
    except RuntimeError as error:
        raise Refused(409, "A job is running; stop the cloud after it.") from error
    return queue.snapshot()

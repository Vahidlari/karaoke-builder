"""Jobs are folders with a state file, so a failed job can be rerun."""

import json
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path

from karaoke import library
from karaoke.engine import bundle, pins
from karaoke.engine.romanize import romanize
from karaoke.lyrics.normalize import normalize_text, tokenize
from karaoke.runners.base import JobFailed, RunnerUnavailable

STEMS = ("vocals.flac", "instrumental.flac")
KIND_STAGES = {"make": ["separate", "align"], "draft": ["separate", "transcribe"], "doctor": ["doctor"]}


def _now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def read_job(job_dir):
    return json.loads((Path(job_dir) / "job.json").read_text(encoding="utf-8"))


def write_job(job_dir, data):
    library.write_json(Path(job_dir) / "job.json", data | {"updated_at": _now()})


def project_path(song_id):
    return library.songs_dir() / song_id / "project.json"


def create_song(audio, lyrics, language, title="", artist=""):
    """Copy the audio into a new song folder. Without lyrics the song needs them."""
    audio = Path(audio)
    title = title or audio.stem
    lines = tokenize(lyrics, language) if lyrics else []
    song_id = library.new_song_id(title)
    folder = library.songs_dir() / song_id
    folder.mkdir(parents=True)
    shutil.copy(audio, folder / f"source{audio.suffix.lower() or '.audio'}")
    status = "queued" if lines else "needs_lyrics"
    library.write(folder / "project.json", library.new_project(title, artist, language, lines, status))
    return song_id


def _copy_audio(job_dir, song_id, stages):
    """Put the audio the stages need into input/; it is removed again after success."""
    folder = library.songs_dir() / song_id
    pattern = "source.*" if "separate" in stages else "vocals.flac"
    found = sorted(folder.glob(pattern))
    if not found:
        raise JobFailed(f"song {song_id} has no {pattern}")
    if not (job_dir / "input" / found[0].name).exists():
        shutil.copy(found[0], job_dir / "input" / found[0].name)


def _lyrics(project):
    language = project["language"]
    lines = []
    for line in project["lines"]:
        texts = [word["text"] for word in line["words"]]
        tokens = romanize(texts, language)
        lines.append({"words": [{"text": t, "tokens": k} for t, k in zip(texts, tokens, strict=True)]})
    return {"lines": lines}


def create_job(song_id, kind, runner_name, stages=None, language="en"):
    stages = list(stages or KIND_STAGES[kind])
    project = library.read(project_path(song_id)) if song_id else None
    language = project["language"] if project else language
    job_id = library.new_song_id(kind)
    job_dir = library.jobs_dir() / job_id
    (job_dir / "input").mkdir(parents=True)
    (job_dir / "output").mkdir()
    (job_dir / "log.txt").touch()
    common = {"schema_version": 1, "id": job_id, "song_id": song_id, "kind": kind, "stages": stages}
    cloud = common | {"language": language, "cloud_requirements": pins.CLOUD_REQUIREMENTS}
    library.write_json(job_dir / "input" / "job.json", cloud)
    if song_id:
        _copy_audio(job_dir, song_id, stages)
    if "align" in stages:
        library.write_json(job_dir / "input" / "lyrics.json", _lyrics(project))
    state = common | {
        "language": language,
        "runner": runner_name,
        "state": "created",
        "attempts": 0,
        "error": None,
        "created_at": _now(),
        "durations": {},
    }
    write_job(job_dir, state)
    return job_dir


def logger(job_dir):
    def log(line):
        print(line, flush=True)
        with open(Path(job_dir) / "log.txt", "a", encoding="utf-8") as f:
            f.write(line + "\n")

    return log


def add_duration(job_dir, name, seconds):
    state = read_job(job_dir)
    state["durations"][name] = round(seconds, 3)
    write_job(job_dir, state)


def _set_song(state, status):
    if state["song_id"]:
        library.set_status(project_path(state["song_id"]), status)


def fail(job_dir, error):
    """Mark job and song failed. Every file is kept."""
    state = read_job(job_dir)
    write_job(job_dir, state | {"state": "failed", "error": str(error)})
    _set_song(state, "failed")
    logger(job_dir)(f"failed: {error}")


def _engine_error(job_dir):
    path = Path(job_dir) / "output" / "error.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return f"stage {data.get('stage')}: {data.get('error')}"


def apply_result(job_dir):
    """Check the output, then move it into the song folder."""
    job_dir = Path(job_dir)
    state = read_job(job_dir)
    output = job_dir / "output"
    error = _engine_error(job_dir)
    if error:
        raise JobFailed(error)
    kind = state["kind"]
    if kind == "doctor":
        if not (output / "doctor.json").exists():
            raise JobFailed("no doctor.json in the result")
        return
    folder = library.songs_dir() / state["song_id"]
    stems = [name for name in STEMS if "separate" in state["stages"]]
    needed = stems + (["timings.json"] if kind == "make" else ["draft_lyrics.txt"])
    missing = [name for name in needed if not (output / name).exists()]
    if missing:
        raise JobFailed(f"the result lacks {', '.join(missing)}")
    project = library.read(project_path(state["song_id"]))
    if kind == "make":
        timings = json.loads((output / "timings.json").read_text(encoding="utf-8"))
        project = library.update_timings(project, timings["lines"])
        status = "ready"
    else:
        draft = normalize_text((output / "draft_lyrics.txt").read_text(encoding="utf-8"), state["language"])
        (folder / "draft_lyrics.txt").write_text(draft + "\n", encoding="utf-8")
        status = "needs_lyrics"
    for name in stems:
        shutil.move(output / name, folder / name)
    library.write(project_path(state["song_id"]), project | {"status": status})


def finish_job(job_dir):
    """Apply a result and mark the job done; drop the job's copies of audio and zips."""
    job_dir = Path(job_dir)
    try:
        apply_result(job_dir)
    except Exception as error:
        fail(job_dir, error)
        raise JobFailed(str(error)) from error
    write_job(job_dir, read_job(job_dir) | {"state": "done", "error": None})
    for pattern in ("input/source.*", "input/vocals.flac", "*.zip"):
        for path in job_dir.glob(pattern):
            path.unlink()
    shutil.rmtree(job_dir / "work", ignore_errors=True)


def run_job(job_dir, runner):
    """Run or rerun a job. A runner may leave it `awaiting_result` for a later import."""
    job_dir = Path(job_dir)
    state = read_job(job_dir)
    state.update(state="running", runner=runner.name, attempts=state["attempts"] + 1, error=None)
    state["durations"] = {}
    write_job(job_dir, state)
    log = logger(job_dir)
    log(f"attempt {state['attempts']} with the {runner.name} runner")
    (job_dir / "output" / "error.json").unlink(missing_ok=True)
    began = time.monotonic()
    try:
        _set_song(state, "processing")
        if state["song_id"]:
            _copy_audio(job_dir, state["song_id"], state["stages"])
        runner.run(job_dir, log)
    except RunnerUnavailable as error:
        fail(job_dir, error)
        raise
    except BaseException as error:  # also Ctrl-C: never leave a job "running"
        fail(job_dir, str(error) or type(error).__name__)
        if not isinstance(error, Exception):
            raise
        raise JobFailed(str(error)) from error
    if read_job(job_dir)["state"] == "awaiting_result":
        return  # no cloud time to record yet
    add_duration(job_dir, "total", time.monotonic() - began)
    finish_job(job_dir)


def import_result(job_dir, zip_path):
    """Bring in a result zip downloaded by hand."""
    try:
        bundle.unpack_result(zip_path, Path(job_dir) / "output")
    except Exception as error:
        fail(job_dir, error)
        raise JobFailed(str(error)) from error
    finish_job(job_dir)

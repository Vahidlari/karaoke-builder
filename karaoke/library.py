"""Song library: data folders and the project.json model."""

import copy
import difflib
import json
import math
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path

SCHEMA_VERSION = 1
LANGUAGES = ("fa", "de", "en")
DIRECTIONS = ("rtl", "ltr")
STATUSES = ("needs_lyrics", "queued", "processing", "ready", "failed")


class ProjectError(Exception):
    pass


def data_root():
    return Path(os.environ.get("KARAOKE_HOME") or Path(__file__).resolve().parents[1])


def songs_dir():
    return data_root() / "songs"


def jobs_dir():
    return data_root() / "jobs"


def new_song_id(title):
    slug = re.sub(r"[^a-z0-9]+", "-", title.encode("ascii", "ignore").decode().lower()).strip("-")
    return f"{datetime.now():%Y%m%d-%H%M%S-%f}-{slug[:40] or 'song'}"


def new_project(title, artist, language, lines_of_words, status):
    lines = [
        {
            "text": " ".join(words),
            "start": 0.0,
            "end": 0.0,
            "flagged": False,
            "words": [{"text": w, "start": 0.0, "end": 0.0, "score": 0.0} for w in words],
        }
        for words in lines_of_words
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "title": title,
        "artist": artist,
        "language": language,
        "status": status,
        "reviewed": False,
        "lines": lines,
    }


def text_direction(project):
    """How the lyrics are written: the song's own choice, else by language."""
    return project.get("direction") or ("rtl" if project["language"] == "fa" else "ltr")


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _check_span(item, where, errors):
    start, end = item.get("start"), item.get("end")
    if not (_is_number(start) and _is_number(end) and 0 <= start <= end):
        errors.append(f"{where}: need 0 <= start <= end, got {start!r} and {end!r}")


def validate(project):
    """Return a list of problems; an empty list means valid."""
    if not isinstance(project, dict):
        return ["project is not an object"]
    errors = []
    if project.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version must be {SCHEMA_VERSION}")
    for key in ("title", "artist"):
        if not isinstance(project.get(key), str):
            errors.append(f"{key} must be text")
    if project.get("language") not in LANGUAGES:
        errors.append(f"language must be one of {LANGUAGES}")
    if project.get("status") not in STATUSES:
        errors.append(f"status must be one of {STATUSES}")
    if not isinstance(project.get("reviewed"), bool):
        errors.append("reviewed must be true or false")
    if "direction" in project and project["direction"] not in DIRECTIONS:
        errors.append(f"direction must be one of {DIRECTIONS}")
    lines = project.get("lines")
    if not isinstance(lines, list):
        return [*errors, "lines must be a list"]
    for i, line in enumerate(lines):
        where = f"line {i + 1}"
        if not (isinstance(line, dict) and isinstance(line.get("words"), list)):
            errors.append(f"{where}: need an object with a list of words")
            continue
        if not isinstance(line.get("text"), str) or not isinstance(line.get("flagged"), bool):
            errors.append(f"{where}: need text and flagged")
        _check_span(line, where, errors)
        if "countdown" in line and not isinstance(line["countdown"], bool):
            errors.append(f"{where}: countdown must be true or false")
        for j, word in enumerate(line["words"]):
            at = f"{where} word {j + 1}"
            if not (isinstance(word, dict) and isinstance(word.get("text"), str) and word["text"]):
                errors.append(f"{at}: need text")
                continue
            _check_span(word, at, errors)
            if not _is_number(word.get("score")):
                errors.append(f"{at}: need a numeric score")
    return errors


def write_json(path, data):
    """Atomic UTF-8 JSON write."""
    path = Path(path)
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def read(path):
    try:
        project = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ProjectError(f"{path}: {error}") from error
    errors = validate(project)
    if errors:
        raise ProjectError(f"{path}: {'; '.join(errors)}")
    return project


def write(path, project):
    errors = validate(project)
    if errors:
        raise ProjectError(f"{path}: {'; '.join(errors)}")
    write_json(path, project)


def set_status(path, status):
    write(path, read(path) | {"status": status})


def update_timings(project, timed_lines, force=False):
    """Return a copy of the project with times from `timed_lines`; the words must match one to one."""
    if project["reviewed"] and not force:
        raise ProjectError("the song is reviewed; its timings are not overwritten")
    out = copy.deepcopy(project)
    expected = [[w["text"] for w in line["words"]] for line in out["lines"]]
    got = [[w["text"] for w in line["words"]] for line in timed_lines]
    if expected != got:
        raise ProjectError("timed words differ from the project words")
    for line, timed in zip(out["lines"], timed_lines, strict=True):
        for word, source in zip(line["words"], timed["words"], strict=True):
            word.update(start=source["start"], end=source["end"], score=source["score"])
        line["start"] = min((w["start"] for w in line["words"]), default=0.0)
        line["end"] = max((w["end"] for w in line["words"]), default=0.0)
        line["flagged"] = bool(timed["flagged"])
    errors = validate(out)
    if errors:
        raise ProjectError("; ".join(errors))
    return out


def _countdown(line):
    """The line's countdown choice as a dict; empty means automatic."""
    return {"countdown": line["countdown"]} if "countdown" in line else {}


def replace_lines(project, new_lines):
    """Return a copy of the project with `new_lines`, whose words and line count may differ.

    Each new line has `flagged` and `words` with text, start and end. A word that was already there
    keeps its score; a new one gets 0.0.
    """
    old = [word for line in project["lines"] for word in line["words"]]
    new = [word for line in new_lines for word in line["words"]]
    matcher = difflib.SequenceMatcher(a=[w["text"] for w in old], b=[w["text"] for w in new], autojunk=False)
    scores = [0.0] * len(new)
    for a, b, size in matcher.get_matching_blocks():
        scores[b:b + size] = [w["score"] for w in old[a:a + size]]
    scores = iter(scores)
    out = copy.deepcopy(project)
    out["lines"] = []
    for line in new_lines:
        words = [{"text": w["text"], "start": w["start"], "end": w["end"], "score": next(scores)}
                 for w in line["words"]]
        out["lines"].append({
            "text": " ".join(w["text"] for w in words),
            "start": min((w["start"] for w in words), default=0.0),
            "end": max((w["end"] for w in words), default=0.0),
            "flagged": bool(line["flagged"]),
            "words": words,
        } | _countdown(line))
    errors = validate(out)
    if errors:
        raise ProjectError("; ".join(errors))
    return out

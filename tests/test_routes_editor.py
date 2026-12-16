"""Editor routes and save rules. Synthetic audio and made-up text only."""

import copy
import hashlib
import json
import math

import numpy as np
import pytest
import soundfile as sf
from starlette.testclient import TestClient

from karaoke import library
from karaoke.runners import base, job
from karaoke.runners.base import JobFailed
from karaoke.server import app as server
from karaoke.server import routes_editor

LOCAL = "http://127.0.0.1:8765"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KARAOKE_HOME", str(tmp_path))
    monkeypatch.delenv("KARAOKE_FAKE_FAIL", raising=False)
    return tmp_path


@pytest.fixture
def client():
    return TestClient(server.create_app(), base_url=LOCAL, client=("127.0.0.1", 50000))


def tone(path, seconds=3):
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, 0.2 * np.sin(2 * np.pi * 440 * np.arange(8000 * seconds) / 8000), 8000)


def make_song(song_id, *, title=None, status="ready", reviewed=False, language="en", stems=True,
              source=True, words=(("one", "two"), ("three",))):
    """A song with ordered times: word n lasts from n to n + 0.5."""
    folder = library.songs_dir() / song_id
    folder.mkdir(parents=True)
    project = library.new_project(title or song_id, "made up", language, [list(w) for w in words], status)
    count = 0
    timed = []
    for line in project["lines"]:
        new = []
        for word in line["words"]:
            count += 1
            new.append(word | {"start": float(count), "end": count + 0.5, "score": 0.25})
        timed.append({"flagged": True, "words": new})
    project = library.update_timings(project, timed) | {"reviewed": reviewed}
    library.write(folder / "project.json", project)
    if stems:
        tone(folder / "vocals.flac")
        tone(folder / "instrumental.flac")
    if source:
        tone(folder / "source.wav")
    return folder


def body(client, song_id):
    detail = client.get(f"/api/editor/songs/{song_id}").json()
    sent = ("flagged", "words", "countdown")
    lines = [{key: line[key] for key in sent if key in line} for line in detail["lines"]]
    return {"version": detail["version"], "lines": lines}


def put(client, song_id, payload, **kwargs):
    return client.put(f"/api/editor/songs/{song_id}", json=payload, **kwargs)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_list(client):
    make_song("a", title="b ready")
    make_song("b", title="A fixed", reviewed=True)
    make_song("c", title="c failed", status="failed", stems=False)
    make_song("d", title="d lyrics", status="needs_lyrics")
    make_song("e", title="e busy", status="processing")
    make_song("f", title="f silent", stems=False, source=False)
    make_song("g", title="g queued", status="queued")
    make_song("h", title="h empty", words=())
    (library.songs_dir() / "z-broken").mkdir()
    (library.songs_dir() / "z-broken" / "project.json").write_text("{", encoding="utf-8")
    response = client.get("/api/editor/songs")
    assert response.status_code == 200
    songs = response.json()["songs"]
    assert [s["id"] for s in songs] == ["b", "a", "c", "d", "e", "f", "g", "h", "z-broken"]
    by = {s["id"]: s for s in songs}
    assert [by[i]["editable"] for i in "abc"] == [True, True, True]
    assert [by[i]["label"] for i in "abc"] == ["Not fixed yet", "Fixed", "Processing failed: time it by hand"]
    assert [by[i]["reason"] for i in "abc"] == [None, None, None]
    reasons = {
        "d": "Needs lyrics first.", "e": "Being processed. Try again when it is ready.",
        "f": "Audio missing.", "g": "Waiting to be processed.", "h": "No words to time.",
        "z-broken": "Cannot be read.",
    }
    for song_id, reason in reasons.items():
        song = by[song_id]
        assert (song["editable"], song["reason"], song["label"]) == (False, reason, reason)
    assert by["a"]["flagged"] == 2 and by["a"]["artist"] == "made up" and by["a"]["language"] == "en"
    assert by["b"]["reviewed"] is True


def test_detail(client):
    zwnj = "می‌شود"
    folder = make_song("fa-song", language="fa", words=((zwnj, "دنیا"),))
    make_song("plain", stems=False)
    detail = client.get("/api/editor/songs/fa-song").json()
    assert detail["dir"] == "rtl" and detail["editable"]
    assert detail["audio"] == {"kind": "voice", "url": "/api/editor/songs/fa-song/audio/vocals"}
    assert detail["version"] == digest(folder / "project.json")
    project = library.read(folder / "project.json")
    [line] = detail["lines"]
    assert [w["text"] for w in line["words"]] == [zwnj, "دنیا"]
    assert line["text"] == project["lines"][0]["text"]
    assert (line["start"], line["end"], line["flagged"]) == (1.0, 2.5, True)
    assert line["words"][0] == {"text": zwnj, "start": 1.0, "end": 1.5}
    plain = client.get("/api/editor/songs/plain").json()
    assert plain["dir"] == "ltr"
    assert plain["audio"] == {"kind": "original", "url": "/api/editor/songs/plain/audio/source"}


def test_audio(client):
    folder = make_song("a")
    make_song("plain", stems=False, source=False)
    whole = (folder / "vocals.flac").read_bytes()
    response = client.get("/api/editor/songs/a/audio/vocals")
    assert response.content == whole and response.headers["content-type"] == "audio/flac"
    assert client.get("/api/editor/songs/a/audio/source").content == (folder / "source.wav").read_bytes()
    part = client.get("/api/editor/songs/a/audio/vocals", headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and part.content == whole[:100]
    for url in ("a/audio/instrumental", "a/audio/lyrics", "plain/audio/vocals", "plain/audio/source",
                "nope/audio/vocals", "a.b/audio/vocals"):
        assert client.get(f"/api/editor/songs/{url}").status_code == 404, url


def test_pages(client):
    make_song("a")
    for url in ("/editor", "/editor/a"):
        response = client.get(url)
        assert response.status_code == 200 and response.headers["content-type"].startswith("text/html")
    assert client.get("/editor/nope").status_code == 404
    assert client.get("/api/editor/songs/nope").status_code == 404


def lines_of(*lines):
    return [{"words": [{"text": "w", "start": s, "end": e} for s, e in line]} for line in lines]


def test_timing_problems_accepts_ordered_lines():
    good = lines_of([(0, 1), (1, 2)], [(2, 2), (3, 4)])
    assert routes_editor.timing_problems(good) == []


@pytest.mark.parametrize("lines", [
    lines_of([(0, 2)], [(1, 3)]),
    lines_of([(0, 2), (1, 3)]),
    lines_of([(2, 1)]),
    lines_of([(-1, 1)]),
    lines_of([(0, 0)]),
    lines_of([(math.nan, 1)]),
    lines_of([(0, math.inf)]),
    lines_of([(True, 2)]),
    lines_of([("1", 2)]),
    lines_of([(None, 2)]),
    lines_of([(0, 10**400)]),
], ids=["across lines", "inside a line", "start after end", "negative", "not timed", "nan", "infinity",
        "bool", "string", "missing", "huge"])
def test_timing_problems_refuses(lines):
    assert routes_editor.timing_problems(lines)


def test_save(client):
    folder = make_song("a", status="ready")
    path = folder / "project.json"
    project = library.read(path) | {"extra": {"kept": 1}}
    library.write(path, project)
    original = path.read_bytes()
    payload = body(client, "a")
    payload["lines"][0]["words"][0].update(start=0.25, end=0.75)
    payload["lines"][0]["flagged"] = False
    response = put(client, "a", payload)
    assert response.status_code == 200, response.text
    assert response.json() == {"version": digest(path), "status": "ready", "reviewed": True,
                               "words": [["one", "two"], ["three"]]}
    saved = library.read(path)
    assert saved["reviewed"] is True and saved["status"] == "ready" and saved["extra"] == {"kept": 1}
    assert saved["lines"][0]["words"][0] == {"text": "one", "start": 0.25, "end": 0.75, "score": 0.25}
    assert (saved["lines"][0]["start"], saved["lines"][0]["flagged"], saved["lines"][1]["flagged"]) == (
        0.25, False, True)
    assert (folder / "project.auto.json").read_bytes() == original
    payload["version"] = response.json()["version"]
    payload["lines"][0]["words"][0]["start"] = 0.5
    assert put(client, "a", payload, headers={"origin": LOCAL}).status_code == 200
    assert (folder / "project.auto.json").read_bytes() == original


def changed(payload, change):
    out = copy.deepcopy(payload)
    change(out)
    return out


@pytest.mark.parametrize(("code", "change"), [
    (422, lambda p: p["lines"][1]["words"][0].update(start=1.0)),
    (422, lambda p: p["lines"][0]["words"][0].update(text="two words")),
    (422, lambda p: p["lines"][0]["words"][0].update(text="")),
    (422, lambda p: p["lines"][0]["words"][0].update(text=3)),
    (422, lambda p: p["lines"][1]["words"].pop()),
    (422, lambda p: p.update(lines=[])),
    (422, lambda p: p["lines"][0].update(flagged="no")),
    (422, lambda p: p.update(lines="no")),
    (422, lambda p: p.pop("version")),
    (409, lambda p: p.update(version="0" * 64)),
], ids=["overlap", "two words in one", "empty word", "not text", "empty line", "no lines", "flag", "lines",
        "version", "stale"])
def test_refused_saves_change_nothing(client, code, change):
    folder = make_song("a")
    before = (folder / "project.json").read_bytes()
    response = put(client, "a", changed(body(client, "a"), change))
    assert response.status_code == code, response.text
    assert response.json()["detail"]
    assert (folder / "project.json").read_bytes() == before
    assert not (folder / "project.auto.json").exists()


def test_save_changed_words_and_lines(client):
    folder = make_song("a")
    path = folder / "project.json"
    original = path.read_bytes()
    payload = body(client, "a")
    payload["lines"][0]["words"][1]["text"] = "new"
    payload["lines"].append({"flagged": True, "words": [{"text": "added", "start": 5.0, "end": 6.0}]})
    response = put(client, "a", payload)
    assert response.status_code == 200, response.text
    assert response.json()["words"] == [["one", "new"], ["three"], ["added"]]
    saved = library.read(path)
    assert [line["text"] for line in saved["lines"]] == ["one new", "three", "added"]
    assert [w["score"] for line in saved["lines"] for w in line["words"]] == [0.25, 0.0, 0.25, 0.0]
    assert (saved["lines"][2]["start"], saved["lines"][2]["end"]) == (5.0, 6.0)
    assert (folder / "project.previous.json").read_bytes() == original

    # A save that only moves times keeps the backup of the last change of words.
    payload = body(client, "a")
    del payload["lines"][2]["words"][0]["end"]
    payload["lines"][2]["words"][0]["end"] = 7.0
    assert put(client, "a", payload).status_code == 200
    assert (folder / "project.previous.json").read_bytes() == original

    payload = body(client, "a")
    del payload["lines"][0]
    assert put(client, "a", payload).status_code == 200
    assert [line["text"] for line in library.read(path)["lines"]] == ["three", "added"]


def test_countdown_choice_is_saved_and_sent_to_the_player(client):
    folder = make_song("a")
    assert all("countdown" not in line for line in client.get("/api/player/songs/a").json()["lines"])
    payload = body(client, "a")
    payload["lines"][1]["countdown"] = True
    assert put(client, "a", payload).status_code == 200
    assert [line.get("countdown") for line in library.read(folder / "project.json")["lines"]] == [None, True]
    assert client.get("/api/player/songs/a").json()["lines"][1]["countdown"] is True
    assert client.get("/api/editor/songs/a").json()["lines"][1]["countdown"] is True
    payload = body(client, "a")
    payload["lines"][1]["countdown"] = "yes"
    assert put(client, "a", payload).status_code == 422


def test_text_direction_is_saved_and_used_everywhere(client):
    folder = make_song("a", language="fa", words=(("سلام",),))
    path = folder / "project.json"

    def shown():
        return [client.get(url).json()["dir"] for url in ("/api/editor/songs/a", "/api/player/songs/a")]

    assert shown() == ["rtl", "rtl"]
    assert put(client, "a", body(client, "a") | {"direction": "ltr"}).status_code == 200
    assert library.read(path)["direction"] == "ltr" and shown() == ["ltr", "ltr"]
    assert client.get("/api/songs").json()["songs"][0]["dir"] == "ltr"
    assert put(client, "a", body(client, "a")).status_code == 200  # not sent: kept
    assert library.read(path)["direction"] == "ltr"
    before = path.read_bytes()
    assert put(client, "a", body(client, "a") | {"direction": "up"}).status_code == 422
    assert path.read_bytes() == before
    assert put(client, "a", body(client, "a") | {"direction": None}).status_code == 200
    assert "direction" not in library.read(path) and shown() == ["rtl", "rtl"]


def test_saved_words_are_normalized(client):
    make_song("a", language="fa", words=(("سلام",),))
    payload = body(client, "a")
    payload["lines"][0]["words"][0]["text"] = "كتاب"  # Arabic kaf
    assert put(client, "a", payload).json()["words"] == [["کتاب"]]


@pytest.mark.parametrize("status", ["processing", "needs_lyrics", "queued"])
def test_a_song_that_is_not_editable_is_not_saved(client, status):
    folder = make_song("a", status=status)
    before = (folder / "project.json").read_bytes()
    assert put(client, "a", body(client, "a")).status_code == 409
    assert (folder / "project.json").read_bytes() == before


def test_refused_requests(client):
    folder = make_song("a")
    before = (folder / "project.json").read_bytes()
    good = body(client, "a")
    url = "/api/editor/songs/a"
    json_type = {"content-type": "application/json"}
    assert client.put(url, content="{", headers=json_type).status_code == 422
    assert client.put(url, content="[1]", headers=json_type).status_code == 422
    text_type = {"content-type": "text/plain"}
    assert client.put(url, content=json.dumps(good), headers=text_type).status_code == 415
    for origin in ("http://karaoke.example", "null", "https://127.0.0.1:8765", "http://[bad"):
        assert put(client, "a", good, headers={"origin": origin}).status_code == 403, origin
    assert put(client, "nope", good).status_code == 404
    assert (folder / "project.json").read_bytes() == before
    with_charset = {"content-type": "application/json; charset=utf-8"}
    assert client.put(url, content=json.dumps(good), headers=with_charset).status_code == 200


def test_a_broken_project_is_not_saved(client):
    folder = make_song("a")
    good = body(client, "a")
    (folder / "project.json").write_text("{", encoding="utf-8")
    detail = client.get("/api/editor/songs/a").json()
    assert not detail["editable"] and detail["lines"] == []
    assert put(client, "a", good).status_code == 409


def test_a_song_without_stems_is_timed_by_hand_and_plays(client, home, monkeypatch):
    tone(home / "tone.wav")
    song_id = job.create_song(home / "tone.wav", "seven eight\nnine\n", "en", "hand")
    monkeypatch.setenv("KARAOKE_FAKE_FAIL", "separate")
    with pytest.raises(JobFailed):
        job.run_job(job.create_job(song_id, "make", "fake"), base.get_runner("fake"))
    detail = client.get(f"/api/editor/songs/{song_id}").json()
    assert detail["status"] == "failed" and detail["editable"] and detail["audio"]["kind"] == "original"
    assert {(w["start"], w["end"]) for line in detail["lines"] for w in line["words"]} == {(0.0, 0.0)}
    payload = body(client, song_id)
    times = iter([(0.5, 1.0), (1.0, 1.5), (2.0, 2.5)])
    for line in payload["lines"]:
        for word in line["words"]:
            word["start"], word["end"] = next(times)
    response = put(client, song_id, payload)
    assert response.status_code == 200, response.text
    project = library.read(library.songs_dir() / song_id / "project.json")
    assert (project["status"], project["reviewed"]) == ("ready", True)
    shown = client.get(f"/api/player/songs/{song_id}").json()
    assert shown["playable"] and not shown["has_voice"] and set(shown["audio"]) == {"source"}
    assert shown["label"] == "Ready"
    source = library.songs_dir() / song_id / "source.wav"
    assert client.get(shown["audio"]["source"]).content == source.read_bytes()


def test_other_devices_are_refused():
    make_song("a")
    remote = TestClient(server.create_app(), base_url=LOCAL, client=("192.168.1.20", 50000))
    for url in ("/editor", "/editor/a", "/api/editor/songs", "/api/editor/songs/a",
                "/api/editor/songs/a/audio/vocals"):
        assert remote.get(url).status_code == 403, url
    assert remote.put("/api/editor/songs/a", json={}).status_code == 403

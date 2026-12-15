import numpy as np
import pytest
import soundfile as sf
from starlette.testclient import TestClient

from karaoke import library
from karaoke.server import app as server

RATE = 44100
# Made-up text; the first word of the second line contains a ZWNJ.
FA = [["سلام", "دنیا"], ["می‌خوام", "بخونم"]]
EN = [["one", "two"], ["three"]]


def tone(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, 0.2 * np.sin(2 * np.pi * 440 * np.arange(RATE) / RATE), RATE)


def song(song_id, title, language, words, status="ready", reviewed=False, audio=("vocals.flac",
                                                                                "instrumental.flac")):
    folder = library.songs_dir() / song_id
    folder.mkdir(parents=True)
    project = library.new_project(title, "Made Up", language, words, status)
    if status == "ready":
        start = iter(range(1, 100))
        timed = [
            {"flagged": False, "words": [{"text": w, "start": (s := next(start)), "end": s + 0.5,
                                          "score": 1.0} for w in line]}
            for line in words
        ]
        project = library.update_timings(project, timed)
    library.write(folder / "project.json", project | {"reviewed": reviewed})
    for name in audio:
        tone(folder / name)
    return folder


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("KARAOKE_HOME", str(tmp_path))
    return TestClient(server.create_app(), base_url="http://127.0.0.1:8765", client=("127.0.0.1", 50000))


def listed(client):
    r = client.get("/api/player/songs")
    assert r.status_code == 200
    return r.json()["songs"]


def test_empty_library(client):
    assert listed(client) == []


def test_list_labels_actions_and_order(client):
    song("s-fa", "bravo", "fa", FA)
    song("s-en", "Charlie", "en", EN, reviewed=True)
    song("s-wait", "alpha", "de", [], status="needs_lyrics", audio=("source.wav",))
    (library.songs_dir() / "s-broken").mkdir()
    (library.songs_dir() / "s-broken" / "project.json").write_text("{not json", encoding="utf-8")
    songs = listed(client)
    assert [s["id"] for s in songs] == ["s-wait", "s-fa", "s-en", "s-broken"]
    got = {s["id"]: (s["label"], s["action"], s["playable"]) for s in songs}
    assert got == {
        "s-wait": ("Needs lyrics", None, False),
        "s-fa": ("Not fixed yet", "lines", True),
        "s-en": ("Ready", "words", True),
        "s-broken": ("Cannot be read", None, False),
    }
    assert set(songs[1]) == {"id", "title", "artist", "language", "dir", "status", "reviewed", "playable",
                             "label", "action"}
    assert client.get("/api/player/songs/s-broken").json()["label"] == "Cannot be read"


@pytest.mark.parametrize("status,label", [("queued", "Queued"), ("processing", "Processing"),
                                          ("failed", "Failed")])
def test_other_status_labels(client, status, label):
    song("s", "t", "en", EN, status=status)
    assert (listed(client)[0]["label"], listed(client)[0]["action"]) == (label, None)


@pytest.mark.parametrize("language,direction", [("fa", "rtl"), ("de", "ltr"), ("en", "ltr")])
def test_direction(client, language, direction):
    song("s", "t", language, EN)
    assert client.get("/api/player/songs/s").json()["dir"] == direction


def test_detail_words_and_modes(client):
    song("s-fa", "a", "fa", FA)
    song("s-ok", "b", "en", EN, reviewed=True)
    detail = client.get("/api/player/songs/s-fa").json()
    assert [[w["text"] for w in line["words"]] for line in detail["lines"]] == FA
    assert set(detail["lines"][0]) == {"start", "end", "flagged", "words"}
    assert set(detail["lines"][0]["words"][0]) == {"text", "start", "end"}
    assert detail["default_mode"] == "lines"
    assert detail["has_voice"] is True
    assert detail["audio"] == {
        "vocals": "/api/player/songs/s-fa/audio/vocals",
        "instrumental": "/api/player/songs/s-fa/audio/instrumental",
    }
    assert client.get("/api/player/songs/s-ok").json()["default_mode"] == "words"


def test_song_without_stems_plays_the_source(client):
    folder = song("s", "t", "en", EN, audio=("source.wav",))
    detail = client.get("/api/player/songs/s").json()
    assert detail["has_voice"] is False and detail["playable"] is True
    assert detail["audio"] == {"source": "/api/player/songs/s/audio/source"}
    r = client.get(detail["audio"]["source"])
    assert r.content == (folder / "source.wav").read_bytes()
    assert r.headers["content-type"].startswith("audio/")


def test_ready_song_without_audio(client):
    song("s", "t", "en", EN, audio=())
    item = listed(client)[0]
    assert (item["label"], item["action"], item["playable"]) == ("Audio missing", None, False)


def test_stem_bytes(client):
    folder = song("s", "t", "en", EN)
    for stem in ("vocals", "instrumental"):
        r = client.get(f"/api/player/songs/s/audio/{stem}")
        assert r.status_code == 200 and r.headers["content-type"] == "audio/flac"
        assert r.content == (folder / f"{stem}.flac").read_bytes()


@pytest.mark.parametrize("path", [
    "/api/player/songs/s/audio/lyrics",
    "/api/player/songs/s/audio/project.json",
    "/api/player/songs/s/audio/source",
    "/api/player/songs/nope",
    "/api/player/songs/nope/audio/vocals",
    "/api/player/songs/a.b",
    "/player/a.b",
    "/player/nope",
    "/api/player/songs/s2/audio/vocals",
])
def test_not_found(client, path):
    song("s", "t", "en", EN)
    song("a.b", "dot", "en", EN)
    song("s2", "no stems", "en", EN, audio=("source.wav",))
    assert client.get(path).status_code == 404


def test_pages(client):
    song("s", "t", "en", EN)
    for path in ("/player", "/player/s"):
        r = client.get(path)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert client.get("/", follow_redirects=False).headers["location"] in ("/player", "/songs")

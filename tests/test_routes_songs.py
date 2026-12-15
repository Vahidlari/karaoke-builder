import httpx
import numpy as np
import pytest
import soundfile as sf
from starlette.testclient import TestClient

from karaoke import download, library
from karaoke.lyrics import lrclib
from karaoke.runners import job
from karaoke.server import app as server
from karaoke.server import routes_songs

LOCAL = "http://127.0.0.1:8765"
LINK = "https://youtube.invalid/watch?v=abc"


def refuse(request):
    raise AssertionError(f"unmocked request: {request.url}")


class NoYDL:
    def __init__(self, options):
        raise AssertionError("unmocked download")


class FakeYDL:
    error = None

    def __init__(self, options):
        self.options = options

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=True):
        if self.error:
            from yt_dlp.utils import DownloadError
            raise DownloadError(self.error)
        path = self.options["outtmpl"].replace("%(ext)s", "wav")
        sf.write(path, np.zeros(3 * 8000), 8000)
        return {"title": "خواننده - ترانه (موزیک ویدیو)", "duration": 3.0,
                "requested_downloads": [{"filepath": path}]}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KARAOKE_HOME", str(tmp_path))
    monkeypatch.setenv("KARAOKE_RUNNER", "fake")
    monkeypatch.delenv("KARAOKE_FAKE_FAIL", raising=False)
    monkeypatch.delenv("KARAOKE_LRCLIB_URL", raising=False)
    monkeypatch.setattr(lrclib, "TRANSPORT", httpx.MockTransport(refuse))
    monkeypatch.setattr(download, "YDL_CLASS", NoYDL)
    return tmp_path


@pytest.fixture
def app():
    return server.create_app()


@pytest.fixture
def client(app):
    return TestClient(app, base_url=LOCAL, client=("127.0.0.1", 50000), headers={"Origin": LOCAL})


@pytest.fixture
def wav(home):
    sf.write(home / "up.wav", np.zeros(3 * 8000), 8000)
    return (home / "up.wav").read_bytes()


def run(app):
    routes_songs.get_queue(app).run_pending()


def add(client, wav, name="Made Artist - Made Song.wav"):
    r = client.post("/api/songs/upload", files={"file": (name, wav, "audio/wav")})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def body(**changes):
    return {"title": "Made Song", "artist": "Made Artist", "language": "en",
            "lyrics": "one two\nthree four\n", "lrclib_id": None, "source": "typed"} | changes


def confirm(client, song_id, **changes):
    return client.post(f"/api/songs/{song_id}/confirm", json=body(**changes))


def detail(client, song_id):
    r = client.get(f"/api/songs/{song_id}")
    assert r.status_code == 200, r.text
    return r.json()


def rows(client):
    return {s["id"]: s for s in client.get("/api/songs").json()["songs"]}


def actions(row):
    return [(a["kind"], a["label"], a.get("href") or a.get("post")) for a in row["actions"]]


def song_jobs(song_id):
    states = [job.read_job(p.parent) for p in library.jobs_dir().glob("*/job.json")]
    return [s for s in states if s["song_id"] == song_id]


def test_home_and_pages(client, wav):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/songs"
    song_id = add(client, wav)
    for path in ("/songs", "/songs/add", f"/songs/{song_id}/lyrics"):
        r = client.get(path)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/html"), path
    assert client.get("/songs/nope/lyrics").status_code == 404
    r = client.get("/api/songs/nope")
    assert r.status_code == 404 and r.json()["error"]


@pytest.mark.parametrize("headers", [{}, {"Origin": "http://evil.example"}, {"Origin": "null"}])
def test_posts_need_the_same_origin(app, client, wav, headers):
    song_id = add(client, wav)
    other = TestClient(app, base_url=LOCAL, client=("127.0.0.1", 50000), headers=headers)
    before = set(rows(client))
    calls = [
        ("/api/songs", {"json": {"url": LINK}}),
        ("/api/songs/upload", {"files": {"file": ("a.wav", wav, "audio/wav")}}),
        (f"/api/songs/{song_id}/confirm", {"json": body()}),
        (f"/api/songs/{song_id}/draft", {}),
        (f"/api/songs/{song_id}/retry", {}),
        ("/api/cloud/warmup", {}),
        ("/api/cloud/stop", {}),
    ]
    for path, options in calls:
        r = other.post(path, **options)
        assert r.status_code == 403 and "Karaoke page" in r.json()["error"], (path, r.status_code, r.text)
    assert set(rows(client)) == before and song_jobs(song_id) == []
    queue = routes_songs.get_queue(app)
    assert not queue.run_next()


def test_add_a_link(client, monkeypatch):
    monkeypatch.setattr(download, "YDL_CLASS", FakeYDL)
    r = client.post("/api/songs", json={"url": LINK})
    assert r.status_code == 200, r.text
    answer = r.json()
    assert (answer["title"], answer["artist"], answer["language"], answer["warnings"]) == (
        "ترانه", "خواننده", "fa", [])
    d = detail(client, answer["id"])
    assert d["status"] == "needs_lyrics" and d["lyrics"] == "" and d["draft"] is None and d["editable"]
    added = d["added"]
    assert (added["via"], added["url"], added["file_name"], added["duration"]) == ("link", LINK, None, 3.0)
    assert d["search_base"] == "https://www.google.com/search?q="


def test_bad_link_and_failed_download(client, monkeypatch):
    r = client.post("/api/songs", json={"url": "file:///etc/hosts"})
    assert r.status_code == 400 and "Paste a link" in r.json()["error"]
    monkeypatch.setattr(download, "YDL_CLASS", FakeYDL)
    monkeypatch.setattr(FakeYDL, "error", "ERROR: boom")
    r = client.post("/api/songs", json={"url": LINK})
    assert r.status_code == 502
    assert r.json()["error"] == "Download failed: boom. Drop in an audio file instead."
    assert rows(client) == {}
    assert client.post("/api/songs", json={}).status_code == 400


def test_upload(client, wav):
    song_id = add(client, wav)
    d = detail(client, song_id)
    assert (d["status"], d["title"], d["artist"], d["language"]) == (
        "needs_lyrics", "Made Song", "Made Artist", "en")
    assert (d["added"]["via"], d["added"]["file_name"], d["added"]["duration"]) == (
        "file", "Made Artist - Made Song.wav", 3.0)
    assert (library.songs_dir() / song_id / "source.wav").read_bytes() == wav


def test_upload_refusals(client, wav, monkeypatch):
    r = client.post("/api/songs/upload", files={"file": ("notes.txt", b"x", "text/plain")})
    assert r.status_code == 400 and r.json()["error"]
    assert client.post("/api/songs/upload", data={"file": "text"}).status_code == 400
    monkeypatch.setattr(routes_songs, "UPLOAD_LIMIT", 10)
    monkeypatch.setattr(routes_songs, "UPLOAD_SLACK", 10)
    r = client.post("/api/songs/upload", files={"file": ("a.wav", wav, "audio/wav")})
    assert r.status_code == 413
    assert rows(client) == {}


def test_file_goes_to_ready(app, client, wav):
    song_id = add(client, wav)
    assert detail(client, song_id)["status"] == "needs_lyrics"
    r = confirm(client, song_id)
    assert r.status_code == 200 and r.json() == {"status": "queued", "position": 0}
    assert rows(client)[song_id]["status"] == "queued"
    run(app)
    d = detail(client, song_id)
    assert d["status"] == "ready" and d["lyrics"] == "one two\nthree four"
    assert d["timeline"]["minutes_add_to_ready"] is not None
    assert d["timeline"]["confirmed_at"] and d["timeline"]["ready_at"]
    project = library.read(job.project_path(song_id))
    assert project["lyrics_source"] == "typed" and project["added"]["via"] == "file"
    [played] = client.get("/api/player/songs").json()["songs"]
    assert played["playable"]


def test_lookup_failure_still_allows_pasting(app, client, wav, monkeypatch):
    def down(request):
        raise httpx.ConnectError("no network")

    monkeypatch.setattr(lrclib, "TRANSPORT", httpx.MockTransport(down))
    song_id = add(client, wav)
    r = client.get(f"/api/songs/{song_id}/lrclib", params={"title": "Made Song"})
    assert r.status_code == 200 and r.json()["results"] == [] and r.json()["error"]
    assert confirm(client, song_id).status_code == 200
    assert rows(client)[song_id]["status"] == "queued"
    run(app)
    assert detail(client, song_id)["status"] == "ready"


def test_lookup_of_an_unknown_song_makes_no_request(client):
    assert client.get("/api/songs/nope/lrclib").status_code == 404


def lrclib_hit(monkeypatch):
    hit = {"id": 7, "trackName": "Made Song", "artistName": "Made Artist", "duration": 3.0,
           "instrumental": False, "syncedLyrics": "[00:00.50] one two\n[00:01.50] three four\n"}
    monkeypatch.setattr(lrclib, "TRANSPORT",
                        httpx.MockTransport(lambda r: httpx.Response(200, json=[hit])))


def test_nothing_starts_before_looks_right(app, client, wav, monkeypatch):
    lrclib_hit(monkeypatch)
    song_id = add(client, wav)
    r = client.get(f"/api/songs/{song_id}/lrclib")
    [result] = r.json()["results"]
    assert result == {"id": 7, "track": "Made Song", "artist": "Made Artist", "album": "", "duration": 3.0,
                      "synced": True, "language": "en", "text": "one two\nthree four"}
    detail(client, song_id)
    rows(client)
    assert song_jobs(song_id) == [] and routes_songs.get_queue(app).pending() == []
    assert client.get("/api/cloud").json()["pending"] == []
    assert confirm(client, song_id).status_code == 200
    [made] = song_jobs(song_id)
    assert made["kind"] == "make"


@pytest.mark.parametrize("lyrics, want", [
    ("one two\nthree four", [0.5, 1.5]), ("one two", None),
])
def test_line_times_from_lrclib(client, wav, monkeypatch, lyrics, want):
    lrclib_hit(monkeypatch)
    song_id = add(client, wav)
    client.get(f"/api/songs/{song_id}/lrclib")
    assert confirm(client, song_id, lyrics=lyrics, lrclib_id=7, source="lrclib").status_code == 200
    [made] = song_jobs(song_id)
    sent = (library.jobs_dir() / made["id"] / "input" / "lyrics.json").read_text(encoding="utf-8")
    assert __import__("json").loads(sent).get("line_starts") == want


def test_draft_only_on_request(app, client, wav):
    song_id = add(client, wav)
    assert song_jobs(song_id) == []
    r = client.post(f"/api/songs/{song_id}/draft")
    assert r.status_code == 200, r.text
    [made] = song_jobs(song_id)
    assert made["kind"] == "draft"
    assert client.post(f"/api/songs/{song_id}/draft").status_code == 409
    d = detail(client, song_id)
    assert d["drafting"] and d["detail"] == "Draft is being made…"
    run(app)
    d = detail(client, song_id)
    assert d["draft"].strip() == "made up draft line" and not d["drafting"] and d["detail"] == "Draft ready"
    assert confirm(client, song_id, lyrics=d["draft"], source="draft").status_code == 200
    run(app)
    kinds = sorted((s["kind"], tuple(s["stages"])) for s in song_jobs(song_id))
    assert kinds == [("draft", ("separate", "transcribe")), ("make", ("align",))]
    assert client.post(f"/api/songs/{song_id}/draft").status_code == 409


def test_confirm_refusals_and_edit_of_a_ready_song(app, client, wav):
    song_id = add(client, wav)
    for changes in ({"lyrics": "  \n "}, {"language": "xx"}, {"source": "other"}):
        r = confirm(client, song_id, **changes)
        assert r.status_code == 400 and r.json()["error"], changes
    assert song_jobs(song_id) == []
    assert confirm(client, song_id).status_code == 200
    r = confirm(client, song_id)
    assert r.status_code == 409 and r.json()["error"] == "This song is being made or is already fixed."
    run(app)
    assert detail(client, song_id)["editable"]
    assert confirm(client, song_id, lyrics="five six", title="").status_code == 200
    stages = sorted(s["stages"] for s in song_jobs(song_id))
    assert stages == [["align"], ["separate", "align"]]
    run(app)
    d = detail(client, song_id)
    assert d["lyrics"] == "five six" and d["title"] == "Made Song"
    path = job.project_path(song_id)
    library.write(path, library.read(path) | {"reviewed": True})
    assert confirm(client, song_id).status_code == 409
    assert not detail(client, song_id)["editable"]


def test_list_rows(app, client, wav, monkeypatch):
    fresh = add(client, wav, "a fresh.wav")
    ready = add(client, wav, "b ready.wav")
    fixed = add(client, wav, "c fixed.wav")
    broken = add(client, wav, "d failed.wav")
    for song_id in (ready, fixed):
        confirm(client, song_id)
    run(app)
    path = job.project_path(fixed)
    library.write(path, library.read(path) | {"reviewed": True})
    monkeypatch.setenv("KARAOKE_FAKE_FAIL", "align")
    confirm(client, broken)
    run(app)
    waiting = add(client, wav, "e waiting.wav")
    later = add(client, wav, "f later.wav")
    confirm(client, waiting)
    confirm(client, later)
    listed = client.get("/api/songs").json()
    assert [s["id"] for s in listed["songs"]] == [fresh, ready, fixed, broken, waiting, later]
    assert listed["cloud"]["runner"] == "fake"
    by = {s["id"]: s for s in listed["songs"]}
    assert (by[fresh]["label"], by[fresh]["detail"]) == ("Needs lyrics", "")
    assert actions(by[fresh]) == [("find", "Find", f"/songs/{fresh}/lyrics?find=1"),
                                  ("paste", "Paste", f"/songs/{fresh}/lyrics")]
    assert (by[ready]["label"], by[ready]["detail"]) == ("Not fixed yet", "")
    assert actions(by[ready]) == [("play", "Play line by line", f"/player/{ready}?mode=lines"),
                                  ("edit", "Edit lyrics", f"/songs/{ready}/lyrics")]
    assert actions(by[fixed]) == [("play", "Play", f"/player/{fixed}?mode=words")]
    assert by[broken]["label"] == "Failed" and "stage align" in by[broken]["detail"]
    assert actions(by[broken]) == [("retry", "Retry", f"/api/songs/{broken}/retry"),
                                   ("edit", "Edit lyrics", f"/songs/{broken}/lyrics")]
    assert (by[waiting]["detail"], by[later]["detail"]) == ("Next", "1 song before it")
    assert actions(by[waiting]) == []
    assert not [a for s in listed["songs"] for a in s["actions"] if a["kind"] == "fix"]


def test_row_without_audio_or_readable_project(client, wav):
    song_id = add(client, wav)
    path = job.project_path(song_id)
    library.write(path, library.read(path) | {"status": "ready"})
    assert rows(client)[song_id]["label"] == "Audio missing" and rows(client)[song_id]["actions"] == []
    path.write_text("{", encoding="utf-8")
    assert rows(client)[song_id]["label"] == "Cannot be read" and rows(client)[song_id]["actions"] == []
    assert confirm(client, song_id).status_code == 409


@pytest.mark.parametrize("elapsed, estimate, want", [
    (10, 150, "Timing the words… about 3 min left"),
    (200, 150, "Timing the words… 3 min so far"),
    (10, None, "Timing the words… 0 min so far"),
])
def test_processing_detail(elapsed, estimate, want):
    current = {"stage": "Timing the words", "elapsed_s": elapsed}
    assert routes_songs.progress_text(current, estimate) == want


def test_retry(app, client, wav, monkeypatch):
    song_id = add(client, wav)
    assert client.post(f"/api/songs/{song_id}/retry").status_code == 409
    monkeypatch.setenv("KARAOKE_FAKE_FAIL", "align")
    confirm(client, song_id)
    run(app)
    monkeypatch.delenv("KARAOKE_FAKE_FAIL")
    assert client.post(f"/api/songs/{song_id}/retry").status_code == 200
    run(app)
    assert detail(client, song_id)["status"] == "ready"
    monkeypatch.setenv("KARAOKE_FAKE_FAIL", "align")
    confirm(client, song_id)
    run(app)
    path = job.project_path(song_id)
    library.write(path, library.read(path) | {"status": "ready"})  # as after tapping by hand
    assert client.post(f"/api/songs/{song_id}/retry").status_code == 409
    library.write(path, library.read(path) | {"status": "failed"})
    for made in song_jobs(song_id):
        job.write_job(library.jobs_dir() / made["id"], made | {"queue": False})
    assert client.post(f"/api/songs/{song_id}/retry").status_code == 409


def test_cloud(app, client, wav):
    assert client.get("/api/cloud").json()["state"] == "not_started"
    assert client.post("/api/cloud/warmup").status_code == 200
    run(app)
    assert client.get("/api/cloud").json()["state"] == "ready"
    assert client.post("/api/cloud/stop").status_code == 200
    run(app)
    assert client.get("/api/cloud").json()["state"] == "stopped"
    queue = routes_songs.get_queue(app)
    queue._current = {"job": "x", "song_id": None, "kind": "doctor", "dir": library.jobs_dir(),
                      "began": 0.0}
    r = client.post("/api/cloud/stop")
    assert r.status_code == 409 and r.json()["error"]


def test_lifespan_runs_and_closes_the_worker(app, wav):
    with TestClient(app, base_url=LOCAL, client=("127.0.0.1", 50000), headers={"Origin": LOCAL}) as live:
        queue = app.state.songs_queue
        assert queue.thread.is_alive()
        song_id = add(live, wav)
        confirm(live, song_id)
        import time
        deadline = time.monotonic() + 20
        while detail(live, song_id)["status"] != "ready":
            assert time.monotonic() < deadline
            time.sleep(0.05)
    assert not queue.thread.is_alive()

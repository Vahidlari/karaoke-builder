"""Phone routes: what another device may and may not do. Made-up text only."""

import pytest
from starlette.testclient import TestClient

from karaoke import library
from karaoke.server import app as server
from karaoke.server import routes_phone

LOCAL = "http://127.0.0.1:8765"
LAN = "http://192.168.1.10:8765"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KARAOKE_HOME", str(tmp_path))
    monkeypatch.setattr(routes_phone, "lan_address", lambda: "192.168.1.10")
    folder = library.songs_dir() / "a"
    folder.mkdir(parents=True)
    library.write(folder / "project.json", library.new_project("made up", "", "fa", [["سلام"]], "ready"))
    return tmp_path


@pytest.fixture
def app():
    return server.create_app()


@pytest.fixture
def tv(app):
    return TestClient(app, base_url=LOCAL, client=("127.0.0.1", 50000))


@pytest.fixture
def phone(app):
    return TestClient(app, base_url=LAN, client=("192.168.1.20", 50000))


def token(tv):
    return tv.get("/api/phone/info").json()["url"].split("?t=")[1]


def test_without_the_token_the_phone_is_refused(tv, phone):
    tv.post("/api/phone/state", json={"song_id": "a", "playing": True})
    for query in ("", "?t=wrong", "?t=%D8%B3"):
        for path in ("/phone", "/phone/api/state"):
            response = phone.get(path + query)
            assert response.status_code == 403, path + query
            assert "سلام" not in response.text
    assert phone.get("/phone", params={"t": token(tv)}).status_code == 200


def test_the_phone_can_only_read_what_is_under_phone(tv, phone):
    good = {"t": token(tv)}
    for url in ("/api/phone/info", "/api/phone/qr.svg", "/player", "/api/player/songs/a", "/editor",
                "/api/songs", "/static/phone.js"):
        assert phone.get(url, params=good).status_code == 403, url
    assert phone.post("/api/phone/state", json={"song_id": "a"}).status_code == 403
    for url in ("/phone", "/phone/api/state"):
        assert phone.post(url, params=good, json={}).status_code == 405, url
    for name in routes_phone.FILES:
        assert phone.get(f"/phone/static/{name}").status_code == 200, name
    for name in ("editor.js", "player.js", "..%2Fserver%2Fapp.py"):
        assert phone.get(f"/phone/static/{name}").status_code in (400, 404), name


def test_state_follows_the_tv(tv, phone, monkeypatch):
    now = [100.0]
    monkeypatch.setattr(routes_phone.time, "monotonic", lambda: now[0])
    good = {"t": token(tv)}

    def state(**more):
        return phone.get("/phone/api/state", params=good | more).json()

    assert state() == {"song": None}
    playing = {"song_id": "a", "position": 3, "playing": True}
    assert tv.post("/api/phone/state", json=playing).status_code == 200
    now[0] += 2
    first = state()
    assert (first["position"], first["playing"], first["mode"]) == (5.0, True, "words")
    assert first["lyrics"]["dir"] == "rtl" and first["lyrics"]["lines"][0]["words"][0]["text"] == "سلام"
    assert set(first["lyrics"]) == {"title", "language", "dir", "lines"}
    assert "lyrics" not in state(have=first["song"])

    tv.post("/api/phone/state", json={"song_id": "a", "position": 7, "playing": False, "mode": "lines"})
    now[0] += 3
    assert (state()["position"], state()["playing"], state()["mode"]) == (7.0, False, "lines")
    now[0] += 3  # no news for too long
    assert state() == {"song": None}
    for gone in ({"song_id": None}, {"song_id": "nope"}, {"song_id": "../a"}):
        tv.post("/api/phone/state", json=gone)
        assert state() == {"song": None}, gone


def test_publishing_and_the_qr_code(tv):
    bad = tv.post("/api/phone/state", json={}, headers={"origin": "http://karaoke.example"})
    assert bad.status_code == 403
    assert tv.post("/api/phone/state", json={"mode": "x"}).status_code == 422
    assert tv.get("/api/phone/info").json()["url"].startswith("http://192.168.1.10:8765/phone?t=")
    code = tv.get("/api/phone/qr.svg")
    assert code.headers["content-type"].startswith("image/svg") and b"<svg" in code.content

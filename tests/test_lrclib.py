import httpx
import pytest

from karaoke.lyrics import lrclib


def refuse(request):
    raise AssertionError(f"unmocked request: {request.url}")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(lrclib, "TRANSPORT", httpx.MockTransport(refuse))
    monkeypatch.delenv("KARAOKE_LRCLIB_URL", raising=False)


def use(monkeypatch, handler):
    seen = []

    def record(request):
        seen.append(request)
        return handler(request)

    monkeypatch.setattr(lrclib, "TRANSPORT", httpx.MockTransport(record))
    return seen


def hit(**changes):
    return {"id": 1, "trackName": "Made Song", "artistName": "Made Artist", "albumName": "",
            "duration": 100.0, "instrumental": False, "plainLyrics": "one two\n\n three \n",
            "syncedLyrics": None} | changes


def test_parse_lrc():
    text = ("[ar:Someone]\n[offset:+100]\n[01:02.500]d\n[00:05.00][00:01] a \n[01:02]b\n"
            "[01:02.5]c\n[01:02.50]c2\nno tag\n")
    assert lrclib.parse_lrc(text) == [
        (1.0, "a"), (5.0, "a"), (62.0, "b"), (62.5, "d"), (62.5, "c"), (62.5, "c2")]


def test_search_request(monkeypatch):
    seen = use(monkeypatch, lambda r: httpx.Response(200, json=[hit()]))
    [found] = lrclib.search("Made Song", "Made Artist")
    [request] = seen
    assert request.url.path == "/api/search" and request.url.host == "lrclib.net"
    assert dict(request.url.params) == {"track_name": "Made Song", "artist_name": "Made Artist"}
    assert set(request.headers) <= {"host", "user-agent", "accept", "accept-encoding", "connection"}
    assert request.headers["user-agent"] == lrclib.USER_AGENT and "@" not in lrclib.USER_AGENT
    assert found.id == 1 and found.duration == 100.0


def test_empty_answer_tries_q_once(monkeypatch):
    seen = use(monkeypatch, lambda r: httpx.Response(200, json=[]))
    assert lrclib.search("Made Song", "Made Artist") == []
    assert [dict(r.url.params) for r in seen] == [
        {"track_name": "Made Song", "artist_name": "Made Artist"}, {"q": "Made Song Made Artist"}]


def test_base_url_from_the_environment(monkeypatch):
    monkeypatch.setenv("KARAOKE_LRCLIB_URL", "http://127.0.0.1:1")
    seen = use(monkeypatch, lambda r: httpx.Response(200, json=[hit()]))
    lrclib.search("Made Song")
    assert seen[0].url.host == "127.0.0.1" and dict(seen[0].url.params) == {"track_name": "Made Song"}


def connect_error(request):
    raise httpx.ConnectError("no network")


def timeout(request):
    raise httpx.ReadTimeout("slow")


@pytest.mark.parametrize("handler", [
    connect_error, timeout, lambda r: httpx.Response(500), lambda r: httpx.Response(404, json={}),
    lambda r: httpx.Response(200, json={"not": "a list"}), lambda r: httpx.Response(200, text="<html>"),
])
def test_lookup_failures(monkeypatch, handler):
    use(monkeypatch, handler)
    with pytest.raises(lrclib.LookupFailed, match="paste the lyrics"):
        lrclib.search("Made Song")


def test_candidates(monkeypatch):
    synced = "[00:01.00] سلام دنیا\n[00:02.00]\n[00:03.00] ♪\n[00:04.00] دنیا\n"
    hits = [hit(id=1, instrumental=True), hit(id=2, plainLyrics=None), hit(id=3, syncedLyrics=synced),
            hit(id=4)]
    use(monkeypatch, lambda r: httpx.Response(200, json=hits))
    first, second = lrclib.search("Made Song")
    assert (first.id, first.synced, first.lines, first.starts, first.language) == (
        3, True, ["سلام دنیا", "دنیا"], [1.0, 4.0], "fa")
    assert first.text == "سلام دنیا\nدنیا"
    assert (second.id, second.synced, second.lines, second.starts, second.language) == (
        4, False, ["one two", "three"], None, "en")


def candidate(ident=1, duration=100.0, starts=(1.0, 4.0), lines=("one two", "three")):
    return lrclib.Candidate(ident, "t", "a", "", duration, starts is not None, list(lines),
                            None if starts is None else list(starts), "en")


def test_rank():
    items = [candidate(1, 100.0, None), candidate(2, 130.0), candidate(3, 101.0), candidate(4, None),
             candidate(5, 90.0, None), candidate(6, 200.0), candidate(7, 100.0, None)]
    assert [c.id for c in lrclib.rank(items, 100.0)] == [3, 2, 6, 4, 1]
    assert [c.id for c in lrclib.rank(items, None)] == [2, 3, 4, 6, 1]


def test_line_starts():
    text = "one two\nthree\n"
    assert lrclib.line_starts_for(text, "en", candidate(), 101.9) == [1.0, 4.0]


@pytest.mark.parametrize("text, chosen, duration", [
    ("one two\n", candidate(), 100.0),
    ("one\ntwo\nthree", candidate(), 100.0),
    ("one\ntwo", candidate(), 102.5),
    ("one\ntwo", candidate(), None),
    ("one\ntwo", candidate(duration=None), 100.0),
    ("one\ntwo", candidate(starts=None), 100.0),
    ("one\ntwo", candidate(starts=(4.0, 4.0)), 100.0),
    ("one\ntwo", candidate(starts=(4.0, 1.0)), 100.0),
    ("one\ntwo", candidate(starts=(1.0, 100.0)), 100.0),
    ("one\ntwo", None, 100.0),
])
def test_line_starts_refused(text, chosen, duration):
    assert lrclib.line_starts_for(text, "en", chosen, duration) is None


def test_main_prints_counts_only(monkeypatch, tmp_path, capsys):
    synced = "[00:01.00] secretword here\n"

    def handler(request):
        name = request.url.params.get("track_name", "")
        return httpx.Response(200, json=[hit(syncedLyrics=synced)] if name == "Made Song" else [])

    use(monkeypatch, handler)
    songs = tmp_path / "songs.txt"
    songs.write_text("Made Song | Made Artist\n\nMissing | Nobody\n", encoding="utf-8")
    assert lrclib.main(["--list", str(songs)]) == 0
    out = capsys.readouterr().out
    assert "found=1 synced=yes duration=100" in out and "found=0 synced=no" in out
    assert "found 1 of 2, with line times 1" in out
    assert "secretword" not in out and "one two" not in out


def test_main_blocked(monkeypatch, capsys):
    use(monkeypatch, connect_error)
    assert lrclib.main(["Made Song", "Made Artist"]) == 3
    assert capsys.readouterr().out.startswith("BLOCKED: ")

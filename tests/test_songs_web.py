import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "karaoke" / "web"
PAGES = {"songs.html": "songs.js", "songs_add.html": "songs_add.js", "songs_lyrics.html": "songs_lyrics.js"}


class Tags(HTMLParser):
    def __init__(self, name):
        super().__init__()
        self.tags, self.script_bodies, self.text = [], [], {}
        self._open = None
        self.feed((WEB / name).read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        self._open = (tag, attrs.get("id"))

    def handle_endtag(self, tag):
        self._open = None

    def handle_data(self, data):
        if self._open and data.strip():
            if self._open[0] == "script":
                self.script_bodies.append(data)
            self.text[self._open[1]] = data.strip()

    def by_id(self, ident):
        [found] = [(t, a) for t, a in self.tags if a.get("id") == ident]
        return found


@pytest.mark.parametrize("page", PAGES)
def test_markup_fits_the_csp(page):
    parsed = Tags(page)
    assert not parsed.script_bodies
    for tag, attrs in parsed.tags:
        assert "style" not in attrs and tag != "style", tag
        assert not [a for a in attrs if a.startswith("on")], (tag, attrs)
        assert tag != "script" or (attrs.get("src") and attrs.get("type") != "module")
        for url in (attrs.get("src"), attrs.get("href")):
            if url is None:
                continue
            assert url == "/" or url.startswith(("/static/", "/songs", "/player")), url
            if url.startswith("/static/"):
                assert (WEB / url.removeprefix("/static/")).is_file(), url
    assert any(t == "meta" and a.get("charset") == "utf-8" for t, a in parsed.tags)
    assert parsed.by_id("keys")[0] == "dl" and "hidden" not in parsed.by_id("keys")[1]


@pytest.mark.parametrize("page", PAGES)
def test_script_order(page):
    scripts = [a["src"] for t, a in Tags(page).tags if t == "script"]
    assert scripts == ["/static/common.js", "/static/songs_core.js", f"/static/{PAGES[page]}"]


def test_add_page():
    parsed = Tags("songs_add.html")
    assert parsed.by_id("link")[1]["type"] == "url"
    file_input = parsed.by_id("file")[1]
    assert file_input["type"] == "file" and "audio/*" in file_input["accept"]


def test_lyrics_page():
    parsed = Tags("songs_lyrics.html")
    lyrics = parsed.by_id("lyrics")[1]
    assert lyrics["dir"] == "auto" and lyrics["spellcheck"] == "false"
    assert [a["value"] for t, a in parsed.tags if t == "option"] == ["fa", "de", "en"]
    assert parsed.text["confirm"] == "Looks right – make karaoke"
    assert "href" not in parsed.by_id("search")[1]
    assert parsed.by_id("search")[1]["rel"] == "noopener noreferrer"


def test_css():
    css = (WEB / "songs.css").read_text(encoding="utf-8")
    assert re.search(r":lang\(fa\)[^{}]*\{[^}]*Geeza Pro", css)
    assert "letter-spacing" not in css

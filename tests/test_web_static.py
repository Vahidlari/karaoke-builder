import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "karaoke" / "web"
FILES = sorted(p for p in WEB.rglob("*") if p.is_file())
PAGES = [WEB / "player.html", WEB / "player_list.html"]


class Tags(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.tags, self.script_bodies, self._in_script = [], [], False
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        self._in_script = tag == "script"

    def handle_endtag(self, tag):
        self._in_script = False

    def handle_data(self, data):
        if self._in_script and data.strip():
            self.script_bodies.append(data)


def test_the_web_files_exist():
    assert {p.name for p in FILES} >= {
        "common.css", "common.js", "player.html", "player.css", "player.js", "player_core.js",
        "player_list.html", "player_list.js",
    }


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_nothing_from_another_host(path):
    text = path.read_text(encoding="utf-8")
    assert "http://" not in text and "https://" not in text
    assert not re.search(r"//[A-Za-z0-9]", text)


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_page_markup_fits_the_csp(page):
    parsed = Tags(page)
    assert not parsed.script_bodies
    for tag, attrs in parsed.tags:
        assert "style" not in attrs and tag != "style", tag
        assert not [a for a in attrs if a.startswith("on")], (tag, attrs)
        assert tag != "script" or (attrs.get("src") and attrs.get("type") != "module")
        for url in (attrs.get("src"), attrs.get("href")):
            if url is None:
                continue
            assert url in ("/", "/songs") or url.startswith(("/static/", "/player")), url
            if url.startswith("/static/"):
                assert (WEB / url.removeprefix("/static/")).is_file(), url
    assert any(tag == "meta" and attrs.get("charset") == "utf-8" for tag, attrs in parsed.tags)


def test_voice_slider_starts_off():
    [voice] = [a for t, a in Tags(WEB / "player.html").tags if a.get("id") == "voice"]
    assert (voice["type"], voice["min"], voice["max"], voice["value"], voice["autocomplete"]) == (
        "range", "0", "1", "0", "off")


def test_script_order():
    scripts = [a["src"] for t, a in Tags(WEB / "player.html").tags if t == "script"]
    assert scripts == ["/static/common.js", "/static/player_core.js", "/static/player.js"]


def test_css_direction_and_persian_font():
    css = (WEB / "player.css").read_text(encoding="utf-8")
    assert re.search(r'\[dir="rtl"\][^{}]*\{[^}]*--fill-dir:\s*to left', css)
    assert re.search(r'\[dir="ltr"\][^{}]*\{[^}]*--fill-dir:\s*to right', css)
    assert re.search(r":lang\(fa\)[^{}]*\{[^}]*Geeza Pro", css)
    assert "letter-spacing" not in css

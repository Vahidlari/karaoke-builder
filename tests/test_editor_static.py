import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "karaoke" / "web"
PAGES = [WEB / "editor.html", WEB / "editor_list.html"]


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

    def by_id(self, ident):
        [found] = [(t, a) for t, a in self.tags if a.get("id") == ident]
        return found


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
            assert url == "/" or url.startswith(("/static/", "/editor", "/player")), url
            if url.startswith("/static/"):
                assert (WEB / url.removeprefix("/static/")).is_file(), url
    assert any(tag == "meta" and attrs.get("charset") == "utf-8" for tag, attrs in parsed.tags)


def test_script_order():
    def scripts(page):
        return [a["src"] for t, a in Tags(WEB / page).tags if t == "script"]

    assert scripts("editor.html") == ["/static/common.js", "/static/editor_core.js", "/static/editor.js"]
    assert scripts("editor_list.html") == ["/static/common.js", "/static/editor_list.js"]


def test_editor_controls():
    page = Tags(WEB / "editor.html")
    assert page.by_id("audio")[0] == "audio"
    assert page.by_id("wave")[0] == "canvas"
    for ident in ("blocks", "lines", "play", "slow", "tap-all", "shift-down", "shift-up", "undo", "save",
                  "help-list", "help-close", "linebar", "line-edit", "line-before", "line-after", "line-copy",
                  "line-paste", "line-delete", "line-form", "line-text", "line-cancel", "line-countdown",
                  "text-direction"):
        page.by_id(ident)
    assert page.by_id("snap")[1]["type"] == "checkbox"
    assert any("help-button" in a.get("class", "").split() for _, a in page.tags)
    assert "hidden" not in page.by_id("keys")[1]
    assert "hidden" in page.by_id("help")[1]


def test_css_persian_font():
    css = (WEB / "editor.css").read_text(encoding="utf-8")
    assert re.search(r":lang\(fa\)[^{}]*\{[^}]*Geeza Pro", css)
    assert "letter-spacing" not in css


def test_nothing_from_another_host():
    files = sorted(WEB.glob("editor*"))
    assert len(files) == 6
    for path in files:
        text = path.read_text(encoding="utf-8")
        assert "http://" not in text and "https://" not in text, path.name
        assert not re.search(r"//[A-Za-z0-9]", text), path.name

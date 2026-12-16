import numpy as np
import pytest
import soundfile as sf
from yt_dlp.utils import DownloadError

from karaoke import download


class FakeYDL:
    """Writes download.<ext> where the options point, like yt-dlp. No network."""

    ext = "webm"
    info = {"title": "Made Artist - Made Song (Official Video)", "duration": 12.5}
    error = None
    write = True
    seen = []

    def __init__(self, options):
        self.options = options
        FakeYDL.seen.append(options)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=True):
        if self.error:
            raise DownloadError(self.error)
        self.options["logger"].warning("made up warning")
        path = self.options["outtmpl"].replace("%(ext)s", self.ext)
        if self.write:
            if self.ext == "wav":
                sf.write(path, np.zeros(3 * 8000), 8000)
            else:
                with open(path, "wb") as f:
                    f.write(b"made up bytes")
        return self.info | {"requested_downloads": [{"filepath": path}]}


@pytest.fixture(autouse=True)
def fake_ydl(monkeypatch):
    FakeYDL.seen = []
    monkeypatch.setattr(download, "YDL_CLASS", FakeYDL)
    return FakeYDL


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=abc", "http://youtube.com/watch?v=abc",
    "  https://music.youtube.com/watch?v=abc \n",
])
def test_good_links(url):
    assert download.check_url(url) == url.strip()


@pytest.mark.parametrize("url", ["", "  ", "ftp://x", "file:///etc/hosts", "javascript:alert(1)",
                                 "not a link", "https://", "http://[bad"])
def test_bad_links(url):
    with pytest.raises(download.DownloadFailed, match="Paste a link"):
        download.check_url(url)


@pytest.mark.parametrize("info, want", [
    ({"track": "Made Song", "artists": ["Made Artist", "Other"], "title": "x - y"},
     ("Made Song", "Made Artist")),
    ({"track": "Made Song", "artist": "Made Artist"}, ("Made Song", "Made Artist")),
    ({"title": "Made Artist - Made Song (Official Video)"}, ("Made Song", "Made Artist")),
    ({"title": "Made Artist – Made Song [4K] (Lyrics)"}, ("Made Song", "Made Artist")),
    ({"title": "خواننده - ترانه (موزیک ویدیو)"}, ("ترانه", "خواننده")),
    ({"title": "Only Title", "uploader": "Someone - Topic"}, ("Only Title", "Someone")),
    ({"title": "Only Title (Live)", "uploader": "Channel"}, ("Only Title (Live)", "")),
    ({}, ("", "")),
])
def test_guess_title_artist(info, want):
    assert download.guess_title_artist(info) == want


def test_guess_from_filename():
    assert download.guess_from_filename("Made Artist - Made Song.mp3") == ("Made Song", "Made Artist")
    assert download.guess_from_filename("ترانه ۱.wav") == ("ترانه ۱", "")


@pytest.mark.parametrize("text, want", [("سلام دنیا", "fa"), ("Über alles", "de"), ("hello", "en"),
                                        ("Made سلام", "fa"), ("", "en")])
def test_guess_language(text, want):
    assert download.guess_language(text) == want


def test_fetch_options_and_result(tmp_path):
    got = download.fetch("https://example.invalid/x", tmp_path)
    [options] = FakeYDL.seen
    logger = options.pop("logger")
    assert options == {
        "format": "bestaudio/best", "outtmpl": f"{tmp_path}/download.%(ext)s", "noplaylist": True,
        "quiet": True, "noprogress": True, "socket_timeout": 30, "retries": 3,
        "max_filesize": 300 * 1024 * 1024, "postprocessors": [], "source_address": "0.0.0.0",
    }
    assert logger is not None
    assert not {"cookiefile", "cookiesfrombrowser", "username", "password", "usenetrc"} & set(options)
    assert (got.path, got.title, got.artist, got.duration, got.warnings) == (
        tmp_path / "download.webm", "Made Song", "Made Artist", 12.5, ["made up warning"])


def test_download_error_is_cleaned(tmp_path, monkeypatch):
    monkeypatch.setattr(FakeYDL, "error", "\x1b[0;31mERROR:\x1b[0m boom")
    with pytest.raises(download.DownloadFailed) as error:
        download.fetch("https://example.invalid/x", tmp_path)
    assert str(error.value) == "boom"


def test_no_file_is_a_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(FakeYDL, "write", False)
    with pytest.raises(download.DownloadFailed, match="no audio file"):
        download.fetch("https://example.invalid/x", tmp_path)


def test_duration_falls_back_to_the_file(tmp_path, monkeypatch):
    monkeypatch.setattr(FakeYDL, "ext", "wav")
    monkeypatch.setattr(FakeYDL, "info", {"title": "t", "duration": None})
    assert download.fetch("https://example.invalid/x", tmp_path).duration == pytest.approx(3.0)


def test_main_prints_and_deletes(capsys):
    assert download.main(["https://example.invalid/x"]) == 0
    out = capsys.readouterr().out
    assert "WARNING: made up warning" in out and "Made Song" in out and "webm" in out
    [options] = FakeYDL.seen
    assert not list(__import__("pathlib").Path(options["outtmpl"]).parent.glob("*"))


def test_main_failure(capsys, monkeypatch):
    monkeypatch.setattr(FakeYDL, "error", "ERROR: boom")
    assert download.main(["https://example.invalid/x"]) == 1
    assert capsys.readouterr().out.strip() == "FAILED: boom"

"""Get a song's audio from a link with yt-dlp (no ffmpeg), and guess what it is.

`python -m karaoke.download URL` tries one link and deletes the file again.
"""

import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import soundfile as sf

YDL_CLASS = None  # tests put a stand-in here; None means yt_dlp.YoutubeDL
MAX_BYTES = 300 * 1024 * 1024

ARABIC = re.compile("[؀-ۿﭐ-﷿ﹰ-﻿]")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
DASH = re.compile(" [-–—] ")
TRAILING_GROUP = re.compile(r"\s*[\(\[]([^()\[\]]*)[\)\]]\s*$")
NOISE = ("official", "video", "audio", "lyric", "music", "visualizer", "hd", "4k", "موزیک", "ویدیو",
         "ویدئو", "متن")


class DownloadFailed(Exception):
    pass


@dataclass
class Download:
    path: Path
    title: str
    artist: str
    duration: float | None
    warnings: list


class _Collector:
    """The logger yt-dlp writes to: warnings are kept, the rest is dropped."""

    def __init__(self):
        self.warnings = []

    def debug(self, message):
        pass

    def info(self, message):
        pass

    def warning(self, message):
        self.warnings.append(ANSI.sub("", str(message)))

    def error(self, message):
        pass


def check_url(text):
    url = text.strip()
    try:
        parts = urlsplit(url)
        good = parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        good = False
    if not good:
        raise DownloadFailed("Paste a link that starts with https://")
    return url


def _message(error):
    return ANSI.sub("", str(error)).strip().removeprefix("ERROR: ")[:300]


def audio_duration(path):
    """Seconds, or None when libsndfile cannot read the file."""
    try:
        return sf.info(str(path)).duration
    except (sf.LibsndfileError, OSError):
        return None


def fetch(url, dest_dir, ydl_class=None):
    """Download the best audio of one link into `dest_dir`. No account, no cookies."""
    import yt_dlp

    collector = _Collector()
    options = {
        "format": "bestaudio/best",
        "outtmpl": f"{dest_dir}/download.%(ext)s",
        "noplaylist": True,
        # IPv4 only: a dead IPv6 route stalls every request, and mixing the two can get HTTP 403.
        "source_address": "0.0.0.0",
        "quiet": True,
        "noprogress": True,
        "logger": collector,
        "socket_timeout": 30,
        "retries": 3,
        "max_filesize": MAX_BYTES,
        "postprocessors": [],
    }
    try:
        with (ydl_class or YDL_CLASS or yt_dlp.YoutubeDL)(options) as ydl:
            info = ydl.extract_info(url, download=True)
    except yt_dlp.utils.DownloadError as error:
        raise DownloadFailed(_message(error)) from error
    info = info or {}
    wanted = (info.get("requested_downloads") or [{}])[0].get("filepath")
    if not wanted or not Path(wanted).is_file():
        raise DownloadFailed("The download gave no audio file (too large, or no audio).")
    title, artist = guess_title_artist(info)
    duration = info.get("duration") or audio_duration(wanted)
    return Download(Path(wanted), title, artist, duration, collector.warnings)


def _clean(text):
    text = text.strip()
    while found := TRAILING_GROUP.search(text):
        if not any(word in found[1].casefold() for word in NOISE):
            break
        text = text[: found.start()].strip()
    return text


def _split(text):
    """("title", "artist") of "artist - title"; the artist is "" without a dash."""
    parts = DASH.split(_clean(text), maxsplit=1)
    if len(parts) == 2:
        return _clean(parts[1]), _clean(parts[0])
    return parts[0], ""


def guess_title_artist(info):
    artist = (info.get("artists") or [None])[0] or info.get("artist") or (info.get("creators") or [None])[0]
    if info.get("track") and artist:
        return _clean(info["track"]), _clean(artist)
    title, artist = _split(info.get("title") or "")
    uploader = info.get("uploader") or ""
    if not artist and uploader.endswith(" - Topic"):
        artist = uploader.removesuffix(" - Topic").strip()
    return title, artist


def guess_from_filename(name):
    return _split(Path(name).stem)


def guess_language(text):
    if ARABIC.search(text):
        return "fa"
    if any(letter in "äöüßÄÖÜ" for letter in text):
        return "de"
    return "en"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: python -m karaoke.download URL")
        return 2
    with tempfile.TemporaryDirectory() as folder:
        try:
            got = fetch(check_url(argv[0]), folder)
        except DownloadFailed as error:
            print(f"FAILED: {error}")
            return 1
        print(f"title: {got.title}")
        print(f"artist: {got.artist}")
        print(f"type: {got.path.suffix.lstrip('.')}")
        print(f"size: {got.path.stat().st_size / 1e6:.1f} MB")
        print(f"duration: {got.duration} s")
        for warning in got.warnings:
            print(f"WARNING: {warning}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

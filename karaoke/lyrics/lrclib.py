"""Look lyrics up on LRCLIB.

`python -m karaoke.lyrics.lrclib "title" "artist"`, or `--list FILE` with `title | artist` lines, prints only
counts, never lyric text.
"""

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import httpx

from karaoke.download import guess_language
from karaoke.lyrics.normalize import tokenize

USER_AGENT = "karaoke-lyrics-lookup/0.1"  # generic on purpose: no personal data, no address
TRANSPORT = None  # tests put an httpx.MockTransport here
FAILED = "LRCLIB could not be reached or answered badly. Search the web and paste the lyrics."
TIMED = re.compile(r"^\s*((?:\[\d+:\d{1,2}(?:[.:]\d{1,3})?\]\s*)+)(.*)$")
TAG = re.compile(r"\[(\d+):(\d{1,2})(?:[.:](\d{1,3}))?\]")


class LookupFailed(Exception):
    pass


@dataclass
class Candidate:
    id: int
    track: str
    artist: str
    album: str
    duration: float | None
    synced: bool
    lines: list
    starts: list | None
    language: str

    @property
    def text(self):
        return "\n".join(self.lines)


def base_url():
    return os.environ.get("KARAOKE_LRCLIB_URL") or "https://lrclib.net"


def parse_lrc(text):
    """(seconds, text) per time tag, sorted by time. `[offset:…]` is ignored, not applied."""
    out = []
    for line in text.splitlines():
        found = TIMED.match(line)
        if not found:
            continue
        for minutes, seconds, fraction in TAG.findall(found[1]):
            at = int(minutes) * 60 + int(seconds) + (float(f"0.{fraction}") if fraction else 0.0)
            out.append((at, found[2].strip()))
    return sorted(out, key=lambda item: item[0])


def _sung(text, language):
    """A timed line with no letter or digit (empty, or only a note sign) is a gap, not a line."""
    return bool(tokenize(text, language)) and any(c.isalnum() for c in text)


def _candidate(item):
    """A Candidate, or None for an instrumental or a result without text."""
    if not isinstance(item, dict) or item.get("instrumental"):
        return None
    synced, plain = item.get("syncedLyrics") or "", item.get("plainLyrics") or ""
    language = guess_language(synced or plain)
    timed = [(at, text) for at, text in parse_lrc(synced) if _sung(text, language)]
    if timed:
        starts, lines = [at for at, _ in timed], [text for _, text in timed]
    else:
        starts, lines = None, [line.strip() for line in plain.splitlines() if line.strip()]
    if not lines:
        return None
    duration = item.get("duration")
    return Candidate(item.get("id"), item.get("trackName") or "", item.get("artistName") or "",
                     item.get("albumName") or "", float(duration) if duration else None, starts is not None,
                     lines, starts, language)


def search(title, artist="", timeout=8.0):
    """At most two requests: by track and artist, then by a free query if that finds nothing."""
    first = {"track_name": title} | ({"artist_name": artist} if artist else {})
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    try:
        with httpx.Client(base_url=base_url(), headers=headers, timeout=timeout,
                          # IPv4 only: a dead IPv6 route costs the connect timeout on every request.
                          transport=TRANSPORT or httpx.HTTPTransport(local_address="0.0.0.0")) as client:
            for params in (first, {"q": f"{title} {artist}".strip()}):
                response = client.get("/api/search", params=params)
                if response.status_code != 200:
                    raise LookupFailed(FAILED)
                found = response.json()
                if not isinstance(found, list):
                    raise LookupFailed(FAILED)
                if found:
                    break
        return [candidate for item in found if (candidate := _candidate(item))]
    except (httpx.HTTPError, httpx.InvalidURL, ValueError, TypeError) as error:
        raise LookupFailed(FAILED) from error


def rank(candidates, duration):
    """Synced first, then the closest duration; at most five."""

    def key(c):
        apart = 0.0
        if duration:
            apart = abs(c.duration - duration) if c.duration else float("inf")
        return (not c.synced, apart)

    return sorted(candidates, key=key)[:5]


def line_starts_for(lyrics_text, language, candidate, audio_duration):
    """The candidate's line times, only if they can belong to this audio and these lines; else None."""
    if not (candidate and candidate.synced and candidate.duration and audio_duration):
        return None
    starts = candidate.starts
    if abs(candidate.duration - audio_duration) > 2.0:
        return None
    if len(tokenize(lyrics_text, language)) != len(starts):
        return None
    rising = all(a < b for a, b in zip(starts, starts[1:], strict=False))
    if not rising or any(start >= audio_duration for start in starts):
        return None
    return list(starts)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 2 and argv[0] == "--list":
        rows = Path(argv[1]).read_text(encoding="utf-8").splitlines()
        songs = [tuple(part.strip() for part in row.partition("|")[::2]) for row in rows if row.strip()]
    elif len(argv) in (1, 2) and argv[0] != "--list":
        songs = [(argv[0], argv[1] if len(argv) == 2 else "")]
    else:
        print('usage: python -m karaoke.lyrics.lrclib "title" "artist" | --list FILE')
        return 2
    found = timed = 0
    for number, (title, artist) in enumerate(songs, 1):
        try:
            results = rank(search(title, artist), None)
        except LookupFailed as error:
            print(f"BLOCKED: {error}")
            return 3
        synced = any(c.synced for c in results)
        found += bool(results)
        timed += synced
        duration = f"{results[0].duration:.0f}" if results and results[0].duration else "-"
        print(f"song {number}: found={len(results)} synced={'yes' if synced else 'no'} duration={duration}")
    print(f"found {found} of {len(songs)}, with line times {timed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

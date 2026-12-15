#!/usr/bin/env bash
# Step S2 checks: TV player. Run by scripts/verify.sh S2 after ruff and pytest.
# Offline only: fake runner, synthetic audio, made-up text. Sound, looks, Persian letter joining and the
# HDMI delay are the human check, recorded by hand in plans/S2/verification.md.
set -euo pipefail
cd "$(dirname "$0")/../.."
fail() { echo "FAIL: $*"; exit 1; }

# 1. Owned files exist; the launcher is an executable bash script.
for f in karaoke/server/__init__.py karaoke/server/app.py karaoke/server/routes_player.py \
  karaoke/web/common.css karaoke/web/common.js \
  karaoke/web/player.html karaoke/web/player.css karaoke/web/player.js karaoke/web/player_core.js \
  karaoke/web/player_list.html karaoke/web/player_list.js \
  Karaoke.command \
  tests/test_server_app.py tests/test_routes_player.py tests/test_web_static.py \
  tests/test_player_js.py tests/test_launcher.py tests/js/player_core_cases.js; do
  [ -f "$f" ] || fail "missing $f"
done
[ -x Karaoke.command ] || fail "Karaoke.command is not executable"
head -1 Karaoke.command | grep -qE '^#!(/bin/bash|/usr/bin/env bash)$' || fail "Karaoke.command needs a bash shebang"
bash -n Karaoke.command || fail "Karaoke.command does not parse"
if git ls-files --error-unmatch Karaoke.command >/dev/null 2>&1; then
  [ "$(git ls-files -s Karaoke.command | cut -d' ' -f1)" = "100755" ] \
    || fail "Karaoke.command is committed without the executable bit"
fi

# 2. The player logic tests ran in JavaScriptCore, and none was skipped.
out="$(uv run pytest -q -rs tests/test_player_js.py 2>&1)" || { echo "$out"; fail "player JS tests"; }
if grep -qE '[0-9]+ skipped' <<<"$out"; then echo "$out"; fail "player JS tests were skipped"; fi
passed="$(grep -oE '[0-9]+ passed' <<<"$out" | grep -oE '[0-9]+' || echo 0)"
[ "$passed" -ge 30 ] || { echo "$out"; fail "expected at least 30 player JS tests, got $passed"; }

# 3. The server imports without ML modules and finds its routes by itself (D3).
uv run python - <<'PY' || fail "server import or route discovery"
import sys


class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in {"torch", "torchaudio", "demucs", "whisper", "librosa"}:
            raise ImportError("blocked: " + name)


sys.meta_path.insert(0, Block())
from karaoke.server import app as server  # noqa: E402

application = server.create_app()
assert "karaoke.server.routes_player" in application.state.route_modules, application.state.route_modules
paths = {getattr(r, "path", None) for r in application.routes}
need = {"/", "/api/ping", "/player", "/player/{song_id}", "/api/player/songs",
        "/api/player/songs/{song_id}", "/api/player/songs/{song_id}/audio/{stem}", "/static"}
assert need <= paths, need - paths
PY

# 4. While on the S2 branch: nothing changed outside S2's owned paths (so pyproject.toml and uv.lock are
#    as S1 left them, D2). The orchestrator may change only the two progress lines of the plan.
if [ "$(git rev-parse --abbrev-ref HEAD)" = "s2-tv-player" ] && git rev-parse -q --verify s1-cloud-engine >/dev/null; then
  base="$(git merge-base HEAD s1-cloud-engine)"
  changed="$({ git diff --name-only "$base" HEAD; git diff --name-only HEAD; git ls-files --others --exclude-standard; } | sort -u)"
  owned='^(karaoke/server/(__init__|app|routes_player)\.py|karaoke/web/(common|player)[^/]*|Karaoke\.command|tests/test_(server_app|routes_player|web_static|player_js|launcher)\.py|tests/js/player_core_cases\.js|plans/S2/[^/]+|scripts/checks/S2\.sh|docs/plan/implementation-plan\.md)$'
  outside="$(grep -vE "$owned" <<<"$changed" || true)"
  [ -z "$outside" ] || { echo "$outside"; fail "changes outside S2's owned paths"; }
  extra="$(git diff "$base" -- docs/plan/implementation-plan.md | grep -E '^[+-]' | grep -vE '^(\+\+\+|---) ' \
    | grep -vE '^[+-]\*\*Latest (implemented step|completed wave):\*\*' || true)"
  [ -z "$extra" ] || { echo "$extra"; fail "implementation-plan.md changed beyond the progress lines"; }
fi

# 5. Through Karaoke.command, listening on the network, in a throwaway home with made-up songs:
#    pages and assets are local, the song data is right, and other devices are refused.
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export KARAOKE_HOME="$tmp"
uv run python - "$tmp" <<'PY' || fail "launcher, routes, local-only and offline checks"
import os
import pathlib
import re
import signal
import socket
import subprocess
import sys
import time
from html.parser import HTMLParser

import httpx
import numpy as np
import soundfile as sf

from karaoke import library
from karaoke.runners import base, job

home = pathlib.Path(sys.argv[1])
rate = 44100
sf.write(home / "tone.wav", 0.2 * np.sin(2 * np.pi * 440 * np.arange(3 * rate) / rate), rate)
# Made-up text. The first word of the second Persian line contains a ZWNJ.
fa = job.create_song(home / "tone.wav", "سلام دنیا\nمی‌خوام بخونم\n", "fa", "S2 fa")
en = job.create_song(home / "tone.wav", "one two\nthree four\n", "en", "S2 en")
for song in (fa, en):
    job.run_job(job.create_job(song, "make", "fake"), base.get_runner("fake"))
waiting = job.create_song(home / "tone.wav", None, "de", "S2 waiting")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def lan_address():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # UDP connect sends no packet
            address = s.getsockname()[0]
    except OSError:
        return None
    return None if address.startswith("127.") or address == "0.0.0.0" else address


def stop(proc):
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(15)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(5)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        self.urls += [value for name, value in attrs if name in ("src", "href") and value]


port = free_port()
env = os.environ | {"KARAOKE_PORT": str(port), "KARAOKE_NO_BROWSER": "1", "KARAOKE_HOME": str(home)}
log = open(home / "server.log", "w")
launcher = subprocess.Popen(["./Karaoke.command"], env=env, stdin=subprocess.DEVNULL, stdout=log,
                            stderr=subprocess.STDOUT, start_new_session=True)
local = f"http://127.0.0.1:{port}"
client = httpx.Client(base_url=local, timeout=10, trust_env=False)
try:
    for _ in range(120):
        try:
            if client.get("/api/ping").json() == {"app": "karaoke-builder"}:
                break
        except (httpx.HTTPError, ValueError):
            pass
        assert launcher.poll() is None, "Karaoke.command exited early:\n" + (home / "server.log").read_text()
        time.sleep(0.5)
    else:
        raise AssertionError("the server did not answer within 60 s")

    # Home page, then every page and asset: HTML, strict CSP, nothing from another host.
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 303, 307) and r.headers["location"] in ("/player", "/songs"), (r.status_code, r.headers)
    other_host = re.compile(r"(https?:)?//[A-Za-z0-9]")
    fetched = {}
    for page in ("/player", f"/player/{fa}", f"/player/{en}"):
        r = client.get(page)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/html"), (page, r.status_code)
        csp = r.headers.get("content-security-policy", "")
        assert "default-src 'self'" in csp and "unsafe-inline" not in csp and "http" not in csp, csp
        links = Links()
        links.feed(r.text)
        assert links.urls, page
        for url in links.urls:
            assert url.startswith("/") and not url.startswith("//"), (page, url)
            if url.startswith("/static/") and url not in fetched:
                asset = client.get(url)
                assert asset.status_code == 200, (url, asset.status_code)
                fetched[url] = asset.text
        fetched[page] = r.text
    assert any(u.endswith("/player_core.js") for u in fetched), sorted(fetched)
    for url, text in fetched.items():
        assert not other_host.search(text), f"{url} refers to another host"

    # Song list and song data.
    songs = {s["id"]: s for s in client.get("/api/player/songs").json()["songs"]}
    assert {fa, en, waiting} <= set(songs), sorted(songs)
    assert songs[fa]["playable"] and songs[en]["playable"] and not songs[waiting]["playable"], songs
    assert songs[fa]["label"] == "Not fixed yet" and songs[fa]["action"] == "lines", songs[fa]
    assert songs[waiting]["label"] == "Needs lyrics" and songs[waiting]["action"] is None, songs[waiting]
    detail = {s: client.get(f"/api/player/songs/{s}").json() for s in (fa, en)}
    assert detail[fa]["language"] == "fa" and detail[fa]["dir"] == "rtl", detail[fa]["dir"]
    assert detail[en]["dir"] == "ltr", detail[en]["dir"]
    words = [w["text"] for line in detail[fa]["lines"] for w in line["words"]]
    assert words == ["سلام", "دنیا", "می‌خوام", "بخونم"], words
    assert detail[fa]["has_voice"] is True and detail[fa]["default_mode"] == "lines", detail[fa]
    for stem in ("vocals", "instrumental"):
        url = detail[fa]["audio"][stem]
        r = client.get(url)
        assert r.status_code == 200 and r.headers["content-type"] == "audio/flac", (url, r.status_code)
        assert r.content == (library.songs_dir() / fa / f"{stem}.flac").read_bytes(), url
    for bad in (f"/api/player/songs/{fa}/audio/lyrics", "/api/player/songs/nope", "/player/nope",
                "/api/player/songs/%2e%2e"):
        assert client.get(bad).status_code in (400, 404), bad

    # A loopback client must still name the Mac in the Host header (DNS rebinding).
    r = httpx.get(f"{local}/player", headers={"Host": f"karaoke.example:{port}"}, trust_env=False)
    assert r.status_code == 403, r.status_code

    # A second double-click finds the running server and leaves it alone.
    again = subprocess.run(["./Karaoke.command"], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, timeout=120)
    assert again.returncode == 0 and "already running" in again.stdout, (again.returncode, again.stdout)
    assert client.get("/api/ping").status_code == 200

    # Another device on the network is refused everywhere, also when it claims to be the Mac.
    lan = lan_address()
    if lan is None:
        print("NOTE: this Mac has no network address; refusal of other devices is covered by "
              "tests/test_server_app.py only")
    else:
        paths = ["/", "/api/ping", "/player", f"/player/{fa}", "/api/player/songs", f"/api/player/songs/{fa}",
                 detail[fa]["audio"]["vocals"], next(u for u in fetched if u.startswith("/static/"))]
        for path in paths:
            for headers in ({}, {"Host": f"127.0.0.1:{port}"}):
                r = httpx.get(f"http://{lan}:{port}{path}", headers=headers, trust_env=False, timeout=10)
                assert r.status_code == 403, (path, headers, r.status_code)
        print(f"client {lan}: refused on {len(paths)} paths")
finally:
    client.close()
    stop(launcher)
    log.close()
try:
    httpx.get(f"{local}/api/ping", trust_env=False, timeout=2)
    raise AssertionError("the server still answers after its window was closed")
except httpx.TransportError:
    pass
print("S2 server checks passed")
PY

# 6. Nothing committable is media, song or job data, or a credential; S2 files are not ignored.
files="$(git ls-files --cached --others --exclude-standard)"
if grep -Ei '\.(mp3|m4a|aac|flac|wav|ogg|opus|webm|mp4|mkv|mov|lrc|zip)$' <<<"$files"; then
  fail "media or bundle would be committed"
fi
if grep -E '^(songs|jobs)/' <<<"$files"; then fail "song or job data would be committed"; fi
if grep -Ei '(client_secret|oauth[-_]config|token\.json|credentials|(^|/)\.env$)' <<<"$files"; then
  fail "credential file would be committed"
fi
if git check-ignore Karaoke.command karaoke/web/player.js karaoke/server/app.py >/dev/null; then
  fail "S2 files are git-ignored"
fi

echo "S2 checks passed"

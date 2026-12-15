#!/usr/bin/env bash
# Step S3 checks: adding songs. Run by scripts/verify.sh S3 after ruff and pytest.
# Offline only: fake runner, synthetic audio, made-up text. Links are served from this Mac and LRCLIB is a
# local stub, so nothing goes to the internet. A real YouTube link (T5), LRCLIB coverage (T6) and the
# 20-minute target (UX3) are the human check, recorded by hand in plans/S3/verification.md.
set -euo pipefail
cd "$(dirname "$0")/../.."
fail() { echo "FAIL: $*"; exit 1; }

# 1. Owned files exist.
for f in karaoke/download.py karaoke/lyrics/lrclib.py karaoke/server/jobs.py karaoke/server/routes_songs.py \
  karaoke/web/songs.html karaoke/web/songs_add.html karaoke/web/songs_lyrics.html karaoke/web/songs.css \
  karaoke/web/songs_core.js karaoke/web/songs.js karaoke/web/songs_add.js karaoke/web/songs_lyrics.js \
  tests/test_download.py tests/test_lrclib.py tests/test_jobs_queue.py tests/test_routes_songs.py \
  tests/test_songs_web.py tests/test_songs_js.py tests/js/songs_core_cases.js; do
  [ -f "$f" ] || fail "missing $f"
done

# 2. S3's tests ran and none was skipped; the songs page logic ran in JavaScriptCore.
out="$(uv run pytest -q -rs tests/test_download.py tests/test_lrclib.py tests/test_jobs_queue.py \
  tests/test_routes_songs.py tests/test_songs_web.py 2>&1)" || { echo "$out"; fail "S3 Python tests"; }
if grep -qE '[0-9]+ skipped' <<<"$out"; then echo "$out"; fail "S3 Python tests were skipped"; fi
out="$(uv run pytest -q -rs tests/test_songs_js.py 2>&1)" || { echo "$out"; fail "songs JS tests"; }
if grep -qE '[0-9]+ skipped' <<<"$out"; then echo "$out"; fail "songs JS tests were skipped"; fi
passed="$(grep -oE '[0-9]+ passed' <<<"$out" | grep -oE '[0-9]+' || echo 0)"
[ "$passed" -ge 15 ] || { echo "$out"; fail "expected at least 15 songs JS tests, got $passed"; }

# 3. No account cookies for downloads (T5, UX5).
if grep -nE 'cookiefile|cookiesfrombrowser|usenetrc|"username"|"password"' karaoke/download.py; then
  fail "download.py must not use account cookies or credentials"
fi

# 4. The server imports without ML modules, finds the songs routes by itself (D3), and / opens the songs.
uv run python - <<'PY' || fail "server import, route discovery or home page"
import sys


class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in {"torch", "torchaudio", "demucs", "whisper", "librosa"}:
            raise ImportError("blocked: " + name)


sys.meta_path.insert(0, Block())
from karaoke.server import app as server  # noqa: E402

application = server.create_app()
modules = set(application.state.route_modules)
assert {"karaoke.server.routes_player", "karaoke.server.routes_songs"} <= modules, modules
assert application.state.home == "/songs", application.state.home
have = {(m, r.path) for r in application.routes for m in (getattr(r, "methods", None) or ())}
need = {("GET", "/songs"), ("GET", "/songs/add"), ("GET", "/songs/{song_id}/lyrics"), ("GET", "/api/songs"),
        ("POST", "/api/songs"), ("POST", "/api/songs/upload"), ("GET", "/api/songs/{song_id}"),
        ("GET", "/api/songs/{song_id}/lrclib"), ("POST", "/api/songs/{song_id}/confirm"),
        ("POST", "/api/songs/{song_id}/draft"), ("POST", "/api/songs/{song_id}/retry"),
        ("GET", "/api/cloud"), ("POST", "/api/cloud/warmup"), ("POST", "/api/cloud/stop")}
assert need <= have, need - have
PY

# 5. While on the S3 branch: nothing changed outside S3's owned paths. The orchestrator may change only the
#    two progress lines of the plan.
if [ "$(git rev-parse --abbrev-ref HEAD)" = "s3-adding-songs" ] && git rev-parse -q --verify main >/dev/null; then
  base="$(git merge-base HEAD main)"
  changed="$({ git diff --name-only "$base" HEAD; git diff --name-only HEAD; git ls-files --others --exclude-standard; } | sort -u)"
  owned='^(karaoke/download\.py|karaoke/lyrics/lrclib\.py|karaoke/server/(jobs|routes_songs)\.py|karaoke/web/songs[^/]*|tests/test_(download|lrclib|jobs_queue|routes_songs|songs_web|songs_js)\.py|tests/js/songs_core_cases\.js|plans/S3/[^/]+|scripts/checks/S3\.sh|docs/plan/implementation-plan\.md)$'
  outside="$(grep -vE "$owned" <<<"$changed" || true)"
  [ -z "$outside" ] || { echo "$outside"; fail "changes outside S3's owned paths"; }
  extra="$(git diff "$base" -- docs/plan/implementation-plan.md | grep -E '^[+-]' | grep -vE '^(\+\+\+|---) ' \
    | grep -vE '^[+-]\*\*Latest (implemented step|completed wave):\*\*' || true)"
  [ -z "$extra" ] || { echo "$extra"; fail "implementation-plan.md changed beyond the progress lines"; }
fi

# 6. Through Karaoke.command with the fake runner, a local LRCLIB stub and links served from this Mac.
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export KARAOKE_HOME="$tmp"
uv run python - "$tmp" <<'PY' || fail "add-song flow through the launcher"
import json
import os
import pathlib
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import httpx
import numpy as np
import soundfile as sf

from karaoke import library
from karaoke.lyrics import lrclib
from karaoke.runners import job
from karaoke.server import jobs

home = pathlib.Path(sys.argv[1])
(home / "media").mkdir()
rate = 44100


def tone(path, seconds=3.0):
    sf.write(path, 0.2 * np.sin(2 * np.pi * 440 * np.arange(int(seconds * rate)) / rate), rate)


tone(home / "media" / "s3-link.wav")
tone(home / "upload.wav")
upload = (home / "upload.wav").read_bytes()

# Made-up text only. The second sung line starts with a ZWNJ word; the empty timed line is a gap.
SYNCED = "[00:00.50] سلام دنیا\n[00:01.20]\n[00:01.50] می‌خوام بخونم\n"
HITS = [{"id": 7, "name": "S3 song", "trackName": "S3 song", "artistName": "S3 artist", "albumName": "",
         "duration": 3.0, "instrumental": False, "plainLyrics": "سلام دنیا\nمی‌خوام بخونم\n",
         "syncedLyrics": SYNCED, "hasWordSync": False, "lyricsfile": ""}]
agents = []


class Stub(SimpleHTTPRequestHandler):
    """Files under home/ for links, and /api/search like LRCLIB. A query with "offline" gets a 503."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(home), **kwargs)

    def log_message(self, *args):
        pass

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path != "/api/search":
            return super().do_GET()
        agents.append(self.headers.get("User-Agent", ""))
        down = "offline" in query
        body = b"" if down else json.dumps(HITS, ensure_ascii=False).encode("utf-8")
        self.send_response(503 if down else 200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


stub = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
threading.Thread(target=stub.serve_forever, daemon=True).start()
stub_url = f"http://127.0.0.1:{stub.server_address[1]}"

# Acceptance 4: jobs queued by an earlier server process. One waits; one was cut off while running.
earlier = jobs.SongQueue(runner_name="fake")
waiting = job.create_song(home / "upload.wav", "one two\nthree four\n", "en", "S3 waiting")
cut = job.create_song(home / "upload.wav", "five six\n", "en", "S3 cut off")
earlier.enqueue_make(waiting)
cut_job = earlier.enqueue_make(cut)
job.write_job(cut_job, job.read_job(cut_job) | {"state": "running", "attempts": 1})
library.set_status(job.project_path(cut), "processing")
assert not list(library.songs_dir().glob("*/vocals.flac")), "a job ran before the server started"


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
local = f"http://127.0.0.1:{port}"
env = os.environ | {"KARAOKE_PORT": str(port), "KARAOKE_NO_BROWSER": "1", "KARAOKE_HOME": str(home),
                    "KARAOKE_RUNNER": "fake", "KARAOKE_LRCLIB_URL": stub_url}
env.pop("KARAOKE_FAKE_FAIL", None)
log = open(home / "server.log", "w")
launcher = subprocess.Popen(["./Karaoke.command"], env=env, stdin=subprocess.DEVNULL, stdout=log,
                            stderr=subprocess.STDOUT, start_new_session=True)
client = httpx.Client(base_url=local, timeout=60, trust_env=False, headers={"Origin": local})


def server_log():
    return (home / "server.log").read_text(encoding="utf-8", errors="replace")[-4000:]


def until(what, check, seconds=90):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = check()
        if found:
            return found
        assert launcher.poll() is None, "Karaoke.command exited early:\n" + server_log()
        time.sleep(0.3)
    raise AssertionError(f"timed out waiting for {what}\n" + server_log())


def detail(song_id):
    r = client.get(f"/api/songs/{song_id}")
    assert r.status_code == 200, (song_id, r.status_code, r.text)
    return r.json()


def all_jobs():
    return [job.read_job(p.parent) for p in library.jobs_dir().glob("*/job.json")]


def song_jobs(song_id):
    return [state for state in all_jobs() if state["song_id"] == song_id]


def job_lyrics(state):
    return json.loads((library.jobs_dir() / state["id"] / "input" / "lyrics.json").read_text(encoding="utf-8"))


def add_file(name):
    r = client.post("/api/songs/upload", files={"file": (name, upload, "audio/wav")})
    assert r.status_code == 200, (r.status_code, r.text)
    return r.json()["id"]


def confirm(song_id, **body):
    r = client.post(f"/api/songs/{song_id}/confirm", json=body)
    assert r.status_code == 200 and r.json()["status"] == "queued", (r.status_code, r.text)


def ping():
    try:
        return client.get("/api/ping").json() == {"app": "karaoke-builder"}
    except (httpx.HTTPError, ValueError):
        return False


try:
    until("the server to answer", ping, 60)

    # Acceptance 4: both earlier jobs finish after the start; the cut-off one on its second attempt.
    until("the earlier jobs", lambda: all(detail(s)["status"] == "ready" for s in (waiting, cut)))
    assert job.read_job(cut_job)["attempts"] == 2, job.read_job(cut_job)

    # Home page, the three pages and their assets: HTML, strict CSP, nothing from another host.
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/songs", (r.status_code, r.headers)
    other_host = re.compile(r"(https?:)?//[A-Za-z0-9]")
    fetched = {}
    for page in ("/songs", "/songs/add", f"/songs/{waiting}/lyrics"):
        r = client.get(page)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/html"), (page, r.status_code)
        csp = r.headers.get("content-security-policy", "")
        assert "default-src 'self'" in csp and "unsafe-inline" not in csp, csp
        links = Links()
        links.feed(r.text)
        for url in links.urls:
            assert url.startswith("/") and not url.startswith("//"), (page, url)
            if url.startswith("/static/") and url not in fetched:
                asset = client.get(url)
                assert asset.status_code == 200, (url, asset.status_code)
                fetched[url] = asset.text
        fetched[page] = r.text
    assert any(u.endswith("/songs_core.js") for u in fetched), sorted(fetched)
    for url, text in fetched.items():
        assert not other_host.search(text), f"{url} refers to another host"

    # A page of another site cannot make the app act: no Origin, or a foreign Origin.
    before = len(client.get("/api/songs").json()["songs"])
    for headers in ({}, {"Origin": "http://evil.example"}):
        r = httpx.post(f"{local}/api/songs", json={"url": f"{stub_url}/media/s3-link.wav"}, headers=headers,
                       trust_env=False, timeout=30)
        assert r.status_code == 403, (headers, r.status_code)
    assert len(client.get("/api/songs").json()["songs"]) == before

    # A link, downloaded by the real yt-dlp from this Mac. Bad links and failed downloads say what to do.
    r = client.post("/api/songs", json={"url": "file:///etc/hosts"})
    assert r.status_code == 400 and r.json()["error"], (r.status_code, r.text)
    r = client.post("/api/songs", json={"url": f"{stub_url}/media/missing.wav"})
    assert r.status_code == 502 and "audio file" in r.json()["error"], (r.status_code, r.text)
    r = client.post("/api/songs", json={"url": f"{stub_url}/media/s3-link.wav"})
    assert r.status_code == 200, (r.status_code, r.text)
    linked = r.json()["id"]
    d = detail(linked)
    assert d["status"] == "needs_lyrics" and d["added"]["via"] == "link", d
    assert abs(d["added"]["duration"] - 3.0) < 0.05, d["added"]
    source = library.songs_dir() / linked / "source.wav"
    assert source.read_bytes() == (home / "media" / "s3-link.wav").read_bytes(), "source differs from the link"

    # LRCLIB lookup through the stub: generic User-Agent, line times kept.
    r = client.get(f"/api/songs/{linked}/lrclib", params={"title": "S3 song", "artist": "S3 artist"})
    assert r.status_code == 200 and r.json()["error"] is None, r.text
    [hit] = r.json()["results"]
    assert hit["id"] == 7 and hit["synced"] is True and hit["language"] == "fa", hit
    assert hit["text"].split("\n") == ["سلام دنیا", "می‌خوام بخونم"], hit["text"]
    assert agents and set(agents) == {lrclib.USER_AGENT} and "@" not in lrclib.USER_AGENT, agents

    # Acceptance 3: nothing starts before "Looks right".
    time.sleep(2)
    assert song_jobs(linked) == [] and detail(linked)["status"] == "needs_lyrics", song_jobs(linked)
    assert client.get("/api/cloud").json()["pending"] == []

    confirm(linked, title="S3 song", artist="S3 artist", language="fa", lyrics=hit["text"], lrclib_id=7,
            source="lrclib")
    until("the linked song", lambda: detail(linked)["status"] == "ready")
    [made] = song_jobs(linked)
    assert made["kind"] == "make" and job_lyrics(made).get("line_starts") == [0.5, 1.5], job_lyrics(made)
    played = {s["id"]: s for s in client.get("/api/player/songs").json()["songs"]}
    assert played[linked]["playable"] and played[linked]["label"] == "Not fixed yet", played[linked]
    lines = client.get(f"/api/player/songs/{linked}").json()["lines"]
    words = [w["text"] for line in lines for w in line["words"]]
    assert words == ["سلام", "دنیا", "می‌خوام", "بخونم"], words

    # Acceptance 1 and 2: a dropped file; LRCLIB fails; pasting still works.
    r = client.post("/api/songs/upload", files={"file": ("notes.txt", b"not audio", "text/plain")})
    assert r.status_code == 400, (r.status_code, r.text)
    dropped = add_file("S3 upload.wav")
    assert detail(dropped)["status"] == "needs_lyrics" and detail(dropped)["added"]["via"] == "file"
    r = client.get(f"/api/songs/{dropped}/lrclib", params={"title": "offline", "artist": ""})
    assert r.status_code == 200 and r.json()["results"] == [] and r.json()["error"], r.text
    assert song_jobs(dropped) == []
    confirm(dropped, title="S3 upload", artist="", language="en", lyrics="one two\nthree four\n", lrclib_id=None,
            source="typed")
    until("the dropped song", lambda: detail(dropped)["status"] == "ready")
    [made] = song_jobs(dropped)
    assert "line_starts" not in job_lyrics(made), job_lyrics(made)

    # The transcription draft: only on request; afterwards only the alignment runs.
    drafted = add_file("S3 draft.wav")
    assert song_jobs(drafted) == []
    r = client.post(f"/api/songs/{drafted}/draft")
    assert r.status_code == 200, (r.status_code, r.text)
    draft = until("the draft", lambda: (lambda d: d["status"] == "needs_lyrics" and d["draft"])(detail(drafted)))
    confirm(drafted, title="S3 draft", artist="", language="en", lyrics=draft, lrclib_id=None, source="draft")
    until("the drafted song", lambda: detail(drafted)["status"] == "ready")
    kinds = sorted((s["kind"], tuple(s["stages"])) for s in song_jobs(drafted))
    assert kinds == [("draft", ("separate", "transcribe")), ("make", ("align",))], kinds

    # The song list: actions per state (UX screen 1).
    waiting_lyrics = add_file("S3 waiting lyrics.wav")
    rows = {s["id"]: s for s in client.get("/api/songs").json()["songs"]}
    assert {waiting, cut, linked, dropped, drafted, waiting_lyrics} <= set(rows), sorted(rows)
    plays = [a for a in rows[linked]["actions"] if a["kind"] == "play"]
    assert plays and plays[0]["href"] == f"/player/{linked}?mode=lines", rows[linked]["actions"]
    kinds = {a["kind"] for a in rows[waiting_lyrics]["actions"]}
    assert {"find", "paste"} <= kinds and rows[waiting_lyrics]["label"] == "Needs lyrics", rows[waiting_lyrics]

    # Warm up: the runner's warm-up and a doctor job, through the queue.
    r = client.post("/api/cloud/warmup")
    assert r.status_code == 200, (r.status_code, r.text)
    until("the warm-up", lambda: any(s["kind"] == "doctor" and s["state"] == "done" for s in all_jobs()))
    until("the cloud state", lambda: client.get("/api/cloud").json()["state"] == "ready")

    # Another device on the network is refused, also when it claims to be the Mac.
    lan = lan_address()
    if lan is None:
        print("NOTE: this Mac has no network address; refusal of other devices is covered by "
              "tests/test_server_app.py only")
    else:
        gets = ["/songs", "/songs/add", f"/songs/{linked}/lyrics", "/api/songs", f"/api/songs/{linked}",
                "/api/cloud"]
        for path in gets:
            for headers in ({}, {"Host": f"127.0.0.1:{port}"}):
                r = httpx.get(f"http://{lan}:{port}{path}", headers=headers, trust_env=False, timeout=10)
                assert r.status_code == 403, (path, headers, r.status_code)
        for path in ("/api/songs", "/api/cloud/warmup", f"/api/songs/{waiting_lyrics}/draft"):
            headers = {"Host": f"127.0.0.1:{port}", "Origin": local}
            r = httpx.post(f"http://{lan}:{port}{path}", json={}, headers=headers, trust_env=False, timeout=10)
            assert r.status_code == 403, (path, r.status_code)
        assert song_jobs(waiting_lyrics) == []
        print(f"client {lan}: refused on {len(gets) + 3} paths")
finally:
    client.close()
    stop(launcher)
    log.close()
    stub.shutdown()
try:
    httpx.get(f"{local}/api/ping", trust_env=False, timeout=2)
    raise AssertionError("the server still answers after its window was closed")
except httpx.TransportError:
    pass
print("S3 server checks passed")
PY

# 7. Nothing committable is media, song or job data, or a credential; S3 files are not ignored.
files="$(git ls-files --cached --others --exclude-standard)"
if grep -Ei '\.(mp3|m4a|aac|flac|wav|ogg|opus|webm|mp4|mkv|mov|aif|aiff|lrc|zip)$' <<<"$files"; then
  fail "media or bundle would be committed"
fi
if grep -E '^(songs|jobs)/' <<<"$files"; then fail "song or job data would be committed"; fi
if grep -Ei '(client_secret|oauth[-_]config|token\.json|credentials|cookies|(^|/)\.env$)' <<<"$files"; then
  fail "credential or cookie file would be committed"
fi
if git check-ignore karaoke/server/jobs.py karaoke/server/routes_songs.py karaoke/web/songs.js \
     karaoke/download.py tests/js/songs_core_cases.js >/dev/null; then
  fail "S3 files are git-ignored"
fi

echo "S3 checks passed"

#!/usr/bin/env bash
# Step S4 checks: timing editor. Run by scripts/verify.sh S4 after ruff and pytest.
# Offline only: fake runner, synthetic audio, made-up text. Tapping by ear, the 15-minute goal and how the
# fixed timing looks in the player are the human check, recorded by hand in plans/S4/verification.md.
set -euo pipefail
cd "$(dirname "$0")/../.."
fail() { echo "FAIL: $*"; exit 1; }

# 1. Owned files exist.
for f in karaoke/server/routes_editor.py \
  karaoke/web/editor.html karaoke/web/editor.css karaoke/web/editor.js karaoke/web/editor_core.js \
  karaoke/web/editor_list.html karaoke/web/editor_list.js \
  tests/test_routes_editor.py tests/test_editor_js.py tests/test_editor_static.py \
  tests/js/editor_core_cases.js; do
  [ -f "$f" ] || fail "missing $f"
done

# 2. The editor logic tests ran in JavaScriptCore, none was skipped, and the acceptance cases passed.
out="$(uv run pytest -v -rs tests/test_editor_js.py 2>&1)" || { echo "$out"; fail "editor JS tests"; }
if grep -qE '[0-9]+ skipped' <<<"$out"; then echo "$out"; fail "editor JS tests were skipped"; fi
passed="$(grep -oE '[0-9]+ passed' <<<"$out" | grep -oE '[0-9]+' || echo 0)"
[ "$passed" -ge 45 ] || { echo "$out"; fail "expected at least 45 editor JS tests, got $passed"; }
for name in \
  "snap: a late tap near an onset moves to it" \
  "snap: a tap far from any onset stays" \
  "tap: late tap over synthetic audio moves to the onset" \
  "tap: far tap over synthetic audio stays" \
  "tapper: re-tapping a line leaves other lines unchanged" \
  "edits keep order: seeded random edits never create a problem" \
  "keys: no bracket keys" \
  "help: every action has a help line and every help line an action"; do
  grep -qF "test_case[$name] PASSED" <<<"$out" || { echo "$out"; fail "case missing or not passed: $name"; }
done

# 3. The server imports without ML modules and finds the editor routes by itself (D3).
uv run python - <<'PY' || fail "server import or editor routes"
import sys


class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in {"torch", "torchaudio", "demucs", "whisper", "librosa"}:
            raise ImportError("blocked: " + name)


sys.meta_path.insert(0, Block())
from karaoke.server import app as server  # noqa: E402
from karaoke.server import routes_editor  # noqa: E402

application = server.create_app()
modules = set(application.state.route_modules)
assert {"karaoke.server.routes_editor", "karaoke.server.routes_player"} <= modules, modules
routes = {(m, r.path) for r in application.routes for m in (getattr(r, "methods", None) or ())}
need = {("GET", "/editor"), ("GET", "/editor/{song_id}"), ("GET", "/api/editor/songs"),
        ("GET", "/api/editor/songs/{song_id}"), ("PUT", "/api/editor/songs/{song_id}"),
        ("GET", "/api/editor/songs/{song_id}/audio/{stem}")}
assert need <= routes, need - routes
assert not hasattr(routes_editor, "PUBLIC_PREFIXES"), "the editor must answer only to this Mac"
assert not hasattr(routes_editor, "HOME"), "the editor is not the home page"
PY

# 4. While on the S4 branch: nothing changed outside S4's owned paths. The orchestrator may change only the
#    two progress lines of the implementation plan.
branch="$(git rev-parse --abbrev-ref HEAD)"
if [ "$branch" = "s4-timing-editor" ] && git rev-parse -q --verify main >/dev/null; then
  base="$(git merge-base HEAD main)"
  changed="$({ git diff --name-only "$base" HEAD; git diff --name-only HEAD; git ls-files --others --exclude-standard; } | sort -u)"
  owned='^(karaoke/server/routes_editor\.py|karaoke/web/editor[^/]*|tests/test_(routes_editor|editor_js|editor_static)\.py|tests/js/editor_core_cases\.js|plans/S4/[^/]+|scripts/checks/S4\.sh|docs/plan/implementation-plan\.md)$'
  outside="$(grep -vE "$owned" <<<"$changed" || true)"
  [ -z "$outside" ] || { echo "$outside"; fail "changes outside S4's owned paths"; }
  extra="$(git diff "$base" -- docs/plan/implementation-plan.md | grep -E '^[+-]' | grep -vE '^(\+\+\+|---) ' \
    | grep -vE '^[+-]\*\*Latest (implemented step|completed wave):\*\*' || true)"
  [ -z "$extra" ] || { echo "$extra"; fail "implementation-plan.md changed beyond the progress lines"; }
else
  echo "NOTE: on branch $branch, not s4-timing-editor: the owned-paths check is skipped"
fi

# 5. A real server, listening on the network, in a throwaway home with made-up songs. The editor logic runs
#    in JavaScriptCore on the server's own song data, and its output is saved through the server.
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export KARAOKE_HOME="$tmp"
uv run python - "$tmp" <<'PY' || fail "editor server, save rules, no-stems song and local-only checks"
import hashlib
import json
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
from karaoke.runners.base import JobFailed

home = pathlib.Path(sys.argv[1])
rate = 44100
sf.write(home / "tone.wav", 0.2 * np.sin(2 * np.pi * 440 * np.arange(6 * rate) / rate), rate)
# Made-up text only. "voiced" gets stems; "plain" fails before separation, so it has no stems.
voiced = job.create_song(home / "tone.wav", "one two\nthree four\nfive six\n", "en", "S4 voiced")
job.run_job(job.create_job(voiced, "make", "fake"), base.get_runner("fake"))
persian = job.create_song(home / "tone.wav", "سلام دنیا\n", "fa", "S4 fa")
job.run_job(job.create_job(persian, "make", "fake"), base.get_runner("fake"))
plain = job.create_song(home / "tone.wav", "seven eight\nnine\n", "en", "S4 plain")
os.environ["KARAOKE_FAKE_FAIL"] = "separate"
try:
    job.run_job(job.create_job(plain, "make", "fake"), base.get_runner("fake"))
except JobFailed:
    pass
finally:
    del os.environ["KARAOKE_FAKE_FAIL"]
waiting = job.create_song(home / "tone.wav", None, "de", "S4 waiting")
folder = {s: library.songs_dir() / s for s in (voiced, persian, plain, waiting)}
assert library.read(folder[voiced] / "project.json")["status"] == "ready"
assert library.read(folder[plain] / "project.json")["status"] == "failed"
assert not list(folder[plain].glob("*.flac")), "the no-stems song has stems"

DRIVER = r"""
function run() {
  const E = globalThis.KaraokeEditor;
  // Synthetic voice: silence with two tone bursts that start at 1.8 s and 2.6 s.
  const rate = 8000;
  const signal = new Float32Array(6 * rate);
  for (const [a, b] of [[1.8, 2.3], [2.6, 2.9]]) {
    for (let i = Math.round(a * rate); i < Math.round(b * rate); i++) {
      signal[i] = 0.3 * Math.sin((2 * Math.PI * 440 * i) / rate);
    }
  }
  const f = E.frames([signal], rate, E.HOP);
  const onsets = E.onsets(f.db, f.hop);
  // The second line again: a late tap near the onset at 1.8 s, a tap far from any onset, the release.
  const one = E.createTapper(E.fromSong(VOICED), { first: 1, last: 1, onsets });
  one.down(1.88);
  one.down(2.95);
  one.up(3.3);
  // The song without stems, tapped from the start; no onsets, so the taps stay where they are.
  const all = E.createTapper(E.fromSong(PLAIN), { first: 0, last: PLAIN.lines.length - 1, onsets: [] });
  all.down(0.5);
  all.down(1.2);
  all.up(1.9);
  all.down(2.5);
  all.up(3.4);
  return JSON.stringify({
    onsets, oneDone: one.done, allDone: all.done,
    voiced: E.toSave(one.result()), voicedProblems: E.problems(one.result(), 6),
    plain: E.toSave(all.result()), plainProblems: E.problems(all.result(), 6),
  });
}
"""


def jxa(source):
    script = home / "driver.js"
    script.write_text(source, encoding="utf-8")
    done = subprocess.run(["osascript", "-l", "JavaScript", str(script)], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def in_order(project):
    spans = [(w["start"], w["end"]) for line in project["lines"] for w in line["words"]]
    pairs = zip(spans, spans[1:], strict=False)
    return all(0 <= s <= e for s, e in spans) and all(a[1] <= b[0] for a, b in pairs)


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
env = os.environ | {"KARAOKE_HOME": str(home), "KARAOKE_NO_BROWSER": "1"}
log = open(home / "server.log", "w")
server = subprocess.Popen([sys.executable, "-m", "karaoke.server.app", "--no-open", "--port", str(port)],
                          env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                          start_new_session=True)
local = f"http://127.0.0.1:{port}"
client = httpx.Client(base_url=local, timeout=10, trust_env=False)
try:
    for _ in range(120):
        try:
            if client.get("/api/ping").json() == {"app": "karaoke-builder"}:
                break
        except (httpx.HTTPError, ValueError):
            pass
        assert server.poll() is None, "the server exited early:\n" + (home / "server.log").read_text()
        time.sleep(0.5)
    else:
        raise AssertionError("the server did not answer within 60 s")

    # Pages and assets: HTML, strict CSP, nothing from another host.
    other_host = re.compile(r"(https?:)?//[A-Za-z0-9]")
    fetched = {}
    for page in ("/editor", f"/editor/{voiced}", f"/editor/{plain}"):
        r = client.get(page)
        assert r.status_code == 200, (page, r.status_code)
        assert r.headers["content-type"].startswith("text/html"), (page, r.headers["content-type"])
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
    assert any(u.endswith("/editor_core.js") for u in fetched), sorted(fetched)
    for url, text in fetched.items():
        assert not other_host.search(text), f"{url} refers to another host"
    assert client.get("/editor/nope").status_code == 404

    # Which songs can be edited, and with which audio.
    listed = {s["id"]: s for s in client.get("/api/editor/songs").json()["songs"]}
    assert all(listed[s]["editable"] for s in (voiced, persian, plain)), listed
    assert not listed[waiting]["editable"] and listed[waiting]["reason"], listed[waiting]
    detail = {s: client.get(f"/api/editor/songs/{s}").json() for s in folder}
    assert detail[persian]["dir"] == "rtl" and detail[voiced]["dir"] == "ltr", detail[persian]["dir"]
    assert detail[voiced]["audio"]["kind"] == "voice", detail[voiced]["audio"]
    assert detail[voiced]["audio"]["url"].endswith("/audio/vocals"), detail[voiced]["audio"]
    assert detail[plain]["audio"]["kind"] == "original", detail[plain]["audio"]
    assert detail[plain]["audio"]["url"].endswith("/audio/source"), detail[plain]["audio"]
    for song, name in ((voiced, "vocals.flac"), (plain, "source.wav")):
        url = detail[song]["audio"]["url"]
        r = client.get(url, headers={"Range": "bytes=0-99"})
        assert r.status_code == 206, (url, r.status_code)
        assert r.content == (folder[song] / name).read_bytes()[:100], url
    before = (folder[voiced] / "project.json").read_bytes()
    assert detail[voiced]["version"] == hashlib.sha256(before).hexdigest()

    # The editor logic in JavaScriptCore, on the song data the server gave.
    core = pathlib.Path("karaoke/web/editor_core.js").read_text(encoding="utf-8")
    out = jxa(core + "\nconst VOICED = " + json.dumps(detail[voiced]) + ";\nconst PLAIN = "
              + json.dumps(detail[plain]) + ";\n" + DRIVER)
    assert out["oneDone"] and out["allDone"], out
    assert [round(t, 6) for t in out["onsets"]] == [1.8, 2.6], out["onsets"]
    assert out["voicedProblems"] == [] and out["plainProblems"] == [], out
    timed = out["voiced"]["lines"]
    assert [(w["start"], w["end"]) for w in timed[1]["words"]] == [(1.8, 2.95), (2.95, 3.3)], timed[1]

    # Refused saves leave the file as it was.
    url = f"/api/editor/songs/{voiced}"
    good = {"version": detail[voiced]["version"], "lines": timed}
    overlap = json.loads(json.dumps(good))
    overlap["lines"][1]["words"][0]["start"] = 1.0  # before the last word of the first line ends
    refused = [
        client.put(url, json=overlap).status_code,
        client.put(url, json=good | {"version": "0" * 64}).status_code,
        client.put(url, content=json.dumps(good), headers={"content-type": "text/plain"}).status_code,
        client.put(url, json=good, headers={"origin": "http://karaoke.example"}).status_code,
        client.put(f"/api/editor/songs/{waiting}",
                   json={"version": detail[waiting]["version"], "lines": []}).status_code,
    ]
    assert refused == [422, 409, 415, 403, 409], refused
    assert (folder[voiced] / "project.json").read_bytes() == before, "a refused save changed the file"

    # Acceptance 1 and 3: the save is ordered, and only the re-tapped line changed.
    r = client.put(url, json=good, headers={"origin": local})
    assert r.status_code == 200, (r.status_code, r.text)
    old = json.loads(before)
    after = library.read(folder[voiced] / "project.json")
    assert after["reviewed"] is True and after["status"] == "ready", (after["reviewed"], after["status"])
    assert r.json()["version"] == hashlib.sha256((folder[voiced] / "project.json").read_bytes()).hexdigest()
    assert in_order(after), "saved timings are not in order"
    assert after["lines"][0] == old["lines"][0], "the first line changed"
    assert after["lines"][2] == old["lines"][2], "the third line changed"
    assert [(w["start"], w["end"]) for w in after["lines"][1]["words"]] == [(1.8, 2.95), (2.95, 3.3)]
    assert [w["score"] for w in after["lines"][1]["words"]] == [w["score"] for w in old["lines"][1]["words"]]
    assert (folder[voiced] / "project.auto.json").read_bytes() == before, "no copy of the automatic timings"
    assert client.put(url, json=good).status_code == 409, "a stale version was accepted"
    shown = client.get(f"/api/player/songs/{voiced}").json()
    assert shown["label"] == "Ready" and shown["default_mode"] == "words", shown

    # Acceptance 4: the song without stems is timed by hand and then plays from its source file.
    r = client.put(f"/api/editor/songs/{plain}", json={"version": detail[plain]["version"],
                                                       "lines": out["plain"]["lines"]})
    assert r.status_code == 200, (r.status_code, r.text)
    project = library.read(folder[plain] / "project.json")
    assert project["status"] == "ready", project["status"]
    assert project["reviewed"] is True, project["reviewed"]
    assert in_order(project), "saved timings are not in order"
    spans = [(w["start"], w["end"]) for line in project["lines"] for w in line["words"]]
    assert spans == [(0.5, 1.2), (1.2, 1.9), (2.5, 3.4)], spans
    shown = client.get(f"/api/player/songs/{plain}").json()
    assert shown["playable"] and not shown["has_voice"] and set(shown["audio"]) == {"source"}, shown
    assert shown["label"] == "Ready", shown["label"]
    r = client.get(shown["audio"]["source"])
    assert r.status_code == 200 and r.content == (folder[plain] / "source.wav").read_bytes()

    # A loopback client must still name the Mac in the Host header (DNS rebinding).
    r = httpx.get(f"{local}/editor", headers={"Host": f"karaoke.example:{port}"}, trust_env=False)
    assert r.status_code == 403, r.status_code

    # Another device on the network is refused everywhere, also when it claims to be the Mac.
    lan = lan_address()
    if lan is None:
        print("NOTE: this Mac has no network address; refusal of other devices is covered by "
              "tests/test_routes_editor.py only")
    else:
        paths = ["/editor", f"/editor/{voiced}", "/api/editor/songs", f"/api/editor/songs/{voiced}",
                 detail[voiced]["audio"]["url"], "/static/editor_core.js"]
        for path in paths:
            for headers in ({}, {"Host": f"127.0.0.1:{port}"}):
                r = httpx.get(f"http://{lan}:{port}{path}", headers=headers, trust_env=False, timeout=10)
                assert r.status_code == 403, (path, headers, r.status_code)
        r = httpx.put(f"http://{lan}:{port}{url}", json=good, headers={"Host": f"127.0.0.1:{port}"},
                      trust_env=False, timeout=10)
        assert r.status_code == 403, r.status_code
        print(f"client {lan}: refused on {len(paths)} editor paths and on save")
finally:
    client.close()
    stop(server)
    log.close()
try:
    httpx.get(f"{local}/api/ping", trust_env=False, timeout=2)
    raise AssertionError("the server still answers after it was stopped")
except httpx.TransportError:
    pass
print("S4 server checks passed")
PY

# 6. Nothing committable is media, song or job data, or a credential; S4 files are not ignored.
files="$(git ls-files --cached --others --exclude-standard)"
if grep -Ei '\.(mp3|m4a|aac|flac|wav|ogg|opus|webm|mp4|mkv|mov|lrc|zip)$' <<<"$files"; then
  fail "media or bundle would be committed"
fi
if grep -E '^(songs|jobs)/' <<<"$files"; then fail "song or job data would be committed"; fi
if grep -Ei '(client_secret|oauth[-_]config|token\.json|credentials|(^|/)\.env$)' <<<"$files"; then
  fail "credential file would be committed"
fi
if git check-ignore karaoke/server/routes_editor.py karaoke/web/editor.js karaoke/web/editor_core.js \
     tests/js/editor_core_cases.js >/dev/null; then
  fail "S4 files are git-ignored"
fi

echo "S4 checks passed"

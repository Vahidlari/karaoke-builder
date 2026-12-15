# Plan: S2, TV player

Planned 2026-12-15 by the planner. Target 2026-12-18. Wave W2. Depends on S1.
Authority: `docs/plan/implementation-plan.md`, Step S2. UX screens 1 and 4, UX8, UX10, UX12, UX13. Architecture
A1, A2, A10, A11. Decision D3 (route discovery), D4 (fake runner for UI work).

**Goal.** A ready song plays full screen with word-by-word highlighting and a voice slider.

---

## 0. Decisions for the user before approval

**Decided by the user (2026-12-15):**
- Items 1 to 4: yes.
- Item 5: `Karaoke.command` opens the page in Google Chrome (`open -a "Google Chrome" <url>`), and in the
  default browser if Chrome is missing. `--no-open` and `KARAOKE_NO_BROWSER=1` still open nothing. Where
  sections 3 and 5 say `webbrowser.open`, this applies (`open_browser` in `app.py`).

None of these is a contradiction. Each one adds a little to the step, so it needs a yes or no.

1. **Word/line toggle inside the player (key `L`).** UX12 says an unfixed song offers "play line by line", and
   S4 (the only way to mark a song `reviewed`) does not exist yet. The S1 song is `reviewed: false` with all 8
   lines flagged. Without a toggle, the human check ("highlighting") could only see line-by-line. Proposed:
   the song list follows UX12, and the player opens in line mode for unreviewed songs, but `L` (and a button in
   the auto-hiding controls) switches to word-by-word. **Recommended: yes.**
2. **Lyrics delay keys `[` and `]` (±50 ms, kept per browser in `localStorage`).** The UX spec lists "Does the
   TV need an audio/lyrics sync offset over HDMI?" as unverified, and the S2 human check judges the delay. If
   there is a delay, nothing else can correct it before S5. **Recommended: yes.**
3. **Play a song that has no stems, from `source.<ext>`, with the voice slider hidden.** S4 acceptance 4 says
   "A song with no stems can be timed **and played**", but S4 does not own `karaoke/web/player*`. If S2 leaves
   it out, S4 hits a STOP. The cost here is one branch in the API and the mixer. **Recommended: yes.**
4. **Pause, play and seek** (Space, a progress bar in the controls). These are not named in the tasks, but a
   player without pause is hard to use, and S6 acceptance ("Pause and seek on the TV are followed") assumes
   them. **Recommended: yes.**
5. **Which browser drives the TV?** The launcher opens the default browser. `LSHandlers` has no `http` entry,
   so the default could not be read (probably Safari). Safari, Chrome and Firefox are installed. Safari's
   `decodeAudioData` on FLAC is unverified (section 9). Tell the implementer if Chrome should be forced instead.

If 1 to 4 are refused, delete the matching tests in section 5 and lines in section 3. Nothing else depends
on them.

## 1. Prerequisites checked on disk (2026-12-15)

| Check | Result |
|---|---|
| Branch / tree | `s1-cloud-engine`, clean, head `6747263` "S1: cloud engine, runners, project model and CLI". No local `main`. The implementer creates `s2-tv-player` from `s1-cloud-engine`. |
| S1 gate | `bash scripts/verify.sh S1` run again today: `S1 checks passed`, `PASS: S1`. `plans/S1/verification.md` records a real Colab run and the user's acceptance. |
| `scripts/check-plan.sh` | `PASS: 6 step(s)` |
| S2 owned paths | `karaoke/server/`, `karaoke/web/`, `Karaoke.command` do not exist. `scripts/checks/S2.sh` does not exist. |
| Dependencies | In `.venv`: fastapi 0.168.1, starlette 1.10.0, uvicorn 0.57.0 (h11; httptools absent), httpx 0.29.0, Python 3.12.15. S2 needs no new dependency, so `pyproject.toml` and `uv.lock` stay untouched (D2). |
| `.gitignore` | Ignores `songs/`, `jobs/`, audio extensions. `Karaoke.command` and `karaoke/web/player.js` are not ignored (`git check-ignore` printed nothing for them). |
| Real song for the human check | `songs/20261215-215129-144696-az-khoone-javanan/`: `fa`, `ready`, `reviewed: false`, 8 lines, 56 words, 8 flagged, word times monotonic, first line 2.68 s, last line end 161.52 s. `vocals.flac` and `instrumental.flac`: 44.1 kHz, stereo, PCM_16, 171.503 s, about 15 MB each. A second folder `songs/20261215-214641-610798-...` is the draft run: `needs_lyrics`, no lines. (Structure only was read; no lyric text was printed.) |
| Port 8765 | Nothing listening (`lsof -iTCP:8765 -sTCP:LISTEN` empty). |
| macOS firewall | `socketfilterfw --getglobalstate`: disabled. |
| JS runtime | `node`, `deno` absent. `osascript -l JavaScript` (JavaScriptCore) runs: arrow functions, classes with private fields, `?.`, `??`, `globalThis` all work; a script costs about 0.25 s; a thrown error gives exit 1; Persian text with ZWNJ comes back intact on stdout. |
| Fonts | `/System/Library/Fonts/GeezaPro.ttc`, `SFArabic.ttf`, `NotoNastaliq.ttc` exist. |
| Own-network address | `192.168.2.100`. A test server bound to `0.0.0.0` answered on it, and saw the client as `192.168.2.100`, not loopback. So S2.sh can test refusal of a non-local client for real. |

## 2. Traced facts re-verified

| Fact | Status | Evidence |
|---|---|---|
| T1 This Mac | **True for S2, partly out of date.** | Apple M1, 8 GiB (`hw.memsize` 8589934592), macOS 26.5.2. Free disk now 11,091,700 KiB (`df -k /`). `uv` is now present (`/opt/homebrew/bin/uv` 0.13.5), installed by S1 as planned. `ffmpeg`, `node` absent. `/usr/bin/python3` is 3.9.6. The orchestrator may update T1; nothing in S2 depends on the change. |
| T2 to T6 | Not used by S2. | |
| T7 Persian word timing | **Still unverified.** | S2 only displays the S1 times. No accuracy is claimed anywhere. |

Facts found while planning (read or run today):
- Starlette 1.10 `TestClient` takes `client=("192.168.1.20", 50000)`. Its default client host is `testclient`
  and its default Host header is `testserver`, so tests must pass a loopback client and a `127.0.0.1` base URL.
- Using `TestClient` prints `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated;
  install httpx2 instead`. It is only a warning. Adding `httpx2` would change `pyproject.toml` (S1's). Not done.
- `StaticFiles` serves `/static/phone/%2e%2e/player.js` as `player.js` (the ASGI path arrives decoded as
  `/static/phone/../player.js`). So a path prefix alone cannot fence off public files; the guard must reject
  dot segments (section 3).
- `uv run --frozen` exists in uv 0.13.5. `git config core.fileMode` is `true`, so the executable bit of
  `Karaoke.command` is recorded by git.

## 3. Design (within A1, A2, A10, A11 and D3)

### Server: `karaoke/server/app.py`
- `WEB_DIR = karaoke/web`. `app.mount("/static", StaticFiles(directory=WEB_DIR))`.
- **Route discovery (D3).** `discover(package="karaoke.server")` imports every module named `routes_*` in that
  package, in name order. The module contract:
  - `router`: a `fastapi.APIRouter`. Required; a module without one is an error at start-up.
  - `PUBLIC_PREFIXES`: optional tuple of paths that other devices may reach (only S6 will set it).
  - `HOME`: optional `(path, priority)`. `GET /` redirects (307) to the path with the highest priority.
    `routes_player` sets `("/player", 0)`; S3 can take over `/` with a higher number without editing S2 files.
  - `lifespan(app)`: optional async context manager. Entered at start-up in module order, through one
    `AsyncExitStack` (for S3's job queue and S6's live state).
  - If two modules declare the same method and path, `create_app` raises `RouteConflict`.
  - An import error in a routes module stops start-up. Nothing is skipped silently.
- `create_app(package="karaoke.server")` sets `app.state.route_modules` (module names), `public_prefixes` and
  `home`, and adds `GET /api/ping` returning `{"app": "karaoke-builder"}`.
- **Local-only guard (A11)**, a pure ASGI middleware for `http` and `websocket` scopes, outermost:
  1. A path with a `.` or `..` segment (after ASGI decoding): 400 (http), or close 1008 (websocket).
  2. A path equal to a public prefix, or under it on a `/` boundary: allowed.
  3. Otherwise allowed only if **both** hold:
     - the client address is loopback (`ipaddress`, also IPv4-mapped IPv6);
     - the Host header's host is `127.0.0.1`, `localhost` or `::1`. This guards against DNS rebinding.
  4. Anything else gets 403 with a short text: "Karaoke: this page only opens on the Mac that runs it."
     A websocket is closed before accept (code 1008), which the server sends as a 403 handshake.
- **Headers on every HTTP response**, including 400, 403, 404 and static files:
  - `Content-Security-Policy: default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self';
    frame-ancestors 'none'`. No page can load anything from another host, and no inline script or style
    runs. Setting CSS custom properties from JS (`el.style.setProperty`) is not blocked by CSP.
  - `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`.
  - `Cache-Control: no-cache` unless the response already sets one.
- `main(argv=None) -> int`, run as `python -m karaoke.server.app [--host H] [--port P] [--no-open]`:
  - Host defaults to `0.0.0.0` (A11: listens on the network; in S2 every route is local-only). The port is
    `$KARAOKE_PORT` or 8765. The browser opens unless `--no-open` or `KARAOKE_NO_BROWSER=1`.
  - If `http://127.0.0.1:<port>/api/ping` already answers `{"app": "karaoke-builder"}`, it prints
    `Karaoke is already running at http://127.0.0.1:<port>/`, opens the browser, and returns 0.
  - If the port cannot be bound, it prints `BLOCKED: port <p> is used by another program. Close it, or start
    with KARAOKE_PORT=<other port> ./Karaoke.command` and returns 3.
  - Otherwise it prints `Karaoke: http://127.0.0.1:<port>/ (close this window to stop)`. A daemon thread
    waits for the ping (up to 30 s), then calls `webbrowser.open("http://127.0.0.1:<port>/")`. Then
    `uvicorn.run(app, host=..., port=..., proxy_headers=False, server_header=False, access_log=False,
    log_level="warning")`. `proxy_headers=False` means no header can change the client address.
- `karaoke/server/__init__.py` holds only a docstring. Importing the server must not load any ML module.

### Player routes: `karaoke/server/routes_player.py`
All paths are under `/player` and `/api/player/` so that they cannot collide with S3's `routes_songs`.
- `HOME = ("/player", 0)`.
- `GET /player` serves `web/player_list.html`. `GET /player/{song_id}` serves `web/player.html`, or 404 if
  there is no such song.
- `GET /api/player/songs` returns `{"songs": [summary, ...]}`, sorted by case-folded title, then id. Each
  summary has `id`, `title`, `artist`, `language`, `dir`, `status`, `reviewed`, `playable`, `label` and
  `action`.
  - A `project.json` that cannot be read is listed with label `Cannot be read`, `playable: false`. It never
    gives a 500.
- `GET /api/player/songs/{song_id}` returns the summary plus:
  - `default_mode`: `words` if reviewed, else `lines` (UX12);
  - `has_voice`: true when both stems exist;
  - `audio`: `{"vocals": url, "instrumental": url}`, or `{"source": url}` when there are no stems (section 0,
    item 3);
  - `lines`: `[{start, end, flagged, words: [{text, start, end}]}]`.
- `GET /api/player/songs/{song_id}/audio/{stem}`, where `stem` is one of `vocals`, `instrumental`, `source`.
  It returns a `FileResponse`: `audio/flac` for stems, the guessed type (or `application/octet-stream`) for
  `source.*`. Any other name, or a missing file, gives 404.
- Song ids must match `^[A-Za-z0-9][A-Za-z0-9_-]*$` (S1's `new_song_id` makes only `[0-9a-z-]`) and resolve
  inside `library.songs_dir()`. Data comes from S1's `library.read` and `library.songs_dir()`, so
  `KARAOKE_HOME` works.
- Rules:
  - `dir`: `rtl` for `fa`, otherwise `ltr`.
  - `playable`: status `ready`, at least one word, last word end > 0, and either both stems or a
    `source.*` file.
  - `label`:
    - `ready` + reviewed: `Ready`
    - `ready` + not reviewed: `Not fixed yet`
    - `ready` but not playable: `Audio missing`
    - `needs_lyrics`: `Needs lyrics`
    - `queued`: `Queued`
    - `processing`: `Processing`
    - `failed`: `Failed`
  - `action`: `words` if playable and reviewed, `lines` if playable and not reviewed, else `null`.

### Web files (`karaoke/web/`): plain HTML, CSS, JS (A1), no build step
- Classic scripts only, no ES modules, so `player_core.js` runs both in the browser and under `osascript`.
- Globals are namespaced: `KaraokeCommon`, `KaraokeCore`.
- HTML refers to assets with site-absolute paths (`/static/...`).
- No inline `<script>` body, no `style=` attribute, no `on*=` attribute (all are blocked by the CSP).
- No URL with a scheme or `//` host anywhere. JS comments are written `// text`, with a space.
- `common.css`: dark page, system fonts (`system-ui`), shared button and table styles.
- `common.js`: `KaraokeCommon.getJSON(url)` (throws with the status on non-2xx) and
  `KaraokeCommon.el(tag, attrs, children)`.
- `player_list.html` + `player_list.js`: the song list (UX screen 1, play only).
  - Rows: title (`dir="auto"`), artist, label, and a link `/player/<id>?mode=<action>`: "Play" for `words`,
    "Play line by line" for `lines`. Nothing for `null`.
  - "Add song" (S3) and "Fix timing" (S4) are not here.
- `player.html` + `player.css` + `player.js`: the TV page (UX screen 4).
  - A `#lyrics` container with `p.line.current` and `p.line.next`.
  - A start overlay: title, "Loading…", then a large ▶ button.
  - An auto-hiding controls bar:
    - play/pause button;
    - `<input id="voice" type="range" min="0" max="1" step="0.1" value="0" autocomplete="off">`, labelled
      "Singer's voice";
    - progress bar (click to seek) and clock;
    - mode button;
    - lyrics delay readout;
    - fullscreen button;
    - "Songs" link.
- `player_core.js`, `globalThis.KaraokeCore`, pure logic with no DOM or audio access at load. Everything
  testable lives here:
  - `wordFill(word, t)`: 0 if `t < start`; 1 if `t >= end`; otherwise `(t - start) / (end - start)`.
    A zero-length word goes to 1 at `start`. `wordState(word, t)` is `upcoming`, `active` or `done`; the
    boundaries are the same (at `start`: `active`; at `end`: `done`).
  - `lineView(lines, t)` gives `{current, next}`:
    - line i switches away at `min(end_i + HOLD, start_{i+1})`, with `HOLD = 0.3` s (a display constant,
      not a measurement);
    - `current` is the first line not yet switched away (before the first line that is line 0, shown
      unfilled), or the last line;
    - `next` is `current + 1`, or -1;
    - no lines gives `{-1, -1}`.
  - `fills(line, t, mode)`: one fill per word. `words` uses `wordFill`. `lines` gives every word 1 once
    `t >= line.start`, else 0.
  - `direction(lang)`: `rtl` for `fa`, `ltr` for `de`/`en`. `fillSide(lang)`: `to left` or `to right`.
  - `defaultMode(song, query)`: a valid `?mode=` wins; otherwise `words` if reviewed, else `lines`.
  - Voice level helpers:
    - `clampVoice(v)` limits to [0, 1];
    - `stepVoice(v, dir)` moves ±0.1, rounded to 2 decimals.
  - `keyAction(key)` maps keys to actions:
    - `ArrowUp`/`ArrowRight`: voice +1 step;
    - `ArrowDown`/`ArrowLeft`: voice -1 step;
    - Space: toggle play;
    - `l`/`L`: toggle mode;
    - `f`: fullscreen;
    - `[` / `]`: lyrics delay -50 / +50 ms;
    - `Escape`: back to the list;
    - anything else: `null`.
  - `lyricsTime(audioPos, delayMs) = audioPos - delayMs / 1000`. `formatClock(s)` gives `m:ss`.
  - `outputTime(ctx, nowMs)`: if `ctx.getOutputTimestamp` gives `contextTime > 0` and `performanceTime > 0`,
    it is `contextTime + (nowMs - performanceTime) / 1000`. Otherwise it is
    `ctx.currentTime - (ctx.outputLatency || 0)`.
  - `createMixer(ctx, buffers)` (A10). `buffers` is `{vocals, instrumental}` or `{source}`.
    - Gain nodes are created at once. The voice gain is set to **0 before anything can start** (UX10).
    - `play()` makes one `AudioBufferSourceNode` per buffer and starts all with the **same**
      `when = ctx.currentTime + 0.05` and the same offset.
    - `pause()`, `seek(t)` (clamped to [0, duration]; restarts all sources if playing).
    - `position()` (via `outputTime`, clamped), `duration`, `playing`, `hasVoice`.
    - `setVoice(v)` uses `setTargetAtTime(clamp(v), ctx.currentTime, 0.02)` and also records the value.
      `voice()` returns it. Without a voice track it does nothing.
  - `bindVoice(slider, mixer)`: sets `slider.value` to `String(mixer.voice())`, which overrides a value the
    browser restored. On `input` it calls `mixer.setVoice(Number(slider.value))`. `syncVoice(slider, mixer)`
    is used after arrow keys.
  - `renderLine(doc, el, line)` and `applyDirection(el, lang)`:
    - one `span.word` per word, in text order, with `" "` text nodes between;
    - the word text is untouched (a ZWNJ is kept, so the word stays one span and its letters join);
    - sets `dir` and `lang` on the container.
- `player.js` (DOM wiring only):
  1. Read the id from the path and `?mode=` from the query.
  2. Fetch the song. If it is not playable, show the label and a "Songs" link.
  3. Create the `AudioContext` (suspended until a gesture). Fetch and `decodeAudioData` the buffers in
     parallel. On a decode error, show "This browser cannot play the song files (<error name>). Try Chrome."
  4. The ▶ button, Space or Enter calls `ctx.resume()`, asks for full screen (`requestFullscreen` or
     `webkitRequestFullscreen`; a refusal is ignored), then `mixer.play()`.
  5. A `requestAnimationFrame` loop:
     - `t = lyricsTime(mixer.position(), delay)`;
     - re-render the two lines when `lineView` changes;
     - write `--p` only on spans whose fill changed;
     - update the progress bar and clock;
     - at the end, pause and show "Back to songs".
  6. Arrow keys are left to the slider when it has focus, to avoid a double step.
  7. Controls hide after 3 s of playback without mouse or key activity.
  8. The delay comes from `localStorage["karaoke.lyricsDelayMs"]`. The voice is never stored: default off on
     every load.
  9. `pagehide` stops playback and closes the context.
- `player.css`:
  - `.word` uses `background-image: linear-gradient(var(--fill-dir), var(--sung) calc(var(--p) * 100%),
    var(--unsung) calc(var(--p) * 100%))`, with `background-clip: text` and `-webkit-background-clip: text`,
    and `color: transparent`.
  - `#lyrics[dir="rtl"]` sets `--fill-dir: to left`; `#lyrics[dir="ltr"]` sets `--fill-dir: to right`
    (A10: right to left for Persian).
  - Words get `padding: 0.12em 0.04em` and `line-height: 1.6`, so Persian glyph parts outside the letter
    box are still painted.
  - `#lyrics:lang(fa)` uses `font-family: "SF Arabic", "Geeza Pro", system-ui, sans-serif`.
  - There is no `letter-spacing` (it breaks Arabic-script joining).
  - Current line about 6vw (clamped), next line smaller and dimmer; `text-wrap: balance`.

### Launcher: `Karaoke.command` (A2)
```bash
#!/bin/bash
# Double-click in Finder to start Karaoke. Keep this window open; close it to stop Karaoke.
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "BLOCKED: uv is not installed. Install it with: brew install uv"
  read -r -p "Press Return to close." _
  exit 3
fi
echo "Karaoke is starting. Keep this window open; close it to stop Karaoke."
uv run --frozen python -m karaoke.server.app "$@"
status=$?
if [ "$status" -ne 0 ]; then read -r -p "Karaoke stopped (exit $status). Press Return to close." _; fi
exit "$status"
```
Committed with mode 100755 (`chmod +x` before `git add`). `KARAOKE_PORT`, `KARAOKE_NO_BROWSER` and
`KARAOKE_HOME` pass through the environment, which is how S2.sh drives it.

## 4. Files

Create (all in S2's owned paths):
- `karaoke/server/__init__.py`, `karaoke/server/app.py`, `karaoke/server/routes_player.py`
- `karaoke/web/common.css`, `karaoke/web/common.js`
- `karaoke/web/player.html`, `karaoke/web/player.css`, `karaoke/web/player.js`, `karaoke/web/player_core.js`
- `karaoke/web/player_list.html`, `karaoke/web/player_list.js`
- `Karaoke.command`
- Tests: `tests/test_server_app.py`, `tests/test_routes_player.py`, `tests/test_web_static.py`,
  `tests/test_player_js.py`, `tests/test_launcher.py`, `tests/js/player_core_cases.js`
- `scripts/checks/S2.sh` (section 7), `plans/S2/verification.md` (at the end)

Do not touch:
- `pyproject.toml`, `uv.lock`, `karaoke/library.py` and everything else of S1;
- `.gitignore`, `docs/`, `scripts/verify.sh`, `scripts/gate.py`, `.claude/`, `CLAUDE.md`;
- `karaoke/web/songs*` and `editor*`, which belong to S3 and S4.

No `conftest.py`, because it would be shared. Small helpers are repeated per test file.

## 5. Tests first

Write these before the code and see them fail. Only made-up text and synthetic audio (A13): the songs are
built with `library.new_project` + `update_timings` and `soundfile` FLAC tones in a `KARAOKE_HOME` under
`tmp_path`. No network. TestClient always gets `base_url="http://127.0.0.1:8765"` and
`client=("127.0.0.1", 50000)` unless the test is about refusal.

| File | Asserts |
|---|---|
| `test_server_app.py` | <ul><li>`create_app()` lists `karaoke.server.routes_player` in `app.state.route_modules`.</li><li>Discovery over a temporary package in `tmp_path` (on `sys.path`) with `routes_a.py`, `routes_b.py` and `helper.py`: only the two `routes_*` load; the `HOME` with the higher priority wins `/` (307); `PUBLIC_PREFIXES` is honoured; both `lifespan` hooks are entered and exited (TestClient as a context manager).</li><li>Two modules with the same method and path raise `RouteConflict`; a module without `router` fails.</li><li>**Acceptance 4:** for every route of the real app (params filled with a made-up song id), the client `192.168.1.20` gets 403. A loopback client with Host `127.0.0.1:8765` or `localhost:8765` does not. A loopback client with Host `karaoke.example` gets 403. The client `::1` with Host `[::1]:8765` passes.</li><li>The public prefix in the temporary module answers the remote client. `/pub/%2e%2e/player` and `/static/pub/%2e%2e/player.js` give 400 from any client.</li><li>A websocket route in the temporary module: remote is refused before accept, loopback is accepted.</li><li>CSP (with `default-src 'self'`, no `unsafe-inline`, no `http`), `nosniff` and `no-referrer` are on 200, 400, 403, 404 and static responses.</li><li>`/api/ping` gives `{"app": "karaoke-builder"}`.</li><li>In a subprocess with the S1-style `sys.meta_path` blocker for torch, torchaudio, demucs, whisper and librosa: `import karaoke.server.app` and `create_app()` succeed.</li><li>`main()`, with `uvicorn.run`, `webbrowser.open` and the ping/bind probes monkeypatched:<ul><li>default host `0.0.0.0`, port 8765, `proxy_headers=False`;</li><li>`KARAOKE_PORT` and `--port`; `--no-open` and `KARAOKE_NO_BROWSER=1` open nothing;</li><li>already running: no `uvicorn.run`, browser opened, returns 0, prints "already running";</li><li>port taken by something else: returns 3 and prints `BLOCKED:`.</li></ul></li></ul> |
| `test_routes_player.py` | <ul><li>The list holds `fa` and `en` ready songs, a `needs_lyrics` song and a broken `project.json`, sorted by title. Labels and actions follow section 3: `Not fixed yet`/`lines`, `Ready`/`words` for a reviewed one, `Needs lyrics`/`null`, `Cannot be read`/`null`; there is no 500.</li><li>**Acceptance 3 (server half):** detail gives `dir: "rtl"` for `fa`, `"ltr"` for `de` and `en`.</li><li>Detail words equal the project words in order; a made-up ZWNJ word stays one word.</li><li>`default_mode` is `lines` when unreviewed and `words` when reviewed. `has_voice` and both stem URLs are present with stems. Without stems but with `source.wav`: `has_voice` false, `audio` has only `source`, and it is playable. A `ready` song with no audio is `Audio missing` and not playable.</li><li>The stem route returns the exact file bytes with `audio/flac`.</li><li>`/audio/lyrics`, an unknown id, an id with a dot, and a missing stem file all give 404.</li><li>`/player` and `/player/<id>` give HTML; `/player/nope` gives 404.</li></ul> |
| `test_web_static.py` | <ul><li>**Acceptance 5 (static half):** no file in `karaoke/web/` contains `http://`, `https://` or a protocol-relative `//host`. Every `src`/`href` in the HTML is a `/static/...` or `/player...` path; each `/static/` one exists in `karaoke/web/`.</li><li>No inline `<script>` body, no `style=` attribute, no `on*=` attribute (CSP).</li><li>`<meta charset="utf-8">` is present.</li><li>**Acceptance 1 (markup half):** `#voice` is a range with `min="0"`, `max="1"`, `value="0"` and `autocomplete="off"`.</li><li>**Acceptance 3 (CSS half):** `player.css` sets `to left` under `[dir="rtl"]` and `to right` under `[dir="ltr"]`. The `fa` font stack names `Geeza Pro`. There is no `letter-spacing`.</li><li>`player.html` loads `common.js`, then `player_core.js`, then `player.js`.</li></ul> |
| `test_player_js.py` | Runs `player_core.js` followed by `tests/js/player_core_cases.js` through `osascript -l JavaScript` once per module (fixture). It parses the JSON returned by `run()`, and each case below is its own parametrized test. If `osascript` is missing, the test **fails** (it is not skipped). It also parses every `karaoke/web/*.js` in JavaScriptCore via `new Function(src)`, so a syntax error or an ES module fails. Cases: <ul><li>**Acceptance 2:** word 2.0 to 3.0 s. At 1.9: fill 0, `upcoming`. At 2.0 (start): 0, `active`. At 2.5 (middle): 0.5, `active`. At 2.999: about 0.999. At 3.0 (end): 1, `done`. At 4.0: 1. A zero-length word at 2.0: 0 at 1.99, 1 at 2.0.</li><li>`lineView` with lines [1,3], [3.2,5], [10,12]: t=0 gives {0,1}; 3.1 gives {0,1}; 3.2 gives {1,2}; 5.29 gives {1,2}; 5.3 gives {2,-1}; 100 gives {2,-1}; no lines gives {-1,-1}.</li><li>`fills` in `words` mode in the middle of word 2 of a line: [1, 0.5]. In `lines` mode: all 0 before the line start, all 1 from it.</li><li>**Acceptance 3 (logic):** `direction` `fa`/`de`/`en` gives `rtl`/`ltr`/`ltr`; `fillSide` `fa`/`en` gives `to left`/`to right`. `applyDirection` plus `renderLine` on a fake document: `fa` sets dir `rtl` and lang `fa`, `en` sets `ltr`; one `word` span per word in text order; the ZWNJ word text is intact.</li><li>`defaultMode`: reviewed gives `words`, unreviewed gives `lines`; query `words` and query `lines` win; query `x` is ignored.</li><li>`clampVoice` (-0.5, 0.3, 1.7) gives (0, 0.3, 1). `stepVoice(0.2, +1)` is exactly 0.3; it stops at 0 and at 1.</li><li>`keyAction` for each key of section 3, and `null` for `x`.</li><li>`lyricsTime(10, 150)` is 9.85. `formatClock(75.4)` is `1:15`.</li><li>`outputTime`: with no timestamp, `currentTime` 5 and `outputLatency` 0.1 give 4.9; with `{contextTime: 2, performanceTime: 1000}` at now 1500 it gives 2.5.</li><li>**Acceptance 1 (logic), fake `AudioContext`:** right after `createMixer`, the voice gain value is 0, `voice()` is 0 and no source has started. `play()` starts two sources with identical `when` and offset 0; vocals go through the voice gain and the instrumental through the other gain; the voice is still 0. `setVoice(0.6)` gives 0.6 on the node; 2 gives 1; -1 gives 0. `position()` at `when + 2.5` gives 2.5. `pause()` stops both, and the position holds while time moves on. `play()` resumes both at offset 2.5 with one `when`. `seek(7)` restarts both at 7; `seek(-3)` gives 0; `seek(99)` gives the duration. A `{source}` mixer has `hasVoice` false, one source, and `setVoice` changes nothing.</li><li>`bindVoice` with a fake slider whose value is `"0.7"` (a value restored by the browser) sets it to `"0"`; an `input` event with `"0.4"` sets the mixer voice to 0.4.</li></ul> At least 30 parametrized cases in all. |
| `test_launcher.py` | `Karaoke.command`: <ul><li>exists and is executable;</li><li>has a bash shebang and `bash -n` passes;</li><li>`cd`s to its own folder;</li><li>runs `uv run --frozen python -m karaoke.server.app`;</li><li>prints a `BLOCKED:` line when `uv` is missing. This is checked by running it with `PATH=/usr/bin:/bin`, `HOME` set to `tmp_path` and stdin from `/dev/null`, after confirming that `uv` is not in `/usr/bin` or `/bin`. Expect exit 3.</li></ul> |

## 6. Order of work (implementer; no user needed until step 7)

1. `git switch -c s2-tv-player s1-cloud-engine`. Record `df -k /` in `verification.md` notes.
2. Write the section 5 tests. Run `uv run pytest -q tests/test_server_app.py tests/test_routes_player.py
   tests/test_web_static.py tests/test_player_js.py tests/test_launcher.py` and see them fail.
3. Write the code in this order:
   1. `server/__init__`, then `app.py` (discovery, guard, headers, `main`).
   2. `routes_player.py`.
   3. `player_core.js`.
   4. The HTML and CSS.
   5. `common.js`, `player_list.js`, then `player.js`.
   6. `Karaoke.command`, with `chmod +x`.
4. Write `scripts/checks/S2.sh` exactly as in section 7. Then run `bash scripts/verify.sh S2` until it passes.
   Ruff runs with `B`: avoid `Depends(...)` in argument defaults (B008); use `Annotated`.
5. Write `plans/S2/verification.md` with the real output of `verify.sh S2`, `df -k /` before and after, and
   `du -sh karaoke/web`. Commit locally on `s2-tv-player`. Do not push.
6. Smoke check on this Mac without the TV: `KARAOKE_NO_BROWSER=1 ./Karaoke.command`, then
   `curl -s http://127.0.0.1:8765/api/player/songs`. Note the S1 song's label and action (no lyric text),
   then stop the server. Paste the output, with lyric text left out.
7. Hand over to the user for the human check (section 8). Do not fill in any result yourself.

## 7. `scripts/checks/S2.sh` (exact contents)

```bash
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
    assert r.status_code in (302, 303, 307) and r.headers["location"] == "/player", (r.status_code, r.headers)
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
if git check-ignore -q Karaoke.command karaoke/web/player.js karaoke/server/app.py; then
  fail "S2 files are git-ignored"
fi

echo "S2 checks passed"
```

Notes on the check:
- Check 5 drives the real launcher on the real network address. The "other device" part was confirmed
  possible on this Mac today (section 1). With no network address it prints a `NOTE:` and relies on
  `test_server_app.py`; it does not pass silently.
- Check 4 runs only on the `s2-tv-player` branch, so a later run on another branch does not fail for other
  steps' files.

## 8. Human check (user; results are written down by the user, never estimated)

Use the S1 song `songs/20261215-215129-144696-az-khoone-javanan` (`fa`, unreviewed, all lines flagged).
1. In Finder, double-click `Karaoke.command`. Expect a Terminal window, then the browser at
   `http://127.0.0.1:8765/player`. Write down the browser name and version.
2. The list shows that song as "Not fixed yet" with "Play line by line". The draft copy shows "Needs lyrics"
   with no button.
3. Put the browser on the TV. Click "Play line by line", then ▶: the page goes full screen and the music
   starts with no singer.
4. Watch line mode for a few lines, then press `L` for word by word. For each point, answer yes or no:
   - Do words fill from right to left?
   - Do Persian letters join correctly inside each word?
   - Is any part of a letter cut off?
   - Does the next line show below the current one?
5. The voice slider starts at 0. The slider, and the arrow keys, bring the singer in and out.
6. Delay: do the lyrics run early, late or on time against the sound from the TV? If they are off, press `[`
   or `]` until they look right, and write down the value shown.
7. Turn Wi-Fi off, reload the page, and play again (UX13: prepared songs play without internet).
8. Optional: on a phone on the same Wi-Fi, open `http://<Mac address>:8765/player`. It should show the
   refusal text.
9. Close the Terminal window. The server stops.

## 9. Risks

| Risk | Mitigation |
|---|---|
| Safari's `decodeAudioData` on FLAC is unverified. Chrome is expected to decode FLAC, but this was not checked here. | A clear error on the page names the browser problem. Human check step 1 records the browser; Chrome is installed. FLAC stays (A7). |
| Audio/lyric delay over HDMI is unknown (UX "unverified"). `getOutputTimestamp`/`outputLatency` accuracy in Safari or Chrome over HDMI is unverified. | `outputTime` uses the output timestamp when present, and the manual delay keys handle the rest (section 0, item 2). The human check measures by eye only. |
| `background-clip: text` hides glyph parts outside the word box (Persian tails and dots). | Word padding and line height (section 3). Human check step 4 asks about clipping. If it is still clipped, raise the padding (owned file). |
| The `SF Arabic` family name may not reach the browser. | `Geeza Pro` is next in the stack, and it is installed. |
| Memory: decoded stems are float32. A 171.5 s stereo stem at a 48 kHz context is about 66 MB, so about 130 MB for both. This is arithmetic, not a measurement. | Fine on 8 GB. The context is closed on `pagehide`. |
| Browser autoplay rules block sound without a gesture. | The ▶ button, Space or Enter resume the context. Decoding happens before, on a suspended context. |
| Firefox restores form values on reload, so the voice could come back non-zero. | `autocomplete="off"`, and `bindVoice` overwrites the slider from the mixer (tested). |
| The macOS firewall is off today. If it is turned on, macOS may ask about incoming connections for Python. | The TV is on the Mac itself, so loopback still works. Only S6 phones would be affected. |
| Port 8765 is taken later. | `BLOCKED:` message naming `KARAOKE_PORT` (tested). |
| `uv` is not on `PATH` when Finder opens the `.command`. | The launcher prepends `/opt/homebrew/bin` and `~/.local/bin`, and prints `BLOCKED:` if `uv` is still missing (tested). |
| The `TestClient` deprecation warning (`httpx2`) could become an error in a later Starlette. | The lock pins today's versions. If it becomes an error: STOP, because the fix is in S1's `pyproject.toml`. |
| `osascript` JS tests are Mac-only. | This project runs its tests only on this Mac; the cloud side runs the engine only. Without `osascript` the test fails, never skips. |
| The JS regex check flags a comment written `//word`. | The plan rule says comments are `// text`. The check is not weakened. |

## 10. Acceptance mapping

| Criterion | Evidence |
|---|---|
| Voice gain is 0 on load and follows the slider. | `test_player_js.py` (mixer voice 0 at creation and after `play`; `setVoice`; `bindVoice` resets a restored value and follows `input`; arrow keys through `keyAction`/`stepVoice`); `test_web_static.py` (slider `value="0"`, `autocomplete="off"`); human check step 5. |
| Word state at a given time is correct at start, middle and end of a word. | `test_player_js.py`: `wordFill`/`wordState` at 1.9, 2.0, 2.5, 2.999, 3.0, 4.0 and a zero-length word, run in JavaScriptCore; `S2.sh` check 2 (ran, not skipped, at least 30 cases). |
| `fa` lines render right to left, `de`/`en` left to right. | `test_player_js.py` (`direction`, `fillSide`, `applyDirection` on a fake DOM); `test_routes_player.py` and `S2.sh` check 5 (`dir` in the API); `test_web_static.py` (CSS gradient side per `dir`); human check step 4. |
| A host route refuses a non-local client. | `test_server_app.py` (every route, remote client and bad Host header, websocket, dot segments); `S2.sh` check 5 (real server on `0.0.0.0`, requests from the Mac's own network address, with and without a forged Host). |
| No page requests anything from the internet. | CSP `default-src 'self'` on every response (`test_server_app.py`, `S2.sh` check 5); no other-host URL in any web file or served asset (`test_web_static.py`, `S2.sh` check 5); human check step 7 (Wi-Fi off). |

## 11. Notes for the orchestrator (not S2 STOPs)

- **T1** is out of date in a harmless way: `uv` is installed now, and free disk is 11,091,700 KiB.
- **S4 "Fix timing" button.** UX screen 1 puts it on the song list, which is `karaoke/web/songs*` (S3). S3 and
  S4 run in parallel, and S4 does not own `songs*`. The orchestrator should decide now who adds that button,
  for example S3 links to `/editor/<id>` and S4 serves it.
- **Contracts S2 offers later steps**, inside S2's files, so later steps need not edit them:
  - `HOME` priority, so S3 can own `/`;
  - `lifespan` hooks for S3's queue and S6's live state;
  - `PUBLIC_PREFIXES` plus the websocket guard for S6;
  - no-stems playback for S4;
  - player links as `/player/<id>?mode=words|lines`.
- **S6 and the CSP.** The CSP is fixed in `app.py` (S2). WebSocket matching of `'self'` in Safari is
  unverified, and server-sent events over HTTP match `'self'` in any case. If S6 needs a different CSP, it is a
  change to an S2 file.

No STOP issue was found for S2. S2 needs no change outside its owned paths.

# Plan: S4, Timing editor

Planned 2026-12-15 by the planner. Target 2026-12-20. Wave W3, in parallel with S3. Depends on S2.
Authority: `docs/plan/implementation-plan.md`, Step S4. UX screen 3, UX8, UX9, UX12, the failure table
("tap timing by hand over the original song"). Architecture A10 (the editor uses an audio element so 0.75x
keeps the pitch), A11, A13. Decisions D3 (route discovery), D4 (fake runner).

**Goal.** Any song can be fixed in 15 minutes or less.

The plan is small on purpose (feature freeze 2026-12-21). Owned paths: `karaoke/server/routes_editor.py`,
`karaoke/web/editor*`, their tests, `plans/S4/`, `scripts/checks/S4.sh`. Nothing outside them is changed.

---

## 0. Open issues for the user (decide before approval)

None of these is a contradiction in the plan. Each one is a choice that is outside S4's owned paths or
outside its scope. The plan below follows the "Default" of each one.

1. **Fixing wrong words is not in S4 as scoped.** After S2 the user noted that the lyric text did not 100%
   match the singing (`plans/S2/verification.md`). S4's scope is timing only: waveform, flags, tap, drag,
   nudge, shift all, 0.75x, save. Neither UX screen 3 nor the S4 step mentions changing text. The server
   check in this plan refuses a save whose words differ from the song.
   - **A (Default).** No text editing in S4. Words are fixed **before** timing is fixed:
     - S3's plan (`plans/S3/plan.md`, section 0 item 6, awaiting approval) proposes "Edit lyrics" for a
       `ready`, unreviewed song. Only the alignment runs again, and a reviewed song is refused.
     - Without S3 item 6, the way is the CLI: correct the lyrics text file and run `uv run python -m
       karaoke.cli make <audio> <lyrics> --lang fa --runner colab`. That makes a new song folder; the old one
       stays until deleted by hand. The S1 make run of the real song took 86 s of wall clock in a warm Colab
       session (`plans/S1/verification.md`).
     - The limit of A: once a song is fixed in S4 (reviewed), its words can no longer be changed in the app.
   - **B.** Add "Edit words" to S4. Key `E` (and a button on each line) opens the line's text. On Enter the
     server re-splits it with S1's `karaoke.lyrics.normalize.tokenize` (read only, not changed). The new
     words are spread evenly over the line's old time span and the line is flagged, so the user taps it
     again. An emptied line is removed. The save accepts changed words only on lines marked `edited`; it
     writes through `library.write`, with score 0 for new words. Adding a whole new line is not part of B.
     Cost: one more route (`POST /api/editor/tokenize`), about 6 Python and 4 JS tests, and one more key in
     the help. This is roughly a fifth more work on S4.
   - **C.** After Christmas.
   - Recommendation: **A together with S3 item 6** (fix the words, then the timing). Choose **B** only if
     words must also be fixable after a song has been fixed in S4.
2. **How the user reaches the editor.** UX screen 1 puts "Fix timing" on the song list. That list is S3's
   (`karaoke/web/songs*`), and S3 is being built now. S4 does not own it, and does not own S2's
   `player_list*` either.
   - **A (Default, recommended).** Approve S3's proposed contract (`plans/S3/plan.md`, section 0 item 3).
     S3 shows "Fix timing", linking to `/editor/<song id>`, when the app has a `GET` route matching
     `^/editor/\{[^}]+\}$`. S4's `GET /editor/{song_id}` matches it. This plan also keeps the rest of
     that contract: only `/editor…` and `/api/editor…`, no `HOME`, and a link back to `/`. For S3's own
     choice (a), "Fix timing" also on a failed song with lyrics: S4 agrees, and its save sets such a song
     to `ready`. S3 may also read `editable` from `GET /api/editor/songs` instead of guessing.
   - **B.** A later small change to `karaoke/web/player_list.js` (S2's file, S5 owns `player*` next).
   - **C.** Only what S4 serves by itself: a small list at `http://127.0.0.1:8765/editor` with a "Fix
     timing" link per song (in this plan; it lives in `editor_list.*`, an owned path). The user types the
     address or bookmarks it.
   - The plan builds C in any case. With A or B there is also a link from the main song list.
3. **Re-tapping a line next to a wrong neighbour.** Acceptance 3 says "Re-tapping a line leaves other lines
   unchanged". If the new taps start before the end of the line before (that line's last word ends too
   late), the two lines overlap.
   - **A (Default).** Strict. The other line is not touched. The overlap shows as a problem on the line
     ("overlaps the line before"), and the save is blocked until it is fixed. To fix it, drag the end of the
     other line's last word, or tap that line again.
   - **B.** The re-tap trims the end of the last word of the line before, and only that one value. This
     is quicker for the user, but it relaxes acceptance 3 and needs the user's OK.
4. **A hand-timed song cannot safely be sent to the cloud again.** S1's `library.update_timings` refuses
   timings for a song with `reviewed: true`. When that happens, `runners/job.py` calls `fail()`, which sets
   the song to `failed`. A failed song is hidden from the player. So, if a song was tapped by hand because
   the cloud failed (no stems) and is later re-run to get stems for the voice slider, the job fails and the
   song stops playing. Its timings stay in `project.json`.
   - **A (Default).** Accept this for Christmas: do not re-run a song after fixing it. S3's plan, as read
     at the end of this planning session, already covers the app side. It refuses "Edit lyrics" for a
     reviewed song. Its retry route answers 409 unless the song itself is `failed`, which includes a `ready`
     song that still has an old failed job. Only the CLI (`karaoke.cli rerun <job>`) could still re-run
     such a song.
   - **B.** Change S1/S3 so that the cloud result for a reviewed song keeps the reviewed timings and only
     adds the stems. That change is outside S4.

Choices made in this plan that the user may veto (no decision needed otherwise):
- With stems, the editor plays the **voice track only** (clearest for tapping, same timeline as the player).
  It does not play the music.
- A tap sets a word's **start**. On the last word of a line, **holding Space** until the word ends sets its
  end (section 3).
- The first save keeps a copy of the automatic timings as `songs/<id>/project.auto.json`. `songs/` is
  git-ignored. The copy lets the S5 verification ("compare automatic times before and after against the S4
  hand-fixed song") still see the automatic times.

## 1. Prerequisites checked on disk (2026-12-15)

| Check | Result |
|---|---|
| Branch / tree | `main`, clean, head `a513515` "S2: intuitive delay keys and a keyboard help panel". Branches `p0-bootstrap`, `s1-cloud-engine`, `s2-tv-player`. `git worktree list` shows only the main tree, so S3's worktree did not exist yet. `plans/S3/plan.md` appeared while this plan was written (S3's planner); it was read for the contracts in section 0. |
| S2 gate | `bash scripts/verify.sh S2` was run today on `main`. Its output ended with `client 192.168.2.100: refused on 8 paths`, `S2 checks passed`, `PASS: S2` (17.8 s). `uv run pytest -q`, run on its own, gave `216 passed, 1 warning`. The progress line says `Latest implemented step: S2`. |
| `scripts/check-plan.sh` | `PASS: 6 step(s)` |
| S4 owned paths | `karaoke/server/routes_editor.py`, `karaoke/web/editor*`, `scripts/checks/S4.sh` and `plans/S4/` (before this file) did not exist. `git check-ignore` does not ignore `karaoke/web/editor.js`, `karaoke/server/routes_editor.py` or `tests/js/editor_core_cases.js` (exit 1). |
| Dependencies | `.venv`: Python 3.12, fastapi 0.168.1, starlette 1.10.0, soundfile 0.14.0 (libsndfile 1.2.2), numpy 2.5.5. S4 needs no new dependency. `pyproject.toml` and `uv.lock` stay untouched (D2). |
| Server contracts S4 relies on (S2, read only) | `create_app` discovers every `routes_*` module (D3). The `Guard` makes every non-public route answer only to this Mac. The CSP is `default-src 'self'` with no inline script or style. The player plays a song with no stems from `source.*` when status is `ready`, the last word ends after 0, and the file exists (`routes_player._load`). |
| Real song for the human check | `songs/20261215-215129-144696-az-khoone-javanan`: `fa`, `ready`, `reviewed: false`, 8 lines, 56 words, all 8 lines flagged. No overlapping words, no zero-length words. First line starts at 2.68 s and the last line ends at 161.52 s. It has `source.m4a`, `vocals.flac` and `instrumental.flac`. Only the structure was read; no lyric text was printed. |
| Tools | `osascript` (JavaScriptCore) runs. Google Chrome is installed (`/Applications/Google Chrome.app`). `node` and `deno` are absent. |

## 2. Traced facts re-verified

| Fact | Status | Evidence |
|---|---|---|
| T1 This Mac | **True for S4, out of date in a harmless way.** | Apple M1, `hw.memsize` 8589934592. `uv` 0.13.5 is now at `/opt/homebrew/bin/uv` (T1 says absent; S1 installed it). `ffmpeg`, `node` and `deno` are absent. `/usr/bin/python3` is 3.9.6. Free disk is now 14,197,744 KiB (`df -k /`), more than the 9.4 GB in T1. |
| T3 Colab sign-in / free GPU | **Out of date.** | `plans/S1/verification.md` records `colab new -s karaoke --gpu T4` giving a Tesla T4 and a real song run. Whether the account is a free one is not recorded. S4 does not use the cloud. |
| T4 torchaudio alignment API | **Out of date (now checked at runtime).** | `plans/S1/verification.md`: the doctor job found `forced_align` and `MMS_FA` present with torchaudio 2.11.1. Not used by S4. |
| T2, T5, T6 | Not used by S4. | |
| T7 Persian word timing | **Still unverified.** | S4 claims no accuracy. The 15-minute goal (UX9) is measured by the user with a stopwatch (section 8). |

Facts found while planning (run or read today):
- Starlette 1.10 `FileResponse` answers `Range: bytes=0-9` with `206`, `content-range: bytes 0-9/88244` and
  `accept-ranges: bytes`. This was checked through `create_app()` and the guard, on S2's audio route. The
  `<audio>` element needs this to seek.
- A fake job with `KARAOKE_FAKE_FAIL=separate` leaves the song `failed`, with every word at 0.0 to 0.0 and
  only `project.json` and `source.wav` in the folder. That is exactly the "no stems, tap by hand" case. Tests
  and the human check use it.
- JavaScriptCore under `osascript` has `Float32Array`, `Array.prototype.toSorted` and `.at`. It has **no
  `structuredClone`**, so `editor_core.js` copies data by hand.
- S2's `tests/test_server_app.py::test_every_real_route_refuses_other_devices` sends a GET to every route
  of the real app. It fills in only `{song_id}` and `{stem}`, so S4's route parameters use exactly these
  names.
- S2's `tests/test_web_static.py` scans **every** file in `karaoke/web/` for `http://`, `https://` and
  `//<letter or digit>`. S2's `tests/test_player_js.py` parses every `karaoke/web/*.js` as a classic script.
  Both apply to S4's files automatically. JS comments must be written `// text`, and a regex literal must
  not contain `//x`.
- pytest `-v` shows a JS case as `test_case[<name>] PASSED`. S4.sh relies on this to check that the
  acceptance cases ran.
- `library.update_timings(project, timed, force=True)` checks that the words match one to one, sets the
  times, the scores and `flagged`, and recomputes each line's start and end. `library.write` validates and
  writes atomically. S4 uses both and changes neither.

No traced fact that S4 depends on is false. No STOP.

## 3. Design (within UX screen 3, A10, A11)

### What the editor is
- **Page:** `/editor/<song id>`, with a list page `/editor` (open issue 2).
- **Audio:** one `<audio>` element (A10).
  - With stems, it plays `vocals.flac`. The waveform and the snapping use the same file.
  - Without stems, it plays `source.*` (task 4). Taps are then not snapped (no voice track), and the
    waveform shows the original song.
- **0.75×:** `audio.playbackRate = 0.75` with `preservesPitch = true`.
- **Data:** the times live in the page until **Save**. Save sends them to the server, which checks order
  and overlap, writes `project.json`, sets `reviewed: true`, and sets the status to `ready` (from `ready`,
  or from `failed` for a song tapped by hand).

### Which songs can be edited
A song is `editable` when all of these hold:
- `project.json` can be read;
- the status is `ready` or `failed`;
- it has at least one word;
- it has `vocals.flac` or a `source.*` file.

Otherwise the page and the list show a reason:
- `needs_lyrics`: "Needs lyrics first."
- `queued`: "Waiting to be processed."
- `processing`: "Being processed. Try again when it is ready."
- no words: "No words to time."
- no audio: "Audio missing."
- unreadable: "Cannot be read."

`queued` and `processing` are refused so that a job and the editor never write the same file.

### Routes: `karaoke/server/routes_editor.py`
- `router = APIRouter()`. There is no `HOME`, no `PUBLIC_PREFIXES` and no `lifespan`: the editor is
  host-only (A11) and never the home page.
- Song ids must match `^[A-Za-z0-9][A-Za-z0-9_-]*$` and the folder must resolve inside
  `library.songs_dir()` with a `project.json`; otherwise 404. This is the same rule as S2, written again
  here rather than imported from `routes_player`, so that S5/S6 changes to the player cannot break the
  editor.
- `GET /editor` serves `web/editor_list.html`. `GET /editor/{song_id}` serves `web/editor.html`, or 404.
- `GET /api/editor/songs` returns `{"songs": [summary, ...]}`, sorted by case-folded title, then id. A
  summary has:
  - `id`, `title`, `artist`, `language`, `status`, `reviewed`;
  - `editable` and `reason` (`null` when editable);
  - `flagged`: the number of flagged lines;
  - `label`: `Not fixed yet`, `Fixed` (reviewed), `Processing failed: time it by hand` (failed and
    editable), or the reason.
  An unreadable `project.json` is listed with `editable: false` and gives no 500.
- `GET /api/editor/songs/{song_id}` returns the summary plus:
  - `dir`: `rtl` for `fa`, `ltr` otherwise;
  - `version`: the sha256 hex of the `project.json` bytes, or `null` if they cannot be read;
  - `audio`: `{"kind": "voice", "url": ".../audio/vocals"}`, or `{"kind": "original", "url":
    ".../audio/source"}`, or `null`;
  - `lines`: `[{text, flagged, start, end, words: [{text, start, end}]}]`.
- `GET /api/editor/songs/{song_id}/audio/{stem}`, where `stem` is `vocals` (`audio/flac`) or `source` (the
  guessed type, or `application/octet-stream`). It returns a `FileResponse`, which serves `Range`. Any other
  stem or a missing file gives 404.
- `PUT /api/editor/songs/{song_id}`, body `{"version": str, "lines": [{"flagged": bool, "words": [{"text",
  "start", "end"}]}]}`. Checks run in this order, and the first failure answers with
  `{"detail": "<plain English>"}`:
  1. If an `Origin` header is present, it must be `http` with host `127.0.0.1`, `localhost` or `::1`;
     otherwise 403. A PUT with a JSON body always needs a CORS preflight, which this server never grants,
     so another web site cannot save.
  2. The content type must be `application/json` (a `; charset=...` is allowed); otherwise 415.
  3. No such song: 404.
  4. The body is not a JSON object with a string `version` and a list `lines`: 422.
  5. `project.json` cannot be read: 409. The song is not editable: 409 with the reason.
  6. `version` differs from the file's sha256: 409, "The song changed since this page was loaded. Reload
     the page."
  7. The number of lines differs, or the words of a line differ in number or text, or `flagged` is not a
     bool: 422, "The words differ from the song. Reload the page."
  8. `timing_problems(lines)` is not empty: 422 with the first problem and the count. The problems are:
     - a time that is not a finite number (bools and NaN are refused);
     - `start < 0`, or `start > end`;
     - `end <= 0` ("not timed yet");
     - a word that starts before the previous word in song order ends.
  9. On the first save only, if `project.auto.json` does not exist, the current `project.json` bytes are
     copied there.
  10. `library.update_timings(project, timed, force=True)` is called. Each word keeps its old `score`, and
      `flagged` comes from the body. The result is merged with `{"reviewed": true, "status": "ready"}` and
      written with `library.write`.
  11. The answer is `{"version": <new sha256>, "status": "ready", "reviewed": true}`.
- `timing_problems(lines) -> list[str]` is a pure module function, tested directly. The order of checks
  is fixed; parsing goes through `json.loads(await request.body())`, not a Pydantic model, so the messages
  stay plain. Ruff runs with `B`: no `Depends(...)` in argument defaults.

### Web files (`karaoke/web/`), plain HTML/CSS/JS, the same rules as S2
- Classic scripts only. Globals: `KaraokeCommon` (S2's, read only) and `KaraokeEditor`.
- No inline `<script>` body, no `style=`, no `on*=`.
- Positions are set with `el.style.setProperty("--x", ...)`, which the CSP allows.
- No URL with a scheme or `//` host. JS comments are `// text`.
- `editor_list.html` + `editor_list.js`: a table (title `dir="auto"`, artist, label, and a "Fix timing" link
  to `/editor/<id>` when editable). There is a link "Songs" to `/`.
- `editor.html` + `editor.css` + `editor.js` (DOM wiring) + `editor_core.js` (pure logic, tested).

#### Screen (UX screen 3)
- **Top bar:**
  - title;
  - `#play` (▶/❚❚);
  - `#slow` "0.75×" (`aria-pressed`);
  - `#snap`, a checkbox "Snap taps to the voice": on by default, and off and disabled when there are no
    onsets;
  - `#tap-all` "Tap the whole song";
  - `#shift-down` "All −100 ms" and `#shift-up` "All +100 ms";
  - `#undo`;
  - `#save`;
  - `.help-button` "Keys (?)";
  - links "Play song" (`/player/<id>?mode=words`), "Fix timing list" (`/editor`) and "Songs" (`/`).
- **`#message`**, `aria-live`: loading, problems, the save result.
- **`#tapping` banner** (hidden unless tapping): "Tapping line N: press Space as each word starts. On the
  last word of the line, hold Space until the word ends. Esc stops."
- **`#strip`:** a `<canvas id="wave">` with the waveform (peaks per 10 ms) and onset ticks. Over it are
  `#blocks`, one `div.block` per word, placed with `--x`/`--w` in percent of the view, with the word text
  (`dir="auto"`, `lang` = song language), and a `#playhead`. Time runs left to right for every language
  (a timeline). Classes: `.selected`, `.next-tap`, `.active`.
- **`#lines`:** an `<ol>`, `dir` from the song's language. Each line shows:
  - its time (`m:ss.s`);
  - its words as spans;
  - a state button `.state` ("ok" or "looks wrong"; click toggles the flag);
  - the first problem in red, if any;
  - a "Tap it again" button.
  The selected line is highlighted. The word being sung gets `.active`, and the next word to tap gets
  `.next-tap`.
- **`#keys`**, always visible at the bottom: a one-line key strip built from `HELP` entries marked
  `short` ("Space play · T tap line · Enter play line · N next wrong line · +/− nudge · S slow · ⌘S save ·
  ? all keys").
- **`#help`** overlay (hidden): `#help-list` is a `<dl>` built from `HELP`, with mouse hints. `#help-close`
  closes it.

#### Keys (user feedback: on-screen help, easy-to-guess keys, `+`/`−` not brackets, `?` or `H` for help)
`keyAction(e)` takes `{key, code, metaKey, ctrlKey, altKey, shiftKey}`. Letters are also matched by
`code` (`KeyT` and so on), so they work while a Persian keyboard layout is active.

| Key | Action | Help text |
|---|---|---|
| Space | `space` | Play / pause. While tapping: press as each word starts; hold on the last word of a line |
| T | `tapLine` | Tap the selected line again |
| Enter | `playLine` | Play the selected line |
| ↑ / ↓ | `prevLine` / `nextLine` | Previous / next line |
| ← / → | `prevWord` / `nextWord` | Previous / next word |
| N | `nextWrong` | Next line that looks wrong |
| O | `toggleOk` | Mark the line ok (or back to "looks wrong") |
| `+` (also `=`) / `−` (also `-`, `_`) | `nudgeLater` / `nudgeEarlier` | Selected word 10 ms later / earlier |
| `>` (also `.`) / `<` (also `,`) | `shiftLater` / `shiftEarlier` | Everything 100 ms later / earlier |
| S | `slow` | Slow (0.75×) on / off |
| U, ⌘Z or Ctrl+Z | `undo` | Undo |
| ⌘S or Ctrl+S | `save` | Save (marks the song fixed) |
| ? (also `؟`), H | `help` | Show / hide this help |
| Esc | `escape` | Stop tapping (the line keeps its old times), close the help, or pause |

- Other ⌘/Ctrl/Alt combinations give `null`, so the browser keeps them.
- No `[` or `]` (tested).
- Mouse hints in the help:
  - "Drag a word to move it; drag its left or right edge to change its start or end."
  - "Click the waveform to move the play position. Click a line to select it."

#### `editor_core.js`: `globalThis.KaraokeEditor`, no DOM or audio at load
Constants are unmeasured defaults, named so they can be tuned after the human check:
- `HOP = 0.01` s
- `SNAP = 0.15` s
- `RISE_DB = 10`
- `RISE_FRAMES = 5`
- `RANGE_DB = 40`
- `MIN_GAP = 0.1` s
- `PREROLL = 2` s
- `MAX_WAIT = 10` s
- `NUDGE = 0.01` s
- `SHIFT = 0.1` s
- `SLOW = 0.75`
- `SPAN = 8` s
- `UNDO_LIMIT = 100`

- `frames(channels, rate, hop)`: mono is the mean of the channels, and `h = round(rate * hop)` samples. It
  returns `{hop: h / rate, hopSamples: h, rate, peak: Float32Array, db: Float32Array}`. Per frame:
  - `peak` is the largest absolute sample;
  - `db` is `10·log10(mean square + 1e-12)`.
- `onsets(db, hop)`: "where the voice starts" (UX).
  - Frame `k` is an onset when `db[k] >= max(db) − RANGE_DB` and `db[k] − min(db[k−RISE_FRAMES..k−1]) >=
    RISE_DB`. An empty window counts as −120 dB.
  - The previous onset must be at least `MIN_GAP` before.
  - The time is `k * hopSamples / rate` (exact for whole numbers).
  - It returns a sorted array.
- `snap(t, onsets, window = SNAP)`: the nearest onset with `|onset − t| <= window`, else `t`. On a tie, the
  earlier onset wins. It uses a binary search.
- `tapTime(audioTime, nowMs, eventMs, rate)`: `audioTime − max(0, nowMs − eventMs) / 1000 * rate`. This
  takes off the time between the key press and the handler.
- `fromSong(detail)`: deep-copies the lines to `[{text, flagged, words: [{text, start, end}]}]`. Later
  edits never change `detail`.
- `neighbours(lines, li, wi)`: `{prevEnd, nextStart}` in song order (0 and `Infinity` at the ends).
- **Edits.** Each returns new lines and never mutates. An edit that has no room returns lines equal to the
  input.
  - `nudge(lines, li, wi, dt)`: moves the word's start and end by `dt`, clamped so that `prevEnd <= start`
    and `end <= nextStart`.
  - `drag(lines, li, wi, part, dt, duration)`, with `part` one of:
    - `start`: clamped to [prevEnd, end];
    - `end`: clamped to [start, min(nextStart, duration)];
    - `move`: keeps the length, and is clamped like `nudge`.
  - `shiftAll(lines, dt)`: every word moves by `max(dt, −firstStart)`.
  - `toggleFlag(lines, li)`.
- `tapFrom(lines, li)`: `max(0, min(start_li − PREROLL, prevEnd − 0.5), start_li − MAX_WAIT)`.
  - It starts 2 s before the line.
  - If the line may be placed late, it starts before the end of the previous line.
  - It never waits more than 10 s.
  - For the whole song, playback starts at 0.
- `createTapper(lines, {first, last, onsets, window})` returns a state machine:
  - **`down(t)`** sets the start of the next word:
    - `s = snap(t)`, but `s = t` if the snap would land at or before the previous start in this pass;
    - a `t` at or before the previous start is ignored (returns `false`);
    - if the word is not the first of its line, the previous word's end is set to `s`.
  - **`up(t)`** acts only when the pending word is the last of its line:
    - the end is `max(t, start)`;
    - the line is committed with `flagged = false`;
    - the cursor moves to the next line, or the tapper is `done` after line `last`.
  - **`next()`** gives `{line, word}`, or `null` when done.
  - **`working()`** gives the lines including the line in progress (for drawing).
  - **`result()`** gives the lines with only the committed lines changed. On Esc the page keeps
    `result()`: a single line comes back as it was, and in the whole song the finished lines are kept.
  - Lines outside `first..last` are never touched (acceptance 3). Overlaps with them are left to
    `problems`.
- `problems(lines, duration)`: `[{line, word, kind, text}]`, at most one per line, in order. `kind` is one
  of:
  - `untimed` (end ≤ 0);
  - `order` (start > end);
  - `overlap` (starts before the previous word ends);
  - `late` (end > duration + 0.05, only when the duration is known).
- `nextWrong(lines, li, problems)`: the next line after `li` that is flagged or has a problem, wrapping
  around; −1 if none.
- `toSave(lines)`: `{lines: [{flagged, words: [{text, start, end}]}]}`. The numbers are passed through
  unchanged (no rounding), so untouched lines are saved exactly as they were.
- `createHistory(limit)`: `push(lines)` and `undo()` (returns the lines, or `null`). Each tap pass, drag,
  nudge, shift and flag toggle pushes one snapshot.
- `keyAction(e)`, `HELP` (`[{keys, text, actions: [...], short}]`), `formatTime(s)` (`m:ss.s`).
- View helpers:
  - `lineWindow(lines, li)`: `{start: max(0, start − 1), span: max(SPAN, length + 2)}`;
  - `follow(view, t)`: keeps the playhead between 15% and 85% of the span;
  - `toX(t, view)`: a percentage.

#### `editor.js`: DOM wiring
1. Read the id from the path. `getJSON` the detail. If it is not editable, show the reason and the links,
   and stop.
2. Set `audio.src` to the detail's audio URL with `preload="auto"`, then wait for `loadedmetadata` to get
   the duration.
3. **Waveform.** `fetch` the same URL, then `decodeAudioData` on `new OfflineAudioContext(1, 1, 22050)`.
   This needs no user gesture and plays nothing. Then `frames` and drop the buffer. Onsets are computed
   only when `audio.kind === "voice"`.
   - On a decode error: "No waveform: this browser cannot read the song file (<name>). Taps are not
     snapped." Editing still works.
4. A `requestAnimationFrame` loop:
   - moves the playhead;
   - follows it while playing;
   - marks the active word and line;
   - in "play line" mode, pauses at `line end + 0.5 s`.
5. **Keys.**
   - `keydown`: ignore `event.repeat` for Space and for tapping. Call `preventDefault` on every handled
     key. When tapping starts, blur the focused element, so that Space cannot also click a focused button.
     Also call `preventDefault` on Space `keyup`.
   - While tapping: Space `keydown` calls `tapper.down(tapTime(audio.currentTime, performance.now(),
     event.timeStamp, audio.playbackRate))`, and `keyup` calls `tapper.up(...)`. When the tapper is
     `done`, pause and apply `result()`.
   - Losing window focus while tapping counts as Esc.
6. **Tap a line.** Push the history, then `audio.currentTime = tapFrom(...)`, then `play()`, then show the
   banner. **Tap the whole song** is the same with `first = 0`, `last = n − 1`, starting from 0.
7. **Mouse.**
   - `pointerdown` on a block: within 6 px of an edge means `start` or `end`, otherwise `move`. Use
     `setPointerCapture`.
   - `pointermove`: `drag(snapshot, ..., dx / stripWidth * view.span, duration)`.
   - `pointerup`: push the history if anything changed; a click without movement selects the word.
   - A click on the canvas seeks. A click on a line selects it and seeks to its start.
8. **Save.**
   - If `problems` is not empty: show the first one, select its line, and do not send.
   - Otherwise `fetch(PUT, JSON, {version, ...toSave(lines)})`.
     - 200: store the new version, clear `dirty`, and show "Saved. The song is marked fixed." with the
       "Play song" link.
     - Otherwise: show `detail`.
9. `beforeunload` warns while there are unsaved changes. Nothing is kept in `localStorage`.

### Why these choices
- **The waveform and onsets are computed in the browser, not on the server.** Without stems the source is
  often `.m4a` (like the S1 song). libsndfile cannot read `.m4a`, and there is no ffmpeg on the Mac (A12),
  while Chrome can. One code path serves both cases.
- **Energy-rise onsets, not spectral flux.** This is small and testable in JavaScriptCore, and it matches
  "where the voice starts". S5 adds better onset snapping in the cloud. Legato singing may give few onsets;
  then taps stay where they were tapped, which does no harm.
- **Tap = start, hold on the last word = end.** Inside a line, each word ends where the next one starts, as
  karaoke fill expects. The last word of a line has no next word, and holding the key gives its end
  without a magic length. Rejected: holding every word (twice the timing error); an extra tap at the end of
  each line (ambiguous when tapping the whole song).

## 4. Files

Create (all in S4's owned paths):
- `karaoke/server/routes_editor.py`
- `karaoke/web/editor.html`, `editor.css`, `editor.js`, `editor_core.js`, `editor_list.html`,
  `editor_list.js`
- Tests: `tests/test_routes_editor.py`, `tests/test_editor_js.py`, `tests/test_editor_static.py`,
  `tests/js/editor_core_cases.js`
- `scripts/checks/S4.sh` (section 7), `plans/S4/verification.md` (at the end)

Do not touch:
- S1's files: `pyproject.toml`, `uv.lock`, `karaoke/library.py`, `karaoke/lyrics/`, `karaoke/runners/`,
  `karaoke/engine/`, `karaoke/cli.py`.
- S2's files: `karaoke/server/{__init__,app,routes_player}.py`, `karaoke/web/{common,player}*`,
  `Karaoke.command`, and S2's tests (`test_web_static.py` keeps scanning the new files by itself).
- S3's files: `karaoke/download.py`, `karaoke/lyrics/lrclib.py`, `karaoke/server/{jobs,routes_songs}.py`,
  `karaoke/web/songs*` and S3's tests.
- `.gitignore`, `docs/`, `scripts/verify.sh`, `scripts/gate.py`, `scripts/check-plan.sh`, `.claude/`,
  `CLAUDE.md`.

There is no `conftest.py`; helpers are repeated per test file.

## 5. Tests first

Write these before the code and see them fail. Use only made-up text and synthetic audio (A13): songs come
from `library.new_project` + `update_timings`, or from `job.create_song` + the fake runner, with
`soundfile` tones in a `KARAOKE_HOME` under `tmp_path`. No network. TestClient always gets
`base_url="http://127.0.0.1:8765"` and `client=("127.0.0.1", 50000)`.

| File | Asserts |
|---|---|
| `test_routes_editor.py` | <ul><li>**List:** a `ready` song with stems (unreviewed), a reviewed one, a `failed` song with words and only `source.wav`, a `needs_lyrics` song, a `processing` song, a `ready` song with no audio, and a broken `project.json`. The first three are `editable`, with labels `Not fixed yet`, `Fixed` and `Processing failed: time it by hand`. The others are not editable and have the reasons from section 3. The list is sorted by title, with no 500.</li><li>**Detail:** `dir` is `rtl` for `fa` and `ltr` for `en`. Audio is `voice` and `.../audio/vocals` with stems, `original` and `.../audio/source` without. `version` equals the sha256 of the file bytes. Lines and words equal the project's, in order; a made-up ZWNJ word stays one word.</li><li>**Audio:** exact bytes; `Range: bytes=0-99` gives 206 and the first 100 bytes. `instrumental`, `lyrics`, a missing file, an unknown id and an id with a dot give 404.</li><li>**Pages:** `/editor` and `/editor/<id>` give HTML; `/editor/nope` gives 404.</li><li>**Acceptance 1 (server half):** `timing_problems` on its own: ordered lines give `[]`. These each give a problem: an overlap across a line boundary, an overlap inside a line, start > end, a negative start, `end <= 0`, NaN, `Infinity`, `True` as a time, and a string time. Touching words (`end == next start`) and zero-length words with end > 0 are fine.</li><li>**Save:** a good PUT gives 200 and writes the times, with old scores kept, `flagged` as sent, `reviewed: true`, `status: ready`, and a new `version` equal to the file's sha256. Unknown top-level keys are kept. `project.auto.json` equals the bytes before the first save and is not rewritten by a second save.</li><li>**Refused saves leave `project.json` byte for byte unchanged:** overlap (422), different word text (422), one word fewer (422), one line fewer (422), stale version (409), status `processing` (409), `needs_lyrics` (409), body not JSON (422), `content-type: text/plain` (415), `Origin: http://karaoke.example` (403), `Origin: null` (403). `Origin: http://127.0.0.1:8765` is accepted. An unknown song gives 404.</li><li>**Acceptance 4:** the `failed` no-stems song from `KARAOKE_FAKE_FAIL=separate` (every word at 0.0) is editable with `original` audio. A PUT with ordered times gives 200; the song is `ready` and `reviewed`. Then `/api/player/songs/<id>` gives `playable: true`, `has_voice: false`, `audio` with only `source`, and `label: Ready`. The S2 audio route serves the source bytes.</li><li>Each editor route answers 403 to the client `192.168.1.20`, and the PUT does too (S2's guard; a direct check, so that a later change to the guard cannot drop it silently).</li></ul> |
| `test_editor_static.py` | <ul><li>`editor.html` and `editor_list.html`: no inline `<script>` body, no `<style>`, no `style=`, no `on*=`; scripts have a `src` and are not modules. Every `src`/`href` is `/`, `/static/...`, `/editor...` or `/player...`, and each `/static/` one exists. `<meta charset="utf-8">`.</li><li>`editor.html` loads `/static/common.js`, then `/static/editor_core.js`, then `/static/editor.js`. `editor_list.html` loads `common.js`, then `editor_list.js`.</li><li>`editor.html` has `<audio id="audio">`, `<canvas id="wave">`, `#blocks`, `#lines`, `#play`, `#slow`, `#snap` (checkbox), `#tap-all`, `#shift-down`, `#shift-up`, `#undo`, `#save`, a `.help-button`, `#keys` (visible: no `hidden`), and `#help` (`hidden`) with `#help-list` and `#help-close`.</li><li>`editor.css`: `:lang(fa)` names `Geeza Pro`; there is no `letter-spacing`.</li><li>No `karaoke/web/editor*` file contains `http://`, `https://` or `//<letter or digit>`.</li></ul> |
| `test_editor_js.py` | Runs `editor_core.js` followed by `tests/js/editor_core_cases.js` once through `osascript -l JavaScript`, in the same way as `test_player_js.py`. Each case is its own parametrized test, and `test_all_cases_ran` checks that the names are unique and that all of them ran. Without `osascript` it **fails**, never skips. At least 45 cases (named below; the names are ASCII). |

Cases in `tests/js/editor_core_cases.js` (synthetic signals are built in JS with `Float32Array`, 8000 Hz,
silence and 440 Hz bursts; text is made up):
- Waveform and onsets:
  - `frames: hop and length`
  - `frames: peak of a tone`
  - `onsets: silence gives none`
  - `onsets: bursts at 1.0 and 2.0`
  - `onsets: a quiet burst below the range is ignored`
  - `onsets: a jump in loudness without silence counts`
  - `onsets: two rises within 0.1 s give one onset`
  - `onsets: a tone from time 0 gives an onset at 0`
- **Acceptance 2:**
  - `snap: a late tap near an onset moves to it` (1.08 to 1.0)
  - `snap: an early tap near an onset moves to it` (0.92 to 1.0)
  - `snap: a tap far from any onset stays` (1.5 stays)
  - `snap: just outside the window stays` (1.16 stays)
  - `snap: no onsets keeps the tap`
  - `snap: picks the nearer of two onsets`
  - `tap: late tap over synthetic audio moves to the onset` (signal, then `frames`, `onsets`, `createTapper`)
  - `tap: far tap over synthetic audio stays`
- `tapTime: subtracts the handler delay scaled by the rate` (10.0 s, 50 ms, 0.75 gives 9.9625)
- `tapTime: an event after now changes nothing`
- Tapper:
  - `tapper: taps set starts, the next start ends a word, the release ends the line`
  - **Acceptance 3:** `tapper: re-tapping a line leaves other lines unchanged` (deep equality of every
    other line, also when the taps overlap a neighbour)
  - `tapper: an overlap with the line before is reported, not fixed`
  - `tapper: a release on a middle word is ignored`
  - `tapper: snapping never goes back past the previous tap`
  - `tapper: a tap at or before the previous tap is ignored`
  - `tapper: cancel keeps the line as it was`
  - `tapper: whole song goes line to line and is done after the last release`
  - `tapper: cancel in the whole song keeps the finished lines only`
  - `tapper: a finished line is no longer flagged`
- `tapFrom: two seconds before the line`
- `tapFrom: before the end of the line before when the line may be late`
- `tapFrom: waits at most ten seconds`
- Edits:
  - `nudge: moves a word by 10 ms`
  - `nudge: stops at the neighbour`
  - `nudge: never below zero`
  - `drag: start edge stays between the previous end and its own end`
  - `drag: end edge stops at the next start and at the duration`
  - `drag: move keeps the length and the order`
  - `shiftAll: moves every word`
  - `shiftAll: stops at zero`
- `problems: untimed, overlap, order and past the end`
- **Acceptance 1:** `edits keep order: seeded random edits never create a problem`. 300 operations with a
  seeded generator (mulberry32): nudge, drag (all three parts), shiftAll, toggleFlag, and tapper passes with
  increasing random taps inside the line's free gap. Start from a problem-free made-up song. After each
  edit, `problems` is `[]`, and `toSave` gives words in song order with `start <= end` and `end <= next
  start`.
- `toSave: words in order with text, start, end and flags only`
- `toSave: untouched numbers are passed through exactly`
- `fromSong: edits never change the song data`
- `nextWrong: next flagged or problem line, wrapping`
- `history: undo restores the previous lines and keeps the limit`
- Keys and help:
  - `keys: each mapped key` (the table in section 3)
  - `keys: letters by physical key on a Persian layout` (`{key: "ف", code: "KeyT"}` gives `tapLine`)
  - `keys: Cmd or Ctrl with S saves and with Z undoes, other combinations are left alone`
  - `keys: no bracket keys`
  - `help: every action has a help line and every help line an action`
  - `help: the short strip names play, tap, nudge, save and help`
- View:
  - `formatTime: minutes, seconds and tenths`
  - `view: lineWindow, follow and toX`

## 6. Order of work (implementer; no user needed until step 7)

1. Work on branch `s4-timing-editor`, made from `main`. In an orchestrator worktree, rename its branch:
   `git branch -m s4-timing-editor`. Record `df -k /` in the notes for `verification.md`. A worktree gets
   its own `.venv` from `uv run`; that is expected.
2. Write the section 5 tests. Run `uv run pytest -q tests/test_routes_editor.py tests/test_editor_js.py
   tests/test_editor_static.py` and see them fail.
3. Write the code in this order:
   1. `routes_editor.py` (`timing_problems` first);
   2. `editor_core.js`;
   3. `editor.html` and `editor.css`;
   4. `editor_list.html` and `editor_list.js`;
   5. `editor.js`.
4. Write `scripts/checks/S4.sh` exactly as in section 7. Run `bash scripts/verify.sh S4` until it passes.
   Also run `bash scripts/verify.sh S2`: it must still pass with the new routes and files.
5. **Smoke check in Chrome** (no lyric text written anywhere):
   - Run `KARAOKE_HOME=<tmp> KARAOKE_NO_BROWSER=1 uv run python -m karaoke.server.app --port <p>` with one
     made-up fake song with stems and one with `KARAOKE_FAKE_FAIL=separate`.
   - In Chrome (headless is fine), open each editor page. Note:
     - whether the waveform draws;
     - whether `audio.duration` is known;
     - whether the help opens with `?`;
     - whether a save gives 200.
   - Paste what was seen into `verification.md`, and also what was not covered. This is a check, not a
     measurement; claim nothing about timing quality.
6. Write `plans/S4/verification.md` with the real output of `verify.sh S4` and `verify.sh S2`, `df -k /`
   before and after, and `du -sh karaoke/web`. Commit locally on `s4-timing-editor`. Do not push.
7. Hand over to the user for the human check (section 8). Do not fill in any result.

## 7. `scripts/checks/S4.sh` (exact contents)

```bash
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
```

Notes on the check:
- Check 5 runs the real `editor_core.js` on the data the real server gave, and saves its output through the
  real server. This closes the gap between JS tests and Python tests: the payload shape is checked end to
  end without a browser. The exact numbers hold because the onset frames start on whole samples
  (`14400/8000` and `20800/8000`), and JSON passes doubles through unchanged.
- In check 5, the fake runner gives the 6-word song evenly spaced times (slot 6/7 s). The first line ends at
  about 1.543 s and the third line starts at about 3.429 s, so the new second line (1.8 to 3.3 s) fits
  between them.
- Check 4 runs only on `s4-timing-editor`. On any other branch it prints a `NOTE`, and does not pass
  silently.
- `git check-ignore` is used without `-q`, because with several paths `-q` gives exit 128 (S2 deviation 6).

## 8. Human check (user; results are written down by the user, never estimated)

Use Chrome. Keep a stopwatch at hand.
1. Double-click `Karaoke.command`. Open `http://127.0.0.1:8765/editor`, or "Fix timing" on the song list if
   S3 added it (open issue 2). The list shows the S1 song `20261215-215129-144696-az-khoone-javanan` as
   "Not fixed yet", with "Fix timing".
2. Open it.
   - Yes or no: is the key strip visible at the bottom?
   - Does `?` or `H` open the full key help, and does Esc close it?
   - Are the keys easy to guess? Note any key you would change.
3. **Start the stopwatch.** Fix the whole song:
   - `N` goes to the next line that looks wrong, `Enter` plays it, and `T` taps it again.
   - Hold Space on the last word of each line.
   - Use `O` for a line that is fine, drag or `+`/`−` for single words, and `S` for 0.75×.
   - Save with ⌘S. **Stop the stopwatch** and write down the minutes (UX9: 15 or less).
4. At 0.75×, yes or no: is the voice at its normal pitch?
5. Click "Play song". In word-by-word mode on the TV, do the words fill in time with the singing? Write
   down the lines that are still off. If everything is early or late by the same amount, that is the
   lyrics delay (`+`/`−` in the player); note the value.
6. Undo: in the editor, tap a line badly on purpose, then press `U`. The old times come back.
7. **A song with no stems (acceptance 4).** Use the same song file and lyrics file as in S1, both outside
   the repo:
   `KARAOKE_FAKE_FAIL=separate uv run python -m karaoke.cli make <audio> <lyrics> --lang fa --runner fake
   --title "hand timing test"`.
   It ends with `FAILED` on purpose. In the editor list the song shows "Processing failed: time it by
   hand".
   - Open it. Use "Tap the whole song" (at 0.75× if you like), save, and play it. There is no voice slider.
   - Write down whether it plays, and whether the words fit.
   - Afterwards you may delete that folder under `songs/` by hand.
8. Close the Terminal window.

## 9. Risks

| Risk | Mitigation |
|---|---|
| `audio.currentTime` in Chrome may lag or lead the sound by some amount (output latency, update rate). The player uses Web Audio with output-timestamp correction (S2), so the two time bases may differ. Not measured. | `tapTime` removes the handler delay; snapping pulls taps to voice onsets. Human check step 5 judges the result in the player, and the player's lyrics delay (`+`/`−`) fixes a constant offset. If the offset is large and constant, add a fixed editor correction later (owned file). |
| AAC `.m4a` sources: `decodeAudioData` (player, waveform) and `<audio>` (editor) may handle the encoder delay differently (A7). Not measured. | It only matters without stems, where snapping is off. Human check step 7 plays a hand-timed m4a song in the player. |
| The energy-rise onset detector and its thresholds are unmeasured. Legato Persian singing may give few onsets, or onsets on breaths. | The window is only 0.15 s, and with no onset in it the tap stays. "Snap taps to the voice" can be switched off. Undo, nudge and drag remain. The constants are named for tuning after the human check. |
| Space also clicks a focused button (an S2 review note for the player). | Blur when tapping starts; `preventDefault` on Space `keydown` and `keyup`; ignore `event.repeat`. |
| A Persian keyboard layout changes `event.key` for letters. | Letters are also matched by `event.code` (tested). `؟` opens the help. |
| A `keyup` is lost when focus leaves the window during a hold. | `blur` while tapping counts as Esc. The finished lines are kept. |
| The pre-roll (`tapFrom`) starts too late for a line placed far too late. | It starts before the end of the line before, but at most 10 s early. Otherwise Esc, and "Tap the whole song" as the fallback (UX9). |
| A save is refused as stale (409) after a job or another tab changed the file; unsaved work is lost on reload. | Editing is refused for `queued` and `processing` songs, so a job cannot run during an edit. The message says what happened. This is rare for one user. |
| Overlaps from a strict re-tap block the save (open issue 3, default A). | The problem names the line, `N` jumps to it, and dragging the neighbour's last word end fixes it. |
| Memory: decoding at 22,050 Hz, a 171.5 s stereo voice track is about 30 MB of float32. This is arithmetic, not a measurement. | The buffer is dropped once peaks and onsets are computed. |
| `OfflineAudioContext.decodeAudioData` at 22,050 Hz in Chrome is not checked here. | Smoke check in order-of-work step 5. On failure the page says so, and tapping still works without the waveform. |
| A hand-timed (reviewed) song re-run in the cloud ends up `failed` (open issue 4). | Default: do not re-run it. |
| The editor files grow S2's `test_web_static.py` and `test_player_js.py` parametrisations. | Expected. Both must stay green (order-of-work step 4 runs `verify.sh S2` as well). |

## 10. Acceptance mapping

| Criterion | Evidence |
|---|---|
| Saved timings are monotonic and never overlap. | `test_routes_editor.py` (`timing_problems` cases; refused saves leave the file byte for byte unchanged); `test_editor_js.py` ("edits keep order", 300 seeded edits; `problems`; `toSave`); `S4.sh` check 5 (an overlapping save is refused; the JS-made save is in order on disk). |
| A late tap near an onset moves to the onset; one far from any onset stays. | `test_editor_js.py` (`snap` cases, and the two `tap: ... over synthetic audio` cases); `S4.sh` check 2 (those cases passed) and check 5 (the 1.88 s tap is saved as 1.8 s, the 2.95 s tap stays). |
| Re-tapping a line leaves other lines unchanged. | `test_editor_js.py` (`tapper: re-tapping a line leaves other lines unchanged`; overlap reported, not fixed); `S4.sh` check 5 (lines 1 and 3 on disk equal their old values exactly). |
| A song with no stems can be timed and played. | `test_routes_editor.py` and `S4.sh` check 5 (a failed song with only `source.wav` is editable with the original audio, the hand-tapped save makes it `ready`, and the player API gives `playable`, `has_voice: false` and only `source`); human check step 7. |
| Goal: any song fixed in 15 minutes or less (UX9). | Human check step 3, with a stopwatch. Nothing is claimed before that. |

## 11. Notes for the orchestrator (not S4 STOPs)

- **S3 contract** (open issue 2, A). S4 matches S3's proposed contract: `GET /editor/{song_id}`, only
  `/editor…` and `/api/editor…`, no `HOME`, and a link back to `/`. A hand-timed save moves `failed` to
  `ready` with `reviewed: true`. S3's plan already refuses Retry for a song that is not `failed` (open
  issue 4); keep it that way if S3's plan changes.
- **T1, T3, T4** are out of date (section 2). The orchestrator may update them; S4 does not depend on it.
- **Player keys and a Persian keyboard layout.** S2's player matches letters by `event.key` only, so `L`,
  `F` and `H` do nothing while a Persian layout is active. That is a small fix in `player_core.js` (S5
  owns `player*` next). It is not S4's to change.
- S4 adds no dependency and no `conftest.py`, and does not change the CSP or the guard.

## Approval (2026-12-15)

The user approved this plan ("go ahead") with the orchestrator's recommendations: words are fixed through S3 "Edit lyrics" before timing (no text editing in S4); S2.sh may accept /songs (orchestrator, after merge); a small player follow-up after merge; strict overlap on re-tap; hand-timed songs are not rerun; a draft may run before "Looks right" when the user presses it; web search uses Google; the stated defaults stand.

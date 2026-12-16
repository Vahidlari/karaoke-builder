**Latest implemented step:** S2
**Latest completed wave:** W2

# Implementation plan — Karaoke Builder

For agents that have not seen the design conversations. Read first: `docs/design/ux-spec.md` (UX#),
`docs/architecture/architecture.md` (A#). This plan is authoritative for step detail, `/build-step` for process.
**Models:** planner and verifier on opus, implementer on sonnet.

## Deadline and cut order
Songs are played on 2026-12-24. Feature freeze 2026-12-21.

| Target | Steps |
|---|---|
| 12-17 | S1 |
| 12-18 | S2 |
| 12-20 | S3, S4 |
| 12-19 | S7, S8, S9 |
| 12-21 | S5, S6 |

Cut first: S6, then S5. S1–S4 are the usable product. S7 is built before S5 and S6.

## Traced facts
Re-verify before relying on one. If false: STOP and report.

### T1 — This Mac
Measured 2026-12-15: Apple M1, 8 GB RAM, 9.4 GB free disk. `ffmpeg`, `uv`, `node` absent; `python3` is 3.9.6;
`git`, `gh`, `brew` paths present (`which`).

### T2 — Colab CLI needs Python 3.12 or newer
Read from its `pyproject.toml` (github.com/googlecolab/google-colab-cli). macOS and Linux only.
Commands documented: `colab new -s N --gpu T4`, `upload`, `exec -f`, `download`, `stop`.

### T3 — Colab sign-in: read from source; free GPU: unverified
Updated 2026-12-15 from the `google-colab-cli` v0.8.1 source, not yet run. Without
`~/.colab-cli-oauth-config.json` the CLI uses a bundled OAuth config; sign-in is a code pasted into the terminal.
No source states that a free account gets a T4 through the CLI.

### T4 — torchaudio alignment API: unverified
`forced_align` and `MMS_FA` were announced for removal in 2.9; one source says `forced_align` was kept.
Pin a version on the cloud side and confirm both exist before building on them.

### T5 — yt-dlp: unverified
YouTube extraction may require an external JavaScript runtime (for example Deno).

### T6 — LRCLIB coverage of the chosen Persian songs: unverified

### T7 — Persian word timing on sung audio: unverified
No accuracy figure exists for this project. Never claim one without a measurement.

## Design decisions
UX1–UX13 and A1–A13 are locked. Additional:

### D1 — S1 runs the riskiest path first
Colab and Persian alignment are unproven (T3, T7). Rejected: building the UI first on fake data.

### D2 — S1 declares every dependency and the project model
Rejected: later steps editing `pyproject.toml` or `library.py`, which would block parallel work.

### D3 — The server loads every `routes_*.py` module by itself
Rejected: a central route list that parallel steps would both edit.

### D4 — A `fake` runner drives all UI work and tests
Rejected: needing a GPU session to develop or test screens.

## Step matrix
| Step | Wave | Depends on | Owns (writes) | Gate, checked on disk |
|---|---|---|---|---|
| S1 | W1 | — | `pyproject.toml`, `karaoke/{__init__,cli,library}.py`, `karaoke/engine/`, `karaoke/runners/`, `karaoke/lyrics/{__init__,normalize}.py`, `notebooks/`, their tests | `verify.sh S1` passes and `plans/S1/verification.md` records a real cloud run, or the user accepts the notebook fallback |
| S2 | W2 | S1 | `karaoke/server/{__init__,app,routes_player}.py`, `karaoke/web/{common,player}*`, `Karaoke.command`, their tests | `verify.sh S2` passes |
| S3 | W3 | S2 | `karaoke/download.py`, `karaoke/lyrics/lrclib.py`, `karaoke/server/{jobs,routes_songs}.py`, `karaoke/web/songs*`, their tests | `verify.sh S3` passes |
| S4 | W3 | S2 | `karaoke/server/routes_editor.py`, `karaoke/web/editor*`, their tests | `verify.sh S4` passes |
| S7 | W4 | S4 | `karaoke/library.py`, `karaoke/server/routes_editor.py`, `karaoke/web/editor*`, their tests, `docs/design/ux-spec.md` | `verify.sh S7` passes |
| S8 | W4 | S7 | `karaoke/library.py`, `karaoke/server/routes_{editor,player}.py`, `karaoke/web/{editor,player}*`, their tests, `.gitignore`, `docs/design/ux-spec.md` | `verify.sh S8` passes |
| S9 | W4 | S8 | `karaoke/library.py`, `karaoke/server/routes_{editor,player}.py`, `karaoke/web/{editor,player}*`, their tests | `verify.sh S9` passes |
| S5 | W4 | S3, S4 | `karaoke/engine/refine.py`, `karaoke/web/player*`, their tests | `verify.sh S5` passes |
| S6 | W5 | S5 | `karaoke/server/routes_phone.py`, `karaoke/web/phone*`, `karaoke/web/player*`, their tests, `docs/design/ux-spec.md` | `verify.sh S6` passes |

S3 and S4 may run in parallel. S5 is put off; S6 is built on S9. Every step also owns its `plans/<id>/` and
`scripts/checks/<id>.sh`. A change outside owned paths is a STOP.

## Step S1 — Cloud engine and runners
**Goal.** A song and its lyrics become `vocals.flac`, `instrumental.flac` and word timings in `project.json`.
**In scope.** Package setup, project model, fa/de/en normalization, separation, alignment, transcription draft,
`colab`, `notebook`, `fake` runners, a `local` stub, CLI.
**Out of scope.** Any UI, download, lyrics lookup, refinement.
**Mandatory reading.** `initial-description.md` sections 2–5; A3–A9, A12; T2–T4.
**Tasks.**
1. Install `uv` (brew) and Python 3.12; declare all dependencies, ML ones only in the `ml` extra (D2).
2. `library.py`: the schema in the architecture, read, write, validate, update timings.
3. Normalize: ي/ك to ی/ک, strip tatweel and diacritics, keep ZWNJ, never split a word on it.
4. Job bundle in and out (A4, A6). Engine: `htdemucs_ft`; MMS alignment, whole song then per line; flag low scores.
5. Runners and `python -m karaoke.cli make <audio> <lyrics> --lang fa --runner colab`.
6. Notebook for the manual fallback that runs the same job bundle.
**Acceptance.**
- [ ] A word containing ZWNJ stays one word; Arabic ي/ك are converted.
- [ ] The `fake` runner turns a job into a valid `project.json` with one timing per lyric word, in order.
- [ ] A failed job keeps its folder and can be rerun.
- [ ] Importing the base package does not import `torch`.
- [ ] A real cloud run yields both stems and timings, with duration recorded.
**Verification.** `scripts/verify.sh S1`, then `uv run python -m karaoke.cli make <audio> <lyrics> --lang fa --runner colab`.
**Human check.** Sign in to Google; listen to both stems; spot-check five word times.

## Step S2 — TV player
**Goal.** A ready song plays full screen with word-by-word highlighting and a voice slider.
**In scope.** Server with route discovery (D3), song list (play only), player, double-click launcher.
**Out of scope.** Adding songs, editing, countdown, phones.
**Mandatory reading.** UX screens 1 and 4; UX8, UX10, UX13; A1, A2, A10, A11.
**Tasks.**
1. FastAPI app; host routes answer only to the Mac itself.
2. Web Audio mix of both stems; voice gain starts at 0; slider and arrow keys.
3. Current and next line; per-word fill, right to left for `fa`, left to right otherwise. Line-by-line mode.
4. `Karaoke.command` starts the server and opens the browser.
**Acceptance.**
- [ ] Voice gain is 0 on load and follows the slider.
- [ ] Word state at a given time is correct at start, middle and end of a word (unit-tested logic).
- [ ] `fa` lines render right to left, `de`/`en` left to right.
- [ ] A host route refuses a non-local client.
- [ ] No page requests anything from the internet.
**Verification.** `scripts/verify.sh S2`, then double-click `Karaoke.command`.
**Human check.** Play the S1 song on the TV: highlighting, Persian letter joining, slider, audio/lyric delay.

## Step S3 — Adding songs
**Goal.** Paste a YouTube link or drop a file, confirm lyrics, get a ready song.
**In scope.** Download, LRCLIB lookup, web-search link, paste, transcription draft, job queue, status, Warm up.
**Out of scope.** Timing editor, guest submissions.
**Mandatory reading.** UX screens 1 and 2; UX3, UX5–UX7; A5, A6, A9; T5, T6.
**Tasks.**
1. yt-dlp download in the original format, no account cookies; title and artist prefilled.
2. LRCLIB lookup; keep line times for alignment when present.
3. One-job-at-a-time queue, progress and remaining state, retry, idle stop, Warm up.
**Acceptance.**
- [ ] With the `fake` runner, an added file goes `needs_lyrics` → `queued` → `ready`.
- [ ] Lookup failure or no network still allows pasting.
- [ ] No job starts before "Looks right".
- [ ] A queued job survives a server restart.
**Verification.** `scripts/verify.sh S3` (network calls mocked), then add one real link.
**Human check.** Add a Persian song by link; time it from paste to ready against 20 minutes.

## Step S4 — Timing editor
**Goal.** Any song can be fixed in 15 minutes or less.
**In scope.** Waveform, line list with flags, tap to time, drag, nudge, shift all, 0.75x, save.
**Out of scope.** Refinement in the cloud, lyric search.
**Mandatory reading.** UX screen 3; UX8, UX9, UX12; A10.
**Tasks.**
1. Waveform of the voice on a canvas; words as draggable blocks.
2. Tap one line or the whole song; snap each tap to the nearest voice onset within a small window.
3. Nudge ±10 ms, shift all ±100 ms; save marks `reviewed`.
4. Without stems, tap over the original audio.
**Acceptance.**
- [ ] Saved timings are monotonic and never overlap.
- [ ] A late tap near an onset moves to the onset; one far from any onset stays.
- [ ] Re-tapping a line leaves other lines unchanged.
- [ ] A song with no stems can be timed and played.
**Verification.** `scripts/verify.sh S4`.
**Human check.** Fix one whole song with a stopwatch.

## Step S7 — Lyric and line editing
**Goal.** Change the words and line lengths of a fixed song without losing its timing.
**In scope.** Edit words, add, delete, duplicate and resize lines, visible drag handles.
**Out of scope.** Shift from here on, split, merge, any reprocessing.
**Mandatory reading.** UX screen 3; `plans/S7/plan.md`.
**Acceptance.**
- [ ] Unchanged words keep their times after a line's words are edited.
- [ ] Added, deleted, duplicated and resized lines save without overlaps.
- [ ] A save that changes words leaves the previous file in `project.previous.json`.
**Verification.** `scripts/verify.sh S7`.
**Human check.** Edit a copy of a fixed Persian song and play it.

## Step S8 — Countdown and timeline scrolling
**Goal.** Singers know when to come in; the timeline is easy to move along.
**In scope.** Countdown ring after pauses, per-line on/off, wheel and drag scrolling.
**Out of scope.** Changing timings; timeline zoom.
**Mandatory reading.** UX screens 3 and 4; `plans/S8/plan.md`.
**Acceptance.**
- [ ] Countdown appears for a long pause and not for a short one, unless set per line.
- [ ] Existing songs work without being rewritten.
- [ ] Scrolling stops at both ends of the song.
**Verification.** `scripts/verify.sh S8`.
**Human check.** Ring size and timing on the TV; wheel and drag with a real mouse.

## Step S9 — Text direction
**Goal.** The host can fix how a song's lyrics are written.
**In scope.** Per-song direction (auto, right to left, left to right) in Fix timing; used there and on the TV.
**Out of scope.** The direction of the timeline.
**Mandatory reading.** `plans/S9/plan.md`.
**Acceptance.**
- [ ] A saved direction is used by the editor, the player and the song list; auto goes by language.
- [ ] Any other value is refused.
**Verification.** `scripts/verify.sh S9`.
**Human check.** Switch a Persian song and look at it on the TV.

## Step S5 — Refinement
**Goal.** Better automatic timing, and singers know when to come in.
**In scope.** Onset snapping, sustained-note extension in the cloud job.
**Out of scope.** Changing timings the user has reviewed.
**Mandatory reading.** `initial-description.md` section 6; A8.
**Tasks.**
1. `refine.py`: snap word starts, extend word ends while voice energy lasts.
**Acceptance.**
- [ ] On synthetic audio, a start moves to the onset and an end extends to the end of the tone.
- [ ] Words never overlap after refinement; reviewed songs are untouched.
**Verification.** `scripts/verify.sh S5`; compare automatic times before and after against the S4 hand-fixed song.
**Human check.** One new song: better or worse than without refinement?

## Step S6 — Phones
**Goal.** Guests scan a QR code and follow the lyrics.
**In scope.** Read-only phone page, live position, QR code with token.
**Out of scope.** Audio on phones, requests, microphones.
**Mandatory reading.** UX screen 5; UX2; A11.
**Tasks.**
1. Player publishes song and position; server pushes to phones.
2. Phone page with current and next line; QR code on the TV, generated locally.
**Acceptance.**
- [ ] Without the token the phone routes refuse.
- [ ] A phone client can change nothing.
- [ ] Pause and seek on the TV are followed.
**Verification.** `scripts/verify.sh S6`.
**Human check.** Two phones on the real Wi-Fi.

## Out of scope
- Video export (UX11).
- Guests adding songs, phones as microphones (UX2, UX7).
- Lead/backing vocal separation, packaging, a tested local GPU backend: after Christmas.

## Global rules
1. No PyTorch or model weights on this Mac.
2. No audio, lyrics, or credentials in git. Tests use synthetic audio and made-up text.
3. Never invent a result or measurement. Unreachable service or missing input: `BLOCKED:` with what to do.
4. Never weaken a test or check to pass.
5. Stay inside owned paths; only the orchestrator edits the two progress lines.
6. Local commits per step; no push.
7. Each step writes `plans/<id>/verification.md` with real command output.

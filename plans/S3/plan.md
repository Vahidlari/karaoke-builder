# Plan: S3, Adding songs

Planned 2026-12-15 by the planner. Target 2026-12-20. Wave W3, in parallel with S4. Depends on S2.
Authority: `docs/plan/implementation-plan.md`, Step S3. UX screens 1 and 2, UX3, UX5 to UX7, UX12. Architecture
A5, A6, A9, A11, A12. Traced facts T5, T6. Decisions D2, D3, D4. User feedback (2026-12-15): every screen
that takes keys shows its keys on screen, and the keys are easy to guess.

**Goal.** Paste a YouTube link or drop a file, confirm lyrics, get a ready song.

---

## 0. Open issues for the user (decide before approval)

Items 1 to 4 need a change outside S3's owned paths, or a contract with S4. S3 does not plan around them:
nothing in sections 3 to 7 edits another step's file. Items 5 to 8 are choices inside S3.

1. **The home page `/` and `scripts/checks/S2.sh`.** S2 offered "`HOME` priority, so S3 can own `/`" (S2 plan,
   section 11). S3 sets `HOME = ("/songs", 10)`, so `Karaoke.command` opens the full song list. But
   `scripts/checks/S2.sh` line 158 asserts that `/` redirects to `/player`. After S3 is merged,
   `verify.sh S2` fails there. Options:
   - (a) The orchestrator changes that line to accept `/player` or `/songs` (one line, S2's file).
     **Recommended.**
   - (b) S3 does not take `/`. The browser keeps opening the play-only list, and the host types
     `127.0.0.1:8765/songs` by hand.
   - (c) Leave `verify.sh S2` failing after the merge. Not recommended (Global rule 4).
2. **The way back from the player.** In S2's `player.html` and `player.js`, "Songs", "Back to songs" and Esc all
   go to `/player`. That is the play-only list, which has no "Add song". S2's `test_web_static.py` only allows
   `href`s that start with `/static/` or `/player`. Options:
   - (a) A small follow-up outside S3, by the orchestrator or with the user's leave, once S3 is merged:
     - in `player.html` and `player.js`, the three `/player` targets become `/`;
     - `player_list.html` gets a link "All songs and adding" to `/songs`;
     - the allow-list in `tests/test_web_static.py` gains `/` and `/songs`.
     **Recommended.**
   - (b) S5 does it, since it owns `karaoke/web/player*`. But S5 is the second step to be cut.
   - (c) Leave it. The host uses the browser's Back button.
3. **"Fix timing" link to S4, which is planned in parallel.** UX screen 1 puts "Fix timing" on the song list.
   The list is S3's, and the editor is S4's. `plans/S4/plan.md` appeared on disk at 23:06 while this plan was
   being written. It is not approved yet, and it was read only. Its open issue 2, option A, asks for exactly
   this contract, so S3 follows it:
   - S3's `songs.js` fetches S4's `GET /api/editor/songs`. Each row whose entry says `editable: true` gets a
     link "Fix timing" to `/editor/<song_id>`.
   - If that request fails (404, because S4 is not merged or is cut), the list shows no "Fix timing" and no
     error. S3 never copies S4's editable rule, and the link never breaks.
   - From S4's plan: S4 serves `/editor/{song_id}`, `/editor`, `/api/editor/…`. It has no `HOME`. It links back
     to `/`. A hand-timed `failed` song becomes `ready` and `reviewed` on save, which covers "no free GPU: tap
     timing by hand".
   - S3 uses only `/songs…`, `/api/songs…` and `/api/cloud…`.
   - From S4's open issue 4: a reviewed song must not be re-run, because S1 would mark it `failed`. So S3
     offers Retry only on `failed` songs, and the retry route refuses any other status. Confirm refuses
     reviewed songs.

   **Decision needed:** approve this contract for both steps. If S4's `/api/editor/songs` shape changes,
   only `withFixLinks` in `songs_core.js` follows it.
4. **T5, only if the real link fails.** With no JavaScript runtime, yt-dlp 2026.12.12 falls back to one
   YouTube client and warns that "some formats may be missing" (section 2). If the human check's link fails,
   the fixes change `pyproject.toml`/`uv.lock` (S1's) or this Mac. Options:
   - (a) `yt-dlp[default,deno]`: pip installs a `deno` binary plus `yt-dlp-ejs`. Download size unmeasured.
   - (b) `brew install deno` plus `yt-dlp[default]`.
   - (c) No change: drop in audio files (UX5 backup).
   Nothing is changed unless the user picks one.
5. **The transcription draft runs before "Looks right".** UX6 lists the draft as the third way to get lyrics, so
   it must run before the lyrics are confirmed. S3 reads acceptance 3 ("No job starts before 'Looks right'") as
   follows: no `make` job starts before "Looks right", and nothing starts by itself. The one exception is a
   `draft` job, which starts only when the host presses "Make a draft". Tests check both halves.
   **Confirm this reading.**
6. **"Edit lyrics" for a ready song that is not fixed yet.** In S2 the user noticed text that did not match the
   singing. This option lets the lyrics screen re-confirm a `ready`, unreviewed song. Only the alignment runs
   again (stages `["align"]`, because the stems exist). A reviewed song is refused, so S4's hand fixes are
   never overwritten. Cost: one condition, one action, two tests. **Recommended: yes.** If no, delete the
   lines marked "(item 6)". This bears on S4's open issue 1 (fixing wrong words). With item 6, words are
   fixed **before** hand timing, through the lyrics screen, so S4 can keep its option A (no text editing).
7. **Web search link.** The link opens a Google search for "title artist متن آهنگ" (or `Songtext` for `de`,
   `lyrics` for `en`) in a new tab, when the host clicks it. **Proposed: Google** (better coverage of Persian
   lyric sites is likely, but unverified). DuckDuckGo is the alternative. The server holds the base URL as one
   constant.
8. **Defaults, all unmeasured:**
   - the runner is `colab` (`KARAOKE_RUNNER` overrides it);
   - idle stop after 15 minutes without work (`KARAOKE_IDLE_STOP_MIN`);
   - upload limit 300 MB;
   - LRCLIB line times are used only when the LRCLIB duration is within 2 s of the song's.

   The notebook fallback stays a CLI command (`python -m karaoke.cli rerun <job> --runner notebook`). It has no
   button.

## 1. Prerequisites checked on disk (2026-12-15)

| Check | Result |
|---|---|
| Branch / tree | `main`, clean, head `a513515` "S2: intuitive delay keys and a keyboard help panel". `main` contains S1 and S2. Branches `p0-bootstrap`, `s1-cloud-engine`, `s2-tv-player` exist. Only one worktree. The implementer creates `s3-adding-songs` from `main`. |
| S2 gate | `bash scripts/verify.sh S2` run today on `main`: ruff clean, `216 passed, 1 warning`, `client 192.168.2.100: refused on 8 paths`, `PASS: S2`. |
| `scripts/check-plan.sh` | `PASS: 6 step(s)` |
| S3 owned paths | `karaoke/download.py`, `karaoke/lyrics/lrclib.py`, `karaoke/server/jobs.py`, `karaoke/server/routes_songs.py`, `karaoke/web/songs*` and `scripts/checks/S3.sh` are all absent. S4's `routes_editor.py` and `editor*` are absent. `plans/S4/plan.md` appeared, untracked, at 23:06 (see item 3). |
| Dependencies (`.venv`, Python 3.12.15) | yt-dlp 2026.12.12, fastapi 0.168.1, starlette 1.10.0, httpx 0.29.0, python-multipart 0.0.34, numpy, soundfile. All are declared by S1, so S3 changes neither `pyproject.toml` nor `uv.lock` (D2). Missing: `yt-dlp-ejs`, `deno`, `node`, `bun`, `ffmpeg`. |
| Multipart upload | Read through `await request.form()` with a Starlette TestClient. A Persian file name (`ترانه ۱.wav`) arrives intact, and the `Origin` header is visible. Scratch probe; nothing kept. |
| yt-dlp offline | `yt_dlp.YoutubeDL` with `format=bestaudio/best` on `http://127.0.0.1:<port>/tone.wav`, served from a scratch folder: generic extractor, file `download.wav`, `info["requested_downloads"][0]["filepath"]` set, `duration` None. Only local requests. So S3.sh can drive real yt-dlp with no internet. |
| `.gitignore` | Ignores `songs/`, `jobs/`, audio and video extensions, `*.zip`, `.env`, OAuth/secret files. `git check-ignore` prints nothing for `karaoke/server/jobs.py`, `karaoke/web/songs.js` or `tests/js/songs_core_cases.js`. |
| Port 8765 | **In use by the user's own Karaoke server** (pid 27016, `.venv/bin/python -m karaoke.server.app`, `/` → `/player`), running the `main` code. The implementer must not stop it. S3.sh uses a free port. After the merge the user restarts Karaoke (section 8). |
| Real job history | `jobs/` holds S1's three Colab jobs (no `queue` mark), all `done`, with `durations.total`: doctor 29.3 s; draft (separate+transcribe) 271.1 s; make (separate+align) 83.3 s, for `audio_seconds` 171.503. The "time left" estimate uses these (section 3). |

## 2. Traced facts re-verified

| Fact | Status | Evidence |
|---|---|---|
| **T1** This Mac | **True for S3, out of date.** | Apple M1, 8 GiB (`hw.memsize` 8589934592). `df -k /`: 14,200,536 KiB available (T1 and CLAUDE.md say about 9.4 GB / under 10 GB). `uv` is present (already noted by S2). `ffmpeg`, `node`, `deno` absent. |
| **T5** yt-dlp needs a JS runtime | **Still unverified for YouTube, but narrowed (source read today).** | yt-dlp 2026.12.12 source: <ul><li>`deno` is the only runtime enabled by default.</li><li>With none available it uses the JS-less client `visionos` (`_DEFAULT_JSLESS_CLIENTS`).</li><li>It warns "YouTube extraction without a JS runtime has been deprecated, and some formats may be missing".</li><li>With deno, it also needs the `yt-dlp-ejs` package (not installed) or `--remote-components`.</li><li>The `default` extra pins `yt-dlp-ejs==0.9.0`; the `deno` extra installs `deno>=2.9.8` from PyPI.</li></ul> `plans/S1/verification.md`: on 2026-12-15 one download worked without a runtime and showed this warning. **How to verify:** human check step 3 adds one real link. Optionally, before that, `uv run python -m karaoke.download <link>` (section 3) prints title, format, duration and warnings, then deletes the file. Record success or failure and the warning text in `verification.md`. Requests go only to YouTube, with no cookies and no account. |
| **T6** LRCLIB coverage | **Unverified. The API shape was verified today.** | Probe with a generic User-Agent and only well-known English titles (no personal data). `GET /api/search?track_name=&artist_name=` and `?q=` return 200 with a list of up to 20 objects. Keys: `id, name, trackName, artistName, albumName, duration (float), instrumental, plainLyrics, syncedLyrics, hasWordSync, lyricsfile`. `syncedLyrics` lines look like `[00:01.33] …`. `GET /api/get` for an unknown track returns 404 `TrackNotFound`. **How to verify coverage:** the user writes the chosen songs, one `title \| artist` per line, to a file **outside the repo**. Then run `uv run python -m karaoke.lyrics.lrclib --list <file>`. It prints only counts per song (matches, synced or not, duration), never lyric text. Record the totals in `verification.md` (for example "n of m found, k with line times"). |
| **T7** Persian word timing | Still unverified. | S3 only passes LRCLIB line times to the S1 aligner. No accuracy is claimed. |

Facts found while planning (read or run today):
- S1's `align_core.align_song` uses `line_starts` from `input/lyrics.json` only when there is one start per line
  and none is `None` (`align_core.py:111`). S1's `job.create_job` never writes `line_starts`. So S3 adds them to
  the job's `input/lyrics.json` after `create_job`, which is a data file in `jobs/` and not S1 code. A rerun
  reuses that file.
- `library.validate` allows unknown top-level keys, and S1's `job.apply_result` keeps them. S3 stores `added`,
  `confirmed_at` and `lyrics_source` there.
- S2's `tests/test_web_static.py` scans **every** file in `karaoke/web/`: no `http://`, no `https://`, no
  `//<letter>`. So no songs file may hold the search or LRCLIB URLs; the server sends the search base URL.
  S2's `test_player_js.py` parses every `karaoke/web/*.js` in JavaScriptCore, so S3's JS must be classic
  scripts.
- S2's `test_every_real_route_refuses_other_devices` sends `GET` to every real route, with `{song_id}` set to
  `nope`, from loopback. So every S3 `GET` route must return 404 for an unknown song **before** any network
  call, and no `GET` may start work.
- S2's `routes_player._folder` takes any `source.*` file as the song audio. So S3 must never write a
  `source.json` or any other `source.*` side file.
- LRCLIB now has `hasWordSync`/`lyricsfile`, which may hold word timing. This is out of scope; noted for after
  Christmas.

## 3. Design (within A5, A6, A9, A11, A12 and D3)

### Flow and states (S1's statuses only)
1. **Add.** A link or a dropped file creates the song with status `needs_lyrics`. No job is created.
2. **Lyrics screen.** The lookup runs automatically right after adding (`?find=1`). The host can edit title,
   artist, language and the lyrics text, search the web, or press "Make a draft" (a `draft` job, item 5).
3. **"Looks right – make karaoke".** The project is written with the lyrics as lines, status `queued`, and one
   `make` job is queued.
4. **Queue.** It runs one job at a time (A5). S1's `run_job` sets `processing`, then `ready` or `failed`.

### `karaoke/download.py` (yt-dlp; no ffmpeg, A12)
- `class DownloadFailed(Exception)`.
- `check_url(text) -> str`:
  - strips the text;
  - requires scheme `http` or `https` and a host;
  - otherwise raises `DownloadFailed("Paste a link that starts with https://")`.
- `fetch(url, dest_dir, ydl_class=None) -> Download`. `Download` is a dataclass: `path, title, artist,
  duration, warnings`.
  - `ydl_class` defaults to the module variable `YDL_CLASS`, or `yt_dlp.YoutubeDL`, imported inside the
    function. Tests replace `YDL_CLASS`.
  - Options, exactly:

    ```
    format "bestaudio/best"
    outtmpl "<dest_dir>/download.%(ext)s"
    noplaylist True
    quiet True
    noprogress True
    logger <collector>
    socket_timeout 30
    retries 3
    max_filesize 300 MiB
    postprocessors []
    ```

  - **No** `cookiefile`, `cookiesfrombrowser`, `username`, `password` or `usenetrc`. The Python API reads no
    yt-dlp config file.
  - The JS runtime is left at yt-dlp's default (T5). The collector keeps `warning` messages in a list.
  - The file is `info["requested_downloads"][0]["filepath"]`. If it is missing, or not a file, raise
    `DownloadFailed("The download gave no audio file (too large, or no audio).")`.
  - On `yt_dlp.utils.DownloadError`, raise `DownloadFailed(<message>)`. The message has ANSI codes and a
    leading `ERROR: ` removed, and is cut to 300 characters.
  - The duration is `info["duration"]`, or `soundfile.info(path).duration` if libsndfile reads the file,
    or `None`.
- `guess_title_artist(info) -> (title, artist)`. Each rule is tried in turn:
  1. `track` plus `artists[0]`, `artist` or `creators[0]` (YouTube Music metadata).
  2. Otherwise `title`, split on the first ` - `, ` – ` or ` — ` into artist, then title.
  3. Otherwise `title`, with artist = `uploader` minus a trailing ` - Topic`, but only when the uploader
     ends with ` - Topic`. Otherwise artist is `""`.

  In all cases, trailing `(…)` or `[…]` groups whose text contains `official`, `video`, `audio`, `lyric`,
  `music`, `visualizer`, `hd`, `4k`, `موزیک`, `ویدیو`, `ویدئو` or `متن` (case-folded) are removed. The
  file-name variant `guess_from_filename(name)` uses rule 2 on the stem.
- `guess_language(text) -> "fa"|"de"|"en"`:
  - any Arabic-script letter (U+0600–U+06FF, U+FB50–U+FDFF, U+FE70–U+FEFF) gives `fa`;
  - else any of `äöüßÄÖÜ` gives `de`;
  - else `en`.
- `main(argv)`, run as `python -m karaoke.download URL` (T5 probe):
  1. Download into a temporary directory.
  2. Print `title`, `artist`, the file extension, the size in MB, the duration, and each warning on a
     `WARNING:` line.
  3. Delete the file. Return 0.
  4. On `DownloadFailed`, print `FAILED: <message>` and return 1.

  It prints nothing about the user.

### `karaoke/lyrics/lrclib.py`
- `BASE_URL = os.environ.get("KARAOKE_LRCLIB_URL") or "https://lrclib.net"`, read at call time, so S3.sh can
  point it at a local stub.
- `USER_AGENT = "karaoke-lyrics-lookup/0.1"`, a generic name with no personal data and no address.
- `TRANSPORT = None`: tests set an `httpx.MockTransport`.
- `class LookupFailed(Exception)`.
- `search(title, artist="", timeout=8.0) -> list[Candidate]`:
  - The first request is `GET {base}/api/search` with `track_name=title` and, if given,
    `artist_name=artist`.
  - If that returns `[]`, a second request uses `q="title artist"`. At most two requests.
  - Headers are only `User-Agent` and `Accept: application/json`. No cookies.
  - A transport error, a timeout, a non-200 status, or JSON that is not a list raises `LookupFailed("LRCLIB
    could not be reached or answered badly. Search the web and paste the lyrics.")`.
- `Candidate` (dataclass) holds:
  - `id, track, artist, album, duration`;
  - `synced: bool`;
  - `lines: list[str]` and `starts: list[float] | None`;
  - `language`, from `download.guess_language` on the text.

  Its `text` is `"\n".join(lines)`. How a result becomes a candidate:
  - If `instrumental` is true, or there is no lyrics text at all, the result is dropped.
  - With `syncedLyrics`: `parse_lrc`, then lines whose `tokenize(text, language)` is empty are dropped, and
    their times go with them.
  - Otherwise `plainLyrics` with stripped lines, blank lines dropped, and `starts = None`.
- `parse_lrc(text) -> list[(seconds, text)]`:
  - tags `[mm:ss]`, `[mm:ss.f]`, `[mm:ss.ff]` and `[mm:ss.fff]`, with several tags on one line allowed;
  - metadata tags such as `[ar:…]` and `[offset:…]` are ignored (offset is not applied; documented);
  - the result is sorted by time, with text stripped.
- `rank(candidates, duration) -> list`: synced first; then the smallest `abs(c.duration - duration)` when
  `duration` is known; otherwise the original order. At most 5 are kept.
- `line_starts_for(lyrics_text, language, candidate, audio_duration) -> list[float] | None`. It returns the
  candidate's `starts` only if **all** of these hold, and `None` otherwise:
  - the candidate is synced;
  - `audio_duration` is known;
  - `abs(candidate.duration - audio_duration) <= 2.0`;
  - `len(tokenize(lyrics_text, language)) == len(starts)`;
  - the starts are strictly increasing, with every start `< audio_duration`.
- `main(argv)`, run as `python -m karaoke.lyrics.lrclib "title" "artist"` or `--list FILE` with
  `title | artist` lines (T6 probe):
  - prints per song `found=<n> synced=<yes|no> duration=<s>`, and at the end a total line
    `found n of m, with line times k`;
  - **never prints lyric text**;
  - exits 0. On `LookupFailed`, it prints `BLOCKED: <message>` and exits 3.

### `karaoke/server/jobs.py`: the queue (A5, A6)
Queue state lives in S1's job folders, so a restart loses nothing. S3 adds two keys to `jobs/<id>/job.json`
through `job.write_job`: `"queue": true` and `"queued_at"` (ISO, microseconds). Jobs without `queue: true`
(for example from the CLI) are never touched. They are only read for time estimates.

`class SongQueue(runner_name=None, idle_stop_s=None, get_runner=base.get_runner, clock=time.monotonic)`
- `runner_name`: the argument, else `$KARAOKE_RUNNER`, else `colab`. It must be in `base.NAMES`, otherwise
  `ValueError`. The runner object is created lazily, on first use. Starting the server never calls `colab`.
- `idle_stop_s`: `$KARAOKE_IDLE_STOP_MIN` × 60, default 900.
- One `threading.RLock` guards queue state. One `threading.Event` wakes the worker.
- `enqueue_make(song_id, line_starts=None) -> Path`:
  - The stages are `["align"]` when both `vocals.flac` and `instrumental.flac` exist in the song folder;
    otherwise S1's default.
  - `job.create_job(song_id, "make", runner_name, stages)`.
  - If `line_starts` is given, add it to `input/lyrics.json` (written with `library.write_json`).
  - Then mark the job (`queue`, `queued_at`), set the song `queued`, and wake the worker. All of this runs
    under the lock.
- `enqueue_draft(song_id) -> Path`: the same with kind `draft` (S1 stages). The song stays `needs_lyrics`.
- `retry(song_id) -> Path`:
  - takes the song's newest queue job in state `failed`;
  - sets it back to `created` with a new `queued_at` (S1's `run_job` adds 1 to `attempts`);
  - sets the song to `queued` for `make`, or `needs_lyrics` for `draft`;
  - clears a pause and wakes the worker;
  - raises `LookupError` if there is no failed job.
- `request_warm_up()`, `request_stop()`: in-memory flags that the worker handles between jobs.
  `request_stop()` raises `RuntimeError("busy")` while a job runs.
- `recover()`, called once at start:
  - every queue job still `running` (the previous server was stopped mid-job) goes back to `created`;
  - its song goes back to `queued` (make) or `needs_lyrics` (draft);
  - it logs `requeued after a restart` to the job's `log.txt`.
- `pending() -> list[Path]`: queue jobs in state `created`, sorted by `queued_at`.
- `run_next() -> bool`: one task, in the calling thread. The order:
  1. a warm-up request, then a stop request, then the first pending job;
  2. if paused, only warm-up and stop are taken.

  A job runs through `job.run_job(job_dir, runner)`:
  - `JobFailed` is caught. S1 has already marked the job and the song `failed`.
  - `RunnerUnavailable` is caught (S1 marks that job failed). The queue is **paused** with the message.
    Other jobs stay `created`, so they are not failed one after another.
  - Any other `Exception` is caught and its traceback printed, so the worker never dies.
- `run_pending()`: calls `run_next()` until it returns False (for tests).
- Warm up (A5):
  - `runner.warm_up()`, then a `doctor` job (`job.create_job(None, "doctor", runner_name)` and `run_job`);
  - the cloud state becomes `ready` with `gpu` taken from `output/doctor.json` `gpu_name` (or None);
  - it clears a pause.
- `check_idle()`: if the runner was used since the last stop, nothing is running or pending, and
  `clock() - last_activity >= idle_stop_s`, call `runner.stop()` once. The state becomes `stopped`. A
  `RunnerUnavailable` from `stop()` puts its message in the state.
- `start()`: `recover()`, then a daemon thread. The thread loops `run_next()`. When there is nothing to do it
  calls `check_idle()` and waits on the event for up to 5 s. `close()` sets a flag, wakes the thread, and
  joins it for at most 2 s. A job cut off by the exit is picked up by the next `recover()`.
- `snapshot() -> dict`:
  - `runner`;
  - `state`: one of `not_started`, `warming`, `busy`, `ready`, `stopped`, `unavailable`;
  - `message`, `gpu`, `idle_stop_min`;
  - `current`: `{job, song_id, kind, stage, elapsed_s}` or None;
  - `pending`: a list of `{job, song_id, kind}`.
- Pure helpers (unit-tested):
  - `stage_of(log_text)`: the last match of `stage (separate|align|transcribe|doctor)`, mapped to
    "Separating the voice", "Timing the words", "Writing a lyrics draft" or "Checking the cloud". With no
    match: "Starting the cloud". The worker reads at most the last 64 KB of `log.txt`.
  - `history(jobs_dir)`: done jobs that have `durations.total`, with `runner`, `kind`, `stages`, `total`,
    and `audio_seconds` from `output/metrics.json` when present.
  - `estimate_seconds(history, runner, kind, stages, audio_seconds)`, over jobs with the same runner, kind
    and stages:
    - when all of them and the new song know their audio length, the median of `total / audio_seconds`
      times `audio_seconds`;
    - otherwise the median `total`;
    - `None` when there is no such job.

    This is derived from recorded runs, never a constant. The UI says "about".

### `karaoke/server/routes_songs.py`
`router`, `HOME = ("/songs", 10)`, `lifespan(app)`. The lifespan creates `SongQueue()` at
`app.state.songs_queue` and starts it, and closes it on exit. `get_queue(app)` creates the queue without a
thread when there was no lifespan (tests, and S2's route test).

- Data and labels:
  - Song ids, folders, labels, `playable` and `dir` come from S2's `routes_player._load` and `_folder`. They
    are imported, not edited, so both lists agree.
  - Errors are JSON `{"error": "<text for the host>"}` with a fitting status code.
- **Same-origin rule for every POST (CSRF):** the `Origin` header must be present, and its `netloc` must equal
  the request's `Host` header. S2's guard has already checked that the host is local. Otherwise the answer is
  403 `{"error": "Refused: this request did not come from the Karaoke page."}`. A web page on another site
  therefore cannot make the app download or queue anything. Implemented as an `Annotated` dependency (B008).

| Method and path | Behaviour |
|---|---|
| `GET /songs`, `GET /songs/add` | `songs.html`, `songs_add.html` |
| `GET /songs/{song_id}/lyrics` | `songs_lyrics.html`; 404 for an unknown song |
| `GET /api/songs` | `{"songs": [row…], "cloud": snapshot}`, in S2's order. A row is: <ul><li>`id, title, artist, language, dir, status, label`;</li><li>`detail`: text, or `""`;</li><li>`actions`: an ordered list of `{kind, label, href}` or `{kind, label, post}`.</li></ul> |
| `GET /api/songs/{song_id}` | The fields for the lyrics screen: <ul><li>title, artist, language, status, reviewed;</li><li>`lyrics`: the current line texts joined by `\n`;</li><li>`draft`: the text of `draft_lyrics.txt`, or null;</li><li>`added`;</li><li>`editable`: whether confirm is allowed;</li><li>`search_base`: `https://www.google.com/search?q=` (item 7);</li><li>`estimate_s`: `{draft, make}`, either may be null;</li><li>`detail`;</li><li>`timeline`: `{added_at, confirmed_at, ready_at, minutes_add_to_ready}`. `ready_at` is the `updated_at` of the newest `done` make job.</li></ul> |
| `POST /api/songs` `{url}` | `check_url`, then a download into a `tempfile.TemporaryDirectory`. Then `job.create_song(path, None, guessed_language, title or "Untitled", artist)`, and the project gets `added = {via: "link", url, file_name: null, duration, at}`. The answer is `{id, title, artist, language, warnings}`. A bad link gives 400. A failed download gives 502 `{"error": "Download failed: <msg>. Drop in an audio file instead."}`. Runs in the thread pool (synchronous route); the page shows "Downloading…". |
| `POST /api/songs/upload` (multipart `file`) | A `Content-Length` over 300 MiB plus 1 MiB is refused with 413 before parsing. The suffix must be one of `.mp3 .m4a .aac .wav .flac .ogg .opus .webm .mp4 .mkv .mov .aif .aiff`, else 400. The file is copied to a temp dir, then `create_song`. Title and artist come from `guess_from_filename`. `added.via = "file"` and `file_name` are set, and the duration comes from soundfile, or null. The answer is the same as for a link. |
| `GET /api/songs/{song_id}/lrclib?title=&artist=` | 404 for an unknown song first. Then `lrclib.search` and `rank` with `added.duration`. The answer is `{"results": [{id, track, artist, album, duration, synced, language, text}], "error": null}`. On `LookupFailed` it is `{"results": [], "error": msg}` with **status 200**, so the screen stays usable (acceptance 2). The candidates are kept in memory per song (`app.state`) for confirm. |
| `POST /api/songs/{song_id}/confirm` | The body is `{title, artist, language, lyrics, lrclib_id, source}`, with `source` one of `lrclib`, `draft` or `typed`. Allowed when the status is `needs_lyrics` or `failed`, or `ready` with `reviewed: false` (item 6). Otherwise 409 "This song is being made or is already fixed." A bad language, or lyrics with no words after `tokenize`, gives 400. Title defaults to the stored one. Then: <ol><li>Write `library.new_project(title, artist, language, tokenize(lyrics), "queued")` merged over the existing unknown keys, plus `confirmed_at` and `lyrics_source`.</li><li>`line_starts = line_starts_for(...)` with the remembered candidate, if `lrclib_id` matches one.</li><li>`enqueue_make`.</li></ol> The answer is `{"status": "queued", "position": n}`. |
| `POST /api/songs/{song_id}/draft` | Allowed only when the status is `needs_lyrics`, or `failed` with no lines, and no draft is queued or running for the song. Otherwise 409. Then `enqueue_draft`. |
| `POST /api/songs/{song_id}/retry` | Only when the song's status is `failed`, otherwise 409 (a song tapped by hand is `ready` and `reviewed`; re-running it would fail it, see S4's issue 4). Then `queue.retry`. With no failed job: 409. |
| `GET /api/cloud`, `POST /api/cloud/warmup`, `POST /api/cloud/stop` | The snapshot; `request_warm_up`; `request_stop` (409 while a job runs). |

- **Row detail and actions.** "Fix timing" is not a server action: `songs.js` adds it from S4's API
  (item 3).

  | Status | `detail` | `actions` in order |
  |---|---|---|
  | `ready`, playable, reviewed | `""` | `play` "Play" → `/player/<id>?mode=words` |
  | `ready`, playable, not reviewed | `""` | <ul><li>`play` "Play line by line" → `?mode=lines` (UX12)</li><li>`edit` "Edit lyrics" → `/songs/<id>/lyrics` (item 6)</li></ul> |
  | `ready`, not playable (`Audio missing`) | `""` | — |
  | `needs_lyrics` | "Draft is being made…", or "Draft ready", or `""` | <ul><li>`find` "Find" → `/songs/<id>/lyrics?find=1`</li><li>`paste` "Paste" → `/songs/<id>/lyrics`</li></ul> |
  | `queued` | "Next", or "N songs before it", or "Waiting for the cloud: <msg>" when paused | — |
  | `processing` | `"<stage>… about N min left"`. Past the estimate, or without one: `"<stage>… N min so far"`. | — |
  | `failed` | The job error: first line, up to 160 characters | <ul><li>`retry` "Retry" (post `/api/songs/<id>/retry`), when a failed queue job exists</li><li>`edit` "Edit lyrics"</li></ul> |
  | `Cannot be read` | `""` | — |

### Web files (`karaoke/web/songs*`): plain HTML, CSS, JS, CSP-clean like S2
The S2 rules apply:
- classic scripts only;
- no inline script or style;
- no `on*=` attribute;
- no URL with a scheme or `//host` in any file;
- JS comments are written `// text`, with a space;
- assets are referred to as `/static/…`.

Pages load `/static/common.css`, `/static/songs.css`, `/static/common.js`, `/static/songs_core.js`, and then
their own script. `common.js` is S2's, and S3 only reads it.

- `songs_core.js`: `globalThis.KaraokeSongs`, pure logic, plus a `postJSON` wrapper that uses `fetch` only
  when called.
  - `listKey(key, mods)`: `a`/`A` add, `ArrowUp` up, `ArrowDown` down, `Enter` open, `t`/`T` fix, `w`/`W`
    warm. Anything with meta, ctrl or alt, or any other key, gives `null`.
  - `formKey(page, key, mods)`:
    - on `add`: `Escape` gives `back`;
    - on `lyrics`: `Escape` gives `back`, and `Enter` with meta or ctrl gives `confirm`;
    - anything else gives `null`.
  - `KEY_HELP = {list: [...], add: [...], lyrics: [...]}`. Each entry is `{keys: "A", text: "Add a song",
    events: [{key: "a"}, {key: "A"}]}`. Entries for browser-native keys (⌘V paste, Enter submits the link
    form) carry `native: true` and no events. Every page renders its list into `<dl id="keys">` at load,
    **always visible** at the bottom of the page. One source of truth, tested. On the form pages a toggle key
    would type into the fields, so the list is never hidden.
    - list:
      - `A` Add a song
      - `↑ ↓` Choose a song
      - `Enter` Main button of the chosen song (Play, Find, Retry)
      - `T` Fix timing of the chosen song
      - `W` Warm up the cloud
    - add:
      - `⌘V` Paste a link
      - `Enter` Add the link
      - `Esc` Back to the songs
      - "Drop an audio file anywhere on this page"
    - lyrics:
      - `⌘ Enter` (or `Ctrl Enter`) Looks right – make karaoke
      - `Esc` Back to the songs (asks first if there are unsaved changes)
  - `move(index, count, step)`: clamps to `[0, count-1]`. From `-1`, down gives 0. With `count` 0 the result
    is -1.
  - `searchHref(base, title, artist, lang)`: `base + encodeURIComponent([title, artist, WORD[lang]]
    .filter(Boolean).join(" "))`, with `WORD = {fa: "متن آهنگ", de: "Songtext", en: "lyrics"}`.
  - `lineCount(text)`: the number of non-blank lines.
  - `mainAction(row)`: the first action, or null.
  - `withFixLinks(rows, editorSongs)` returns new rows. Every row whose id has `editable: true` in
    `editorSongs` (S4's `{"songs": [{id, editable, …}]}`) gets `{kind: "fix", label: "Fix timing", href:
    "/editor/" + id}` appended. With `null` (S4 absent), the rows are unchanged.
- `songs.html` + `songs.js` (UX screen 1):
  - An "Add song" button (link `/songs/add`).
  - A cloud bar: "Cloud (<runner>): <state text>", [Warm up], [Stop now]. While warming up the text says
    "If Terminal asks you to sign in to Google, do it there."
  - A table: title and artist (`dir="auto"`), label, detail, and action buttons. A `post` action uses
    `postJSON` and then reloads the list.
  - On each refresh it also tries `GET /api/editor/songs` (S4). The rows go through `withFixLinks`; a failed
    request counts as `null`. The `T` key opens the chosen row's `fix` link, if it has one.
  - The selected row has `aria-selected="true"` and a CSS outline, and the selection is kept across
    refreshes by song id.
  - The list is polled every 2 s while any song is `queued` or `processing`, or the cloud is `warming` or
    `busy`; otherwise every 10 s.
  - Keys come from `listKey`. They are ignored while focus is in an input.
- `songs_add.html` + `songs_add.js` (UX screen 2, input half):
  - `<form id="link-form">` with `<input id="link" type="url" autocomplete="off" autofocus>` and "Add".
  - A drop zone covering the page, plus `<input id="file" type="file" accept="audio/*,video/*">`.
  - While busy it shows "Downloading… (can take a minute)" or "Copying…". Then it goes to
    `/songs/<id>/lyrics?find=1`. On error it shows the server's `error` text.
  - Any `warnings` are shown on the next page through `sessionStorage`, small, for T5.
- `songs_lyrics.html` + `songs_lyrics.js` (UX screen 2, lyrics half; UX6 order):
  - Title and artist inputs (`dir="auto"`), and `<select id="language">` with `fa`, `de` and `en`.
  - `<textarea id="lyrics" dir="auto" spellcheck="false">`, whose `lang` follows the select. Next to it:
    "One sung line per line", and the line count.
  - "Find lyrics" (LRCLIB, with the current title and artist) shows up to 5 matches, each as "Track –
    Artist (m:ss), with line times". "Use" fills the textarea and remembers `lrclib_id`. If the language select
    was not touched, it is set from the candidate's `language`. With `?find=1` and an empty textarea, the best
    match fills in by itself.
  - A lookup error is shown in words, and paste stays possible.
  - "Search the web" is `<a id="search" target="_blank" rel="noopener noreferrer">`. The HTML gives it
    **no** `href`; the script sets it from `searchHref(search_base, …)` on load and on every input change.
    The static tests and S3.sh check 6 accept only site paths in the HTML.
  - "Make a draft from the singing" (with "about N min" when `estimate_s.draft` is known) posts the draft
    request. While the draft runs, the page polls every 3 s. When `draft` arrives it offers "Use the draft",
    with "The draft makes mistakes: check every line."
  - `<button id="confirm">Looks right – make karaoke</button>` posts confirm, then goes to `/songs`.
  - When `editable` is false, the fields are read-only and the page shows the status detail.
  - `beforeunload` and Esc ask before throwing away unsaved edits.
- `songs.css`:
  - `textarea:lang(fa), #lyrics:lang(fa)` use `font-family: "SF Arabic", "Geeza Pro", system-ui,
    sans-serif`;
  - no `letter-spacing`;
  - `#drop.active` is highlighted;
  - `tr[aria-selected="true"]` gets an outline;
  - `#keys` is a small two-column grid at the bottom.

## 4. Files

Create (all in S3's owned paths):
- `karaoke/download.py`, `karaoke/lyrics/lrclib.py`, `karaoke/server/jobs.py`, `karaoke/server/routes_songs.py`
- `karaoke/web/songs.html`, `songs_add.html`, `songs_lyrics.html`, `songs.css`, `songs_core.js`, `songs.js`,
  `songs_add.js`, `songs_lyrics.js`
- Tests: `tests/test_download.py`, `tests/test_lrclib.py`, `tests/test_jobs_queue.py`,
  `tests/test_routes_songs.py`, `tests/test_songs_web.py`, `tests/test_songs_js.py`,
  `tests/js/songs_core_cases.js`
- `scripts/checks/S3.sh` (section 7), `plans/S3/verification.md` (at the end)

Do not touch:
- everything of S1 (`pyproject.toml`, `uv.lock`, `karaoke/library.py`, `cli.py`, `runners/`, `engine/`,
  `lyrics/normalize.py`);
- everything of S2 (`karaoke/server/app.py`, `routes_player.py`, `karaoke/web/common*`, `player*`,
  `Karaoke.command`, their tests, `scripts/checks/S2.sh`);
- S4's files (`routes_editor.py`, `karaoke/web/editor*`);
- `.gitignore`, `docs/`, `CLAUDE.md`, `.claude/`, `scripts/verify.sh`, `scripts/gate.py`.

No `conftest.py`. Small helpers are repeated per test file (as in S2).

## 5. Tests first

Write these before the code and see them fail. Only made-up text and synthetic tones (A13). Every test sets
`KARAOKE_HOME=tmp_path` and `KARAOKE_RUNNER=fake`, and deletes `KARAOKE_FAKE_FAIL` unless it is the subject.
**No network.** yt-dlp is replaced through `download.YDL_CLASS`, and LRCLIB through `lrclib.TRANSPORT`
(`httpx.MockTransport`). One test fixture fails any request that is not mocked. TestClient gets
`base_url="http://127.0.0.1:8765"`, `client=("127.0.0.1", 50000)` and, on POST,
`Origin: http://127.0.0.1:8765`.

| File | Asserts |
|---|---|
| `test_download.py` | <ul><li>`check_url`: https and http YouTube or music.youtube links pass. These are refused with "Paste a link": `""`, `"  "`, `ftp://x`, `file:///etc/hosts`, `javascript:alert(1)`, `not a link`.</li><li>`guess_title_artist` on made-up infos: <ul><li>track and artists;</li><li>"Made Artist - Made Song (Official Video)" gives ("Made Song", "Made Artist");</li><li>a made-up Persian "خواننده - ترانه (موزیک ویدیو)" gives ("ترانه", "خواننده");</li><li>"Only Title" with uploader "Someone - Topic" gives artist "Someone";</li><li>uploader "Channel" gives artist "".</li></ul></li><li>`guess_from_filename("Made Artist - Made Song.mp3")`.</li><li>`guess_language`: Persian gives `fa`; "Über" gives `de`; "hello" gives `en`; mixed Persian and Latin gives `fa`.</li><li>`fetch` with a fake class that writes `download.webm`: <ul><li>the exact option values of section 3;</li><li>**no** cookie, account or netrc keys at all;</li><li>no postprocessors;</li><li>outtmpl inside `dest`;</li><li>returns the path, the guessed title and artist, the duration, and the logged warnings.</li></ul></li><li>Errors and fallbacks: <ul><li>`DownloadError("\x1b[0;31mERROR:\x1b[0m boom")` gives `DownloadFailed("boom")`;</li><li>no file gives `DownloadFailed`;</li><li>duration None with a readable wav falls back to soundfile (3.0 s).</li></ul></li><li>`main([url])` with the fake class: exit 0, prints `WARNING:` lines, the file is gone. Failing: exit 1 with `FAILED:`.</li></ul> |
| `test_lrclib.py` | <ul><li>`parse_lrc`: two tags on one line, `[01:02]`, `[01:02.5]`, `[01:02.50]`, `[01:02.500]`, metadata tags ignored, sorted.</li><li>`search` (MockTransport): <ul><li>the request path is `/api/search`, the params are exactly `track_name`/`artist_name`;</li><li>the headers are only the generic `User-Agent`, `Accept` and httpx's transport headers, with no `Cookie`;</li><li>`"@" not in USER_AGENT`;</li><li>an empty first answer triggers one `q=` request, and never a third.</li></ul></li><li>`ConnectError`, `ReadTimeout`, 500, 404 and non-list JSON each raise `LookupFailed`.</li><li>Candidates: <ul><li>instrumental dropped;</li><li>the synced one keeps lines and starts, and drops the empty-text and `♪`-only lines with their times;</li><li>plain-only gives `starts None`;</li><li>`language` is `fa` for made-up Persian.</li></ul></li><li>`rank` puts synced first, then the closest duration, and keeps at most 5.</li><li>`line_starts_for`: <ul><li>returns the starts for the same line count and a duration within 2 s;</li><li>None for a different line count, a 2.5 s difference, an unknown audio duration, unsynced, non-increasing starts, or a start past the end.</li></ul></li><li>`main(["--list", file])` against a MockTransport prints counts and a total; the made-up lyric text never appears in stdout. A failure prints `BLOCKED:` and exits 3.</li></ul> |
| `test_jobs_queue.py` | With the fake runner and 3 s synthetic tones: <ul><li>`enqueue_make` marks the job `queue: true`, `created`, and the song `queued`. Nothing has run until `run_pending`; after it the song is `ready` and the job `done`.</li><li>`line_starts` are in `input/lyrics.json` when given, and absent when None.</li><li>With both stems present the stages are `["align"]`.</li></ul> **Acceptance 4:** <ul><li>a job enqueued by queue A is run by a new `SongQueue` B after `recover()` and `run_pending()`;</li><li>a queue job left `running` is reset to `created` (song `queued`), then done with `attempts == 2`;</li><li>a CLI job (no mark) left `created` is never run.</li></ul> Order and one at a time: <ul><li>two jobs run in `queued_at` order;</li><li>with `start()` and a spy runner that sleeps 0.2 s, the most jobs running at once is exactly 1;</li><li>`close()` returns within 3 s.</li></ul> Failure and pause: <ul><li>`KARAOKE_FAKE_FAIL=align` gives song `failed` and an error in the snapshot; `retry` gives `ready` and `attempts == 2`; `retry` with no failed job raises `LookupError`.</li><li>A spy runner raising `RunnerUnavailable`: that job `failed`, the queue `unavailable`, the second job still `created`. `request_warm_up` plus `run_pending` clears it and runs the second job.</li></ul> Warm up: the spy `warm_up` is called once, a `doctor` job is `done`, the state is `ready`. Idle stop with a fake clock: <ul><li>no stop before `idle_stop_s`;</li><li>one stop after, and none again;</li><li>no stop if the runner was never used.</li></ul> Draft: `enqueue_draft` leaves the song `needs_lyrics` with `draft_lyrics.txt` and both stems. Helpers: <ul><li>`stage_of` for colab-style and fake-style logs, and for an empty log;</li><li>`history` reads made-up job folders;</li><li>`estimate_seconds` with made-up numbers: the median ratio times the audio, the median total without audio, None with no history, and other runners or stages ignored.</li></ul> |
| `test_routes_songs.py` | Real `create_app()`: <ul><li>`/` gives 307 to `/songs`. The three pages give HTML; `/songs/nope/lyrics` gives 404.</li><li>**CSRF:** each POST route without `Origin`, and with `Origin: http://evil.example`, gives 403 and creates nothing.</li><li>A link with the fake YDL: `needs_lyrics`, the title, artist and `fa` guess, and `added.via/url/duration`. A bad link gives 400. A download failure gives 502 with "Drop in an audio file".</li><li>Upload of a wav: `needs_lyrics`, `added.via == "file"`, duration 3.0. `.txt` gives 400. A `Content-Length` over the limit gives 413.</li></ul> **Acceptance 1:** an uploaded file is `needs_lyrics`; after confirm, `queued` (in the confirm answer and the list); after `get_queue(app).run_pending()`, `ready`, and playable in `/api/player/songs`. **Acceptance 2:** <ul><li>a MockTransport raising `ConnectError` gives 200 with `error` set and `results == []`;</li><li>confirm with pasted text gives `queued`, then `ready`;</li><li>a lookup on an unknown song gives 404 and the transport is never called.</li></ul> **Acceptance 3:** <ul><li>after add, lookup, detail and list calls, `jobs_dir()` holds no job for the song and `pending()` is empty;</li><li>after confirm there is exactly one `make` job;</li><li>a draft job exists only after `POST …/draft`.</li></ul> Confirm rules: <ul><li>empty lyrics gives 400; language `xx` gives 400;</li><li>while `queued`, 409; `ready` and reviewed, 409;</li><li>`ready` and unreviewed is allowed, with stages `["align"]` (item 6).</li></ul> LRCLIB line times: a chosen synced candidate puts `line_starts` in the job; after deleting a line there are none. List: labels, details and actions per status as in the section 3 table; no row has a `fix` action (that is `songs.js`'s job). Retry gives 409 without a failed job, and 409 for a `ready` song that still has an old failed job; warm up and stop through the API (stop gives 409 while busy). `timeline.minutes_add_to_ready` is set after ready. |
| `test_songs_web.py` | For `songs.html`, `songs_add.html`, `songs_lyrics.html`: <ul><li>no inline script body, no `style` attribute or tag, no `on*` attribute, no module script;</li><li>`<meta charset="utf-8">`;</li><li>scripts in the order `common.js`, `songs_core.js`, then the page script;</li><li>each `src`/`href` is `/static/…` (and the file exists), `/songs…`, `/player…`, or `/`;</li><li>`<dl id="keys">` on every page.</li></ul> Page details: <ul><li>add page: `#link` with `type="url"`, `#file` with `accept` containing `audio/*`;</li><li>lyrics page: `#lyrics` with `dir="auto"` and `spellcheck="false"`; `#language` has options `fa`, `de` and `en`; `#confirm` text is "Looks right – make karaoke";</li><li>`songs.css` has a `:lang(fa)` rule naming `Geeza Pro`, and no `letter-spacing`.</li></ul> |
| `test_songs_js.py` + `tests/js/songs_core_cases.js` | Same harness as S2's `test_player_js.py`: `osascript -l JavaScript`; the test **fails** without osascript; one parametrized test per case. Cases (at least 15): <ul><li>`listKey` for each key in section 3, with and without Shift;</li><li>`null` with meta, ctrl or alt, and for `x`;</li><li>`formKey`: `add` Escape; `lyrics` Escape; Enter+meta and Enter+ctrl confirm; plain Enter null.</li><li>`KEY_HELP` consistency for each page: <ul><li>every non-native entry's events give a non-null action;</li><li>the set of actions from the help equals the set of actions the key function can return (so every key is shown on screen).</li></ul></li><li>`move`: -1 down gives 0; the last row down stays; 0 up stays; count 0 gives -1.</li><li>`searchHref` for `fa` (Persian word, encoded), `de` and `en`; an empty artist adds no double space.</li><li>`lineCount` with blank lines.</li><li>`withFixLinks`: editable gives a `fix` href `/editor/<id>`; `editable: false`, a missing id and `null` add nothing; other actions stay in order.</li></ul> |

## 6. Order of work (implementer; no user needed until step 7)

1. Before branching, the orchestrator commits the approved `plans/S3/` (and `plans/S4/`, if it is approved) on
   `main`. S3.sh check 5 counts untracked files, so an untracked `plans/S4/` in the same checkout would fail
   it. Then `git switch -c s3-adding-songs main`. Record `df -k /` in the `verification.md` notes. **Do not
   stop** the Karaoke server already on port 8765 (the user's).
2. Write the section 5 tests. Run `uv run pytest -q tests/test_download.py tests/test_lrclib.py
   tests/test_jobs_queue.py tests/test_routes_songs.py tests/test_songs_web.py tests/test_songs_js.py` and
   see them fail.
3. Code, in this order: `download.py`, `lrclib.py`, `jobs.py`, `routes_songs.py`, `songs_core.js`, then
   the HTML, CSS and page scripts.
4. Write `scripts/checks/S3.sh` exactly as in section 7, then run `bash scripts/verify.sh S3` until it passes.
   - The whole suite must stay green, including S2's `test_server_app.py` (every real GET route) and
     `test_web_static.py` (no URL in web files).
   - Ruff `B`: use `Annotated` for dependencies.
5. Optional T6 pre-check, only if the user supplies the song list file outside the repo: run
   `uv run python -m karaoke.lyrics.lrclib --list <file>` and paste only the count lines.
6. Write `plans/S3/verification.md` with the real output of `verify.sh S3`, `df -k /` before and after, and
   any deviation. Commit locally on `s3-adding-songs`. Do not push.
7. Hand over to the user for section 8. Do not fill in any result yourself.

## 7. `scripts/checks/S3.sh` (exact contents)

```bash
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
```

Notes on the check:
- Check 6 drives the real launcher, the real yt-dlp (generic extractor on a file served by this Mac, confirmed
  possible today) and real HTTP to a local LRCLIB stub. No request leaves the Mac. The real YouTube path
  (T5) and real LRCLIB (T6) are the human check.
- Check 6 keeps the S2 pattern for refusing other devices. With no network address it prints a `NOTE:`
  and does not pass silently.
- Check 5 runs only on `s3-adding-songs`, so later runs on other branches do not fail because of other
  steps' files.

## 8. Human check (user; results are written down by the user, never estimated)

1. Close the Terminal window of the Karaoke that is running now (it runs the old code). Double-click
   `Karaoke.command`. Expect the browser at `http://127.0.0.1:8765/songs`, with the key list at the bottom.
2. Press `W` (or click Warm up). If Terminal asks you to sign in to Google, do it there. Note how long it took
   until "Cloud … ready (Tesla T4)".
3. **Start a stopwatch.** Press `A`, paste a YouTube or YouTube Music link of a Persian song, then Enter.
   Write down: did it work? If not, the error text. Any warning shown under the title (T5).
4. On the lyrics screen: did LRCLIB find the song? With line times (T6)? If not, use "Search the web" and
   paste, or "Make a draft" and correct it. Check the title, artist and language `fa`.
5. Press `⌘ Enter` ("Looks right – make karaoke"). On the list, watch Queued, then the stage text, then "Not
   fixed yet". **Stop the stopwatch.** Write down the minutes, against 20 (UX3). The detail screen also shows
   `minutes_add_to_ready`, measured from adding.
6. Click "Play line by line": does the text match the singing?
7. Optional:
   - drop an audio file onto the Add song page;
   - add a second song, close Terminal while it is Queued, start again, and see it continue;
   - leave Karaoke idle 15 minutes and see "Cloud stopped", or click Stop now.
8. T6, if you have a list of the chosen songs: put `title | artist` lines in a file **outside the repo** and run
   `uv run python -m karaoke.lyrics.lrclib --list <file>`. Write down only the total line.

## 9. Risks

| Risk | Mitigation |
|---|---|
| YouTube without a JS runtime fails or lacks audio formats (T5). | The error says to drop in a file (UX table). Warnings are shown. A fix needs item 4 (S1's files or a brew install, the user's call). |
| yt-dlp breaks before 12-24 because YouTube changes. | Upgrading changes `uv.lock` (S1's): user decision. Files always work. |
| LRCLIB has few of the Persian songs (T6). | Web search and paste, then the draft (UX6). Coverage is measured in step 8. |
| LRCLIB line times come from another recording (a different intro). | Used only within ±2 s of the song's duration and with the same line count. Otherwise the S1 whole-song pass runs. |
| The Colab sign-in prompt comes from the server process. | It appears in the Karaoke Terminal window, and the cloud bar says so. If sign-in is never done, `colab new` waits there and the queue stays in "warming". Close and reopen Karaoke; the jobs resume (A6). |
| The cloud is unavailable (no T4). | The queue pauses instead of failing every song. The failed song offers Retry, and the CLI notebook fallback is named in the message. Hand timing via item 3a. |
| The "time left" rests on few runs (one make, one draft today). | Shown as "about"; derived only from recorded `job.json`/`metrics.json`. Never shown without history. |
| CSRF from a web page in the same browser to `127.0.0.1`. | Same-origin `Origin` check on every POST (tested, and in S3.sh). |
| Upload and download use temp space (system temp, same disk). | Temp dirs are deleted after `create_song`. 300 MB limit. Song folders as before. |
| Parallel S4 adds routes, or its API shape changes before approval. | Disjoint prefixes (item 3). S2's `RouteConflict` stops start-up on an exact clash. Only `withFixLinks` reads S4's API, and a failed request shows no link. |
| S4 rewrites `project.json` without S3's extra keys. | Only the timeline display loses them. Nothing depends on them after the job. |
| Thread safety. | The queue lock covers enqueue, retry and the pick. Confirm refuses while queued or processing. S1 writes JSON atomically. |
| S2's tests scan every web file and every real GET route. | The design follows both (section 2). The full suite runs in `verify.sh S3`. |
| The user's old server on 8765 runs the old code. | Restart in step 1 of section 8. |

## 10. Acceptance mapping

| Criterion | Evidence |
|---|---|
| With the `fake` runner, an added file goes `needs_lyrics` → `queued` → `ready`. | `test_routes_songs.py` (upload, confirm, `run_pending`); `S3.sh` check 6 (dropped file and link through the launcher, with the real worker thread). |
| Lookup failure or no network still allows pasting. | `test_lrclib.py` (ConnectError, timeout, 500, bad JSON); `test_routes_songs.py` (200 with error, then confirm); `S3.sh` check 6 (stub 503, then paste to ready). |
| No job starts before "Looks right". | `test_routes_songs.py` (no job after add, lookup, detail and list; one make job after confirm; a draft only on request); `S3.sh` check 6 (no job 2 s after lookup, empty `pending`, draft only after POST). |
| A queued job survives a server restart. | `test_jobs_queue.py` (a new queue runs the old queue's job; a `running` job is reset and finishes at attempt 2; unmarked jobs are ignored); `S3.sh` check 6 (jobs queued by an earlier process finish after the launcher starts). |

## 11. Notes for the orchestrator

- Items 1 to 3 of section 0 need the orchestrator. Item 3 matches `plans/S4/plan.md` as read at 23:06
  (issue 2 A and issue 4 A). If S4's approved plan changes `/editor/{song_id}` or the `editable` field of
  `GET /api/editor/songs`, tell S3's implementer.
- **T1** is out of date: free disk 14,200,536 KiB today, not 9.4 GB. CLAUDE.md's "under 10 GB free" is also
  out of date. Neither changes S3.
- **T5** can be narrowed with the source facts in section 2. **T6**'s API shape is verified; coverage is not.
- S3 needs no change to `pyproject.toml`, `uv.lock` or any S1, S2 or S4 file, unless the user picks one of
  items 1, 2 or 4.

## Approval (2026-12-15)

The user approved this plan ("go ahead") with the orchestrator's recommendations: words are fixed through S3 "Edit lyrics" before timing (no text editing in S4); S2.sh may accept /songs (orchestrator, after merge); a small player follow-up after merge; strict overlap on re-tap; hand-timed songs are not rerun; a draft may run before "Looks right" when the user presses it; web search uses Google; the stated defaults stand.

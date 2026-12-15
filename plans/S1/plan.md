# Plan: S1, Cloud engine and runners

Planned 2026-12-15 by the planner. Target 2026-12-17. Wave W1. Depends on nothing.
Authority: `docs/plan/implementation-plan.md`, Step S1. Architecture: A3 to A9, A12. Brief: sections 2 to 5.

**Goal.** A song and its lyrics become `vocals.flac`, `instrumental.flac` and word timings in `project.json`.

---

## 0. Decisions needed before approval (contradictions, not adapted to)

1. **`jobs/` is not git-ignored, and no step owns `.gitignore`.** The architecture puts job folders at
   `jobs/<id>/` (`input/`, `output/`). They hold a copy of the song's audio, `lyrics.json` (song lyrics) and
   job zips. `git check-ignore jobs/x/input/lyrics.json` returns nothing today. Only `songs/` is ignored.
   Also `.opus` and `.webm`, which yt-dlp often produces, are not ignored by extension. This breaks Global
   rule 2 the first time a job runs. **Proposed fix:** before implementation, the orchestrator adds the
   line `jobs/` to `.gitignore`, with the user's OK. Optionally also `*.opus`, `*.webm`, `*.zip`. The
   planned `scripts/checks/S1.sh` checks `jobs/` is ignored. It fails until this is done.
2. **`uv.lock` is in no step's owned paths.** `scripts/verify.sh` runs `uv run`, and that creates the file.
   **Proposed:** `uv.lock` belongs with `pyproject.toml` (S1). Later steps never change either one (D2).
3. **T3 is out of date (in a good way). It needs an update by the orchestrator.** See section 2. No
   `~/.colab-cli-oauth-config.json` is needed. The CLI ships its own OAuth client. Sign-in is a
   copy-and-paste code flow in the terminal.

Points 1 and 2 need a yes or no from the user. Point 3 changes no design. It only corrects a traced fact.

## 1. Prerequisites checked on disk (2026-12-15)

| Check | Result |
|---|---|
| Branch / tree | `p0-bootstrap`, clean. No local `main` branch exists. Implementer creates branch `s1-cloud-engine` from `p0-bootstrap`. |
| `scripts/check-plan.sh` | `PASS: 6 step(s)` |
| S1 owned paths | `karaoke/`, `notebooks/`, `tests/`, `pyproject.toml` absent. `plans/` and `scripts/checks/` exist and are empty. |
| `scripts/verify.sh` | Runs `uv run ruff check .` and `uv run pytest -q` once `pyproject.toml` exists, then `bash scripts/checks/S1.sh`. So `ruff` and `pytest` must be in the default dev group. At least one test must exist, because pytest exits 5 when it collects no tests. |
| `.gitignore` | Ignores audio and video extensions, `songs/`, `.env`, `*client_secret*.json`, `*oauth-config*.json`. Does **not** ignore `jobs/` (section 0). |

## 2. Traced facts re-verified

| Fact | Status today | Evidence |
|---|---|---|
| **T1** This Mac | **True.** | `sysctl`: Apple M1, 8 GiB. `df`: 9.4 GiB free (9,877,556 KiB). `ffmpeg`, `uv`, `node`, `python3.12`, `deno`, `colab` absent. `python3` is 3.9.6. `git`, `gh`, `brew` are in `/opt/homebrew/bin`. macOS 26.5.2 arm64. `brew info uv`: formula 0.13.5, bottled, not installed. |
| **T2** Colab CLI needs Python 3.12 or newer | **True.** | `pyproject.toml` on GitHub main has `requires-python = ">=3.12"`. PyPI `google-colab-cli` latest is 0.8.1 (2026-12-05), `requires_python >=3.12`. The README says "supports Linux and macOS only". `new -s NAME --gpu T4`, `upload`, `exec -f`, `download`, `stop` are all in the README command index. |
| **T3** Sign-in and free GPU | **Sign-in: partly resolved from source (T3 is out of date). Free T4: still unverified.** | v0.8.1 `auth.py`: if `~/.colab-cli-oauth-config.json` does not exist, the CLI loads a bundled `colab_cli/oauth_config.json`. The file is present at tag v0.8.1. Docs: the sign-in flow prints a URL, the user signs in, then pastes the code into the terminal. The token goes into the macOS keychain. Docs also mention an "accept Colab Terms of Service in the browser" hint for new accounts. The docs list T4 as the "standard free-tier GPU", but nothing says a free account gets one through the CLI. None of this has been run. |
| **T4** torchaudio alignment API | **Resolved at source level. The runtime check is still to do.** | Checked in `pytorch/audio` source at tags v2.8.0, v2.9.0, v2.10.0, v2.11.0, v2.11.1 and main. `functional/__init__.py` exports `forced_align`, `merge_tokens`, `TokenSpan`, and `pipelines/__init__.py` exports `MMS_FA` at every one of these tags. In 2.8 and 2.9 `forced_align` is wrapped in `dropping_support` (a deprecation warning). From 2.10 it is plain. PyPI: torchaudio 2.11.1 is the newest, needs `torch>=2.11`. torch is at 2.15.0. The torchaudio README says 2.11 "works with torch 2.11 and with every future torch release". `forced_align` calls a compiled op (`torch.ops.torchaudio.forced_align`). `MMS_FA` labels: `- a i e n o u t s r m k l d g h y b p w c v j z f ' q x *`, 16 kHz. |

Other facts found while planning. All come from source or docs; none has been run.
- **demucs 4.1.0** (PyPI, 2026-07-11) no longer uses torchaudio for inference. It decodes with `sphn`, or
  `ffmpeg` for other formats. Its own FLAC output needs ffmpeg. Weights now come from the Hugging Face hub.
  `demucs/remote/htdemucs_ft.yaml` exists, and `demucs.api.Separator` has `separate_tensor`. This plan
  writes FLAC with `soundfile`, so it does not depend on that.
- **`colab exec`** in v0.8.1 has `--timeout` (default 30 s). It counts seconds with no output: a run fails
  after that much silence, and `0` means no limit. It also has `--env KEY=VALUE`. A `sys.exit(n)` in the
  remote code becomes the CLI's exit code. So the cloud job must print often, and the runner passes a
  generous `--timeout`.
- **`colab upload` / `download`** send the whole file as one base64 Jupyter Contents API request. The
  default remote path argument is `content`, so remote paths look relative to `/`. Whether there is a size
  limit, and the exact path mapping, are unverified.
- **uroman 1.3.1.1** is pure Python (depends only on `regex`). It can romanize on the Mac, so the
  romanize-to-tokens step can be tested here without torch.
- `'‌'.isspace()` is `False` in CPython, so `str.split()` never splits on ZWNJ. NFC keeps ZWNJ.

T5 and T6 are not used by S1. **T7 (Persian word timing on sung audio) stays unverified.** Only the human
check after the first real run can speak to it. No accuracy figure may be written anywhere.

## 3. Design (within A3 to A9, A12)

### Data
- `library.data_root()` is `$KARAOKE_HOME` if set, otherwise the repo root. Songs live in
  `<root>/songs/<song_id>/` and jobs in `<root>/jobs/<job_id>/`. Every test sets `KARAOKE_HOME` to a
  temporary directory.
- `project.json` uses exactly the architecture schema. Unknown top-level keys are kept and allowed, so later
  steps need not edit `library.py`. The song folder has fixed file names: `source.<ext>`, `vocals.flac`,
  `instrumental.flac`, and optionally `draft_lyrics.txt`.
- `jobs/<id>/job.json` fields: `schema_version`, `id`, `song_id`, `kind` (`make|draft|doctor`), `stages`,
  `language`, `runner`, `state` (`created|running|awaiting_result|done|failed`), `attempts`, `error`,
  `created_at`, `updated_at`, `durations` (seconds: `total`, plus `upload`, `exec`, `download` for colab).
  Plus `input/`, `output/`, `log.txt`.
- `input/` holds:
  - `job.json`: the cloud copy, with `cloud_requirements` from `engine/pins.py`.
  - `source.<ext>`: or `vocals.flac` for an align-only rerun.
  - `lyrics.json`: lines, then words. Each word has its normalized `text` and its MMS `tokens`, romanized
    on the Mac. Optional `line_starts` from LRCLIB, which S3 fills in.
- `output/` holds `vocals.flac`, `instrumental.flac` (FLAC, 44.1 kHz, stereo, PCM_16), `timings.json`
  (same lines and words, each word with `start`, `end`, `score`, each line with `flagged`),
  `draft_lyrics.txt` (draft kind), `doctor.json` (doctor kind), `metrics.json`, and `error.json` on failure.
- `metrics.json` holds seconds per stage (`setup`, `decode`, `separate`, `align`, `transcribe`), `total`,
  `audio_seconds`, `device`, `gpu_name`, and the versions of python, torch, torchaudio, demucs and whisper.
  This is where "duration recorded" comes from.

### Job bundle (A4: engine code travels with the job)
`engine/bundle.py` builds `jobs/<id>/bundle-<id>.zip` from:
- `input/**`
- `karaoke/__init__.py` (kept free of imports)
- `karaoke/engine/*.py`

Nothing else from `karaoke/` goes in. It also reads a result zip back into `output/`. Engine modules
import only the standard library, numpy, soundfile, `karaoke.engine.*`, and the ML packages. ML imports
happen inside functions. Engine code must parse as Python 3.10, because Colab's Python version is
unverified.

### Cloud side
- `engine/colab_bootstrap.py` uses the standard library only. It is the one entry point for both the
  `colab` and `notebook` runners. `main(job_zip)` does these steps in order:
  1. Unzip to `/content/kb/<job_id>/`.
  2. `pip install -q <cloud_requirements>`.
  3. Print the torch, torchaudio and CUDA versions and the GPU name.
  4. Run `python -m karaoke.engine.main <workdir>` as a subprocess with `PYTHONPATH=<workdir>`. A fresh
     process means no stale modules between jobs.
  5. Stream its output line by line, and print a heartbeat every 20 s.
  6. Zip `output/` to `/content/kb/<job_id>-result.zip`.
  7. `sys.exit(rc)`.

  The script reads the job zip path from `argv[1]` or from `$KB_JOB_ZIP` (for `colab exec --env`).
- `engine/main.py` runs the stages in order. It skips a stage whose output already exists (resume, A6).
  It writes `metrics.json`. On an exception it writes `error.json` (stage and traceback) and exits 1.
  Stage functions are passed in as a mapping, so tests can swap in stubs.
- `separate.py`:
  1. Decode the source with `ffmpeg` (A12) to 44.1 kHz stereo float.
  2. Run `demucs.api.Separator("htdemucs_ft")` on CUDA.
  3. `vocals` is the vocals source. `instrumental` is the sum of the other sources.
  4. Write both with `soundfile` as FLAC. Clip to [-1, 1].
- `align.py`:
  1. Load `torchaudio.pipelines.MMS_FA` with star. Resample the vocals to 16 kHz mono.
  2. Compute emissions in chunks of 30 s or less, with about 2 s of context that is trimmed afterwards.
     Full self-attention over a 4-minute song is too large for one pass. This is derived from the
     attention cost, not measured.
  3. **Pass 1:** the whole song, with a star token between lines. Its result gives line windows. If
     `line_starts` exists, those windows are used and pass 1 is skipped.
  4. **Pass 2:** each line within its padded window, giving word times.
- `align_core.py` (pure Python and numpy, tested on the Mac):
  - turns token spans into word times;
  - interpolates words that have no tokens (score 0);
  - builds windows from pass 1 or from `line_starts`;
  - enforces order (monotonic, ends clipped to the next start);
  - flags lines whose lowest word score is below `LOW_SCORE`.
  `LOW_SCORE` is an **unmeasured default**: 0.2, the mean token probability. Retune it after the first
  real song.
  If a line cannot be aligned, its words are spread evenly over its window and the line is flagged; the job
  does not fail. If alignment fails as a whole, the job fails but keeps its stems.
- `transcribe.py` runs Whisper `large-v3` on the vocals (A9) with `language=<lang>`. The segment texts,
  normalized, are written to `draft_lyrics.txt`.
- `doctor.py`: no audio. It writes the versions and these checks to `doctor.json`:
  - `torch.cuda.is_available()` and the GPU name;
  - `hasattr(torchaudio.functional, "forced_align")`;
  - `torchaudio.pipelines.MMS_FA` exists;
  - `shutil.which("ffmpeg")`;
  - the demucs version, and whether `htdemucs_ft` is listed.

  This checks T3 and T4 on the real runtime before any song is uploaded.
- `pins.py`: `CLOUD_REQUIREMENTS = ["torch>=2.11", "torchaudio==2.11.1", "demucs==4.1.0",
  "openai-whisper==20250625", "librosa>=0.10"]`. This must equal the `ml` extra, string for string
  (a test checks it). librosa is for S5 refinement (D2).
- `romanize.py` runs on the Mac, when the job is built. It calls uroman with `fas`, `deu` or `eng`. Then it
  lowercases and keeps only `MMS_LABELS` characters (excluding blank and star). The label set is
  hard-coded from the torchaudio 2.11.1 source above. The doctor job logs `MMS_FA.get_dict()` so the two
  can be compared.

### Runners (A4)
- `runners/base.py` defines the `Runner` protocol:
  - `name`
  - `run(job_dir, log) -> None`, which raises `JobFailed` or `RunnerUnavailable`
  - `warm_up()`
  - `stop()`
- It also defines `get_runner(name)`.
- `runners/job.py` covers:
  - creating a job from a song;
  - state changes in `job.json` (`attempts += 1` on every run);
  - `run_job(job_dir, runner)`: the song goes `processing`, then `ready` or `failed`;
  - `apply_result`: check that `timings.json` has the same words in the same order, then
    `library.update_timings`;
  - after success, move the stems into the song folder and delete the job's copy of the source and the
    zip, to save disk;
  - on failure, keep everything.
- `fake`: writes synthetic FLAC stems and evenly spaced, ordered word timings. The stem length comes from
  the input when `soundfile` can read it; otherwise 2 s plus 0.6 s per word. If
  `KARAOKE_FAKE_FAIL=<stage>` is set, it fails at that stage.
- `colab`: runs the `colab` CLI from the project venv (next to `sys.executable`, or on `PATH`) through an
  injectable command function. Arguments always go as a list, never with `shell=True`. Session name
  `karaoke`. The steps:
  1. `colab status -s karaoke`. If that exits non-zero, run `colab new -s karaoke --gpu T4` with stdin and
     stdout attached to the terminal, so a first-time sign-in prompt is usable.
  2. `colab upload -s karaoke <bundle> content/kb_<id>.zip`.
  3. `colab exec -s karaoke -f karaoke/engine/colab_bootstrap.py --timeout 600 --env KB_JOB_ZIP=/content/kb_<id>.zip`,
     with output streamed to `log.txt`.
  4. `colab download -s karaoke content/kb/<id>-result.zip <job>/result.zip`.
  5. Unpack and apply.

  The time of each step goes into `durations`. If `new` fails, it raises `RunnerUnavailable` with the
  notebook fallback in the message. It never falls back to a CPU runtime silently. These are unverified
  until the first live session: the `status` exit code, and whether `content/...` maps to `/content/...`.
  The implementer confirms both with `colab ls -s karaoke`, keeping the remote root in one constant.
- `notebook`: builds the bundle, sets `awaiting_result`, and prints the steps:
  1. Open `notebooks/karaoke_job.ipynb` in Colab.
  2. Choose a T4 runtime.
  3. Upload the zip and use "Run all".
  4. Download `result-<id>.zip`.
  5. Run `python -m karaoke.cli import-result <job_id> <zip>`.
- `local`: a stub. If `torch` cannot be found, it raises `RunnerUnavailable("needs the ml extra; not for
  this Mac")`. Otherwise it runs `colab_bootstrap.main` locally. That second branch is untested.
- `notebooks/karaoke_job.ipynb`: cells for checking the GPU (`nvidia-smi`), uploading
  (`google.colab.files.upload`), unzipping the bundle, running `python -m karaoke.engine.colab_bootstrap
  <zip>`, and downloading the result. Saved with no outputs and `execution_count: null`.

### CLI (`python -m karaoke.cli`, argparse)
- `make AUDIO LYRICS --lang {fa,de,en} --runner {colab,notebook,local,fake} [--title] [--artist]`
- `draft AUDIO --lang --runner`: separate and transcribe. The song stays `needs_lyrics`, and the draft goes
  to `draft_lyrics.txt`.
- `rerun JOB_ID [--runner]`
- `import-result JOB_ID ZIP`
- `doctor --runner colab`
- `show SONG_ID [--line N]`: prints the word times, for the human spot check.
- `warmup --runner colab`
- `stop --runner colab`

The lyrics file is read as UTF-8, and a BOM is accepted. Exit codes:
- 0: success.
- 1: the job failed. It prints `FAILED: job <id> ... rerun: python -m karaoke.cli rerun <id>`.
- 2: usage error.
- 3: the runner is unavailable. It prints `BLOCKED: <reason and what to do>`.

### `library.py`
- `SCHEMA_VERSION`, `LANGUAGES`, `STATUSES`
- `data_root()`, `songs_dir()`, `jobs_dir()`
- `new_song_id(title)`: a timestamp plus an ASCII slug, or `song`.
- `new_project(title, artist, language, lines_of_words, status)`
- `validate(project) -> list[str]`: an empty list means valid.
- `read(path)`: raises `ProjectError` if the file is invalid.
- `write(path, project)`: validates, then writes atomically (temp file and `os.replace`, UTF-8,
  `ensure_ascii=False`).
- `set_status(...)`
- `update_timings(project, timed_lines, force=False)`:
  - word texts must match one to one, in order;
  - refuses if `reviewed` is true unless `force`;
  - sets each line's `start`, `end` and `flagged`.

### `lyrics/normalize.py`
- `normalize_text(text, lang)`:
  - remove the BOM;
  - NFC;
  - drop LRM and RLM;
  - turn NBSP and runs of spaces into single spaces, and trim each line;
  - for `fa` only:
    - ي U+064A becomes ی U+06CC, and ك U+0643 becomes ک U+06A9;
    - remove tatweel U+0640 and diacritics U+064B to U+0652 and U+0670;
    - keep ZWNJ U+200C, turn runs of ZWNJ into one, and drop ZWNJ at the start or end of a word.
- `tokenize(text, lang) -> list[list[str]]`: normalizes, drops empty lines, and splits words on whitespace
  only, never on ZWNJ.

## 4. Files

Create (all in S1's owned paths):
- `pyproject.toml`. Python `>=3.12`.
  - Base dependencies: `fastapi`, `uvicorn`, `python-multipart`, `httpx`, `yt-dlp`, `segno` (QR, S6),
    `numpy`, `soundfile`, `uroman==1.3.1.1`, `google-colab-cli==0.8.1`.
  - `[project.optional-dependencies] ml` = the five `CLOUD_REQUIREMENTS` strings.
  - `[dependency-groups] dev = ["pytest", "ruff"]`.
  - hatchling build with `packages = ["karaoke"]`.
  - `[tool.ruff]` with line-length 110, and `[tool.pytest.ini_options] testpaths = ["tests"]`.
- `uv.lock` (generated; section 0).
- `karaoke/__init__.py` (no imports), `karaoke/cli.py`, `karaoke/library.py`.
- `karaoke/lyrics/__init__.py`, `karaoke/lyrics/normalize.py`.
- `karaoke/engine/`: `__init__.py`, `pins.py`, `bundle.py`, `romanize.py`, `align_core.py`, `align.py`,
  `separate.py`, `transcribe.py`, `doctor.py`, `main.py`, `colab_bootstrap.py`.
- `karaoke/runners/`: `__init__.py`, `base.py`, `job.py`, `fake.py`, `colab.py`, `notebook.py`, `local.py`.
- `notebooks/karaoke_job.ipynb`.
- `tests/test_*.py` as listed in section 5. No `conftest.py`: it would be a file shared with later steps.
- `scripts/checks/S1.sh` (section 7).

Do not touch: `.gitignore` (section 0), `docs/`, `scripts/verify.sh`, `scripts/gate.py`, `.claude/`,
`CLAUDE.md`.

## 5. Tests first

Write these before the code. Each one must fail if the behaviour is reverted. Use only made-up text and
synthetic audio. No network: subprocess and `colab` are always faked.

| File | Asserts |
|---|---|
| `test_normalize.py` | <ul><li>ي and ك are converted for `fa`, and left alone for `en`.</li><li>Tatweel and diacritics are removed.</li><li>`tokenize("می‌خوام برم", "fa") == [["می‌خوام", "برم"]]`, and the ZWNJ is still in the word.</li><li>A double ZWNJ collapses, and an edge ZWNJ is dropped.</li><li>BOM, LRM, RLM and NBSP are handled.</li><li>Empty lines are dropped.</li><li>`de` umlauts are kept.</li></ul> |
| `test_library.py` | <ul><li>`new_project` then `write` then `read` round-trips.</li><li>`validate` reports a bad language, a bad status, a negative time, and start greater than end.</li><li>Unknown top-level keys are kept.</li><li>`update_timings` sets the times and the line start, end and `flagged`.</li><li>It rejects a word-count or text mismatch.</li><li>It refuses when `reviewed` is true unless `force`.</li><li>The write is atomic: there is no partial file if a fault is injected.</li></ul> |
| `test_romanize.py` | <ul><li>Made-up Persian words give non-empty tokens, all from `MMS_LABELS`.</li><li>A ZWNJ word comes back as one entry.</li><li>A word of digits or punctuation only gives `[]`.</li><li>`de` and `en` words lowercase into labels.</li></ul> |
| `test_align_core.py` | <ul><li>Synthetic token spans map to the right word times, including the frame-to-seconds ratio and the window offset.</li><li>A zero-token word is interpolated and scores 0.</li><li>Windows from `line_starts` skip pass 1.</li><li>Order is enforced (no overlap, monotonic).</li><li>A line with a low score is flagged and a line with a high score is not.</li></ul> |
| `test_bundle.py` | <ul><li>The zip holds `input/**`, `karaoke/__init__.py` and `karaoke/engine/*.py` only.</li><li>A result zip unpacks into `output/`.</li><li>Every `karaoke/engine/*.py` parses with `ast.parse(..., feature_version=(3, 10))`.</li><li>No engine module imports `karaoke.` outside `karaoke.engine` (checked through the AST).</li></ul> |
| `test_engine_main.py` | With stub stages: <ul><li>stages run in order, and stages already done are skipped;</li><li>`metrics.json` has seconds for each stage;</li><li>a raising stage writes `error.json`, exits 1, and keeps the outputs of earlier stages.</li></ul> |
| `test_pins.py` | `pins.CLOUD_REQUIREMENTS` equals the `ml` extra in `pyproject.toml`, and no ML name appears in the base dependencies. |
| `test_no_torch.py` | In a subprocess, with a `sys.meta_path` blocker that raises on `torch`, `torchaudio`, `demucs`, `whisper` and `librosa`: import `karaoke`, `karaoke.cli`, `karaoke.library`, `karaoke.lyrics.normalize`, all of `karaoke.runners.*`, and all of `karaoke.engine.*`. All imports succeed. |
| `test_fake_runner.py` | **Acceptance 2:** <ul><li>a job gives a valid `project.json` with one timing per lyric word, in order;</li><li>both stems are readable FLAC and at least as long as the last word end.</li></ul> **Acceptance 3:** <ul><li>with `KARAOKE_FAKE_FAIL=align` the job is `failed`, the song is `failed`, and `input/`, `log.txt` and `error` are kept;</li><li>a rerun gives `done`, `attempts == 2`, and the song `ready`.</li></ul> |
| `test_colab_runner.py` | With a fake command function: <ul><li>the exact argument lists for `status`, `new`, `upload`, `exec` (with `--timeout` and `--env KB_JOB_ZIP=`) and `download`;</li><li>an existing session skips `new`;</li><li>`new` failing raises `RunnerUnavailable` that mentions the notebook;</li><li>`exec` failing gives a failed job with the log kept;</li><li>a Persian file name with spaces goes through unquoted as one list item;</li><li>`durations` are recorded.</li></ul> |
| `test_notebook.py` | <ul><li>The `.ipynb` is valid nbformat 4 JSON, has no outputs, and calls `karaoke.engine.colab_bootstrap`.</li><li>The notebook runner leaves the job `awaiting_result` with a zip.</li><li>`import-result` with a fake result zip makes the song `ready`.</li></ul> |
| `test_local_runner.py` | With `find_spec("torch")` patched to `None`: `RunnerUnavailable`. |
| `test_cli.py` | With the fake runner: <ul><li>`make`, `rerun`, `show` and `import-result` work, and so does reading a BOM lyrics file;</li><li>exit codes are 0, 1, 2 and 3;</li><li>`draft` with the fake runner leaves the song `needs_lyrics` with `draft_lyrics.txt`.</li></ul> |

## 6. Order of work (implementer, no user needed)

1. `brew install uv`, then `uv python install 3.12`. Record `du -sh` of `~/.local/share/uv` and `.venv`
   afterwards in `verification.md`. Never `uv sync --extra ml` on this Mac.
2. `pyproject.toml`, then `uv lock` and `uv sync`. Check that `uv run colab --help` and
   `uv run colab exec --help` show `--timeout` and `--env`. This needs no sign-in.
3. Tests from section 5. Run them and see them fail.
4. Code, in this order: `normalize`, `library`, `engine/pins`, `romanize`, `align_core`, `bundle`,
   `engine/main`, `runners/job`, `fake`, `cli`, `colab`, `notebook`, `local`, the notebook, the cloud
   stage modules, `doctor`.
5. `scripts/checks/S1.sh`, then `scripts/verify.sh S1` until it passes.
6. Stop and hand over to the live run (section 8). Do not wait in a loop for sign-in.

## 7. `scripts/checks/S1.sh` (exact contents)

```bash
#!/usr/bin/env bash
# Step S1 checks: cloud engine and runners. Run by scripts/verify.sh S1 after ruff and pytest.
# Offline only: fake runner, synthetic audio, made-up text. The real cloud run is recorded by hand
# in plans/S1/verification.md.
set -euo pipefail
cd "$(dirname "$0")/../.."
fail() { echo "FAIL: $*"; exit 1; }

# 1. Owned files exist.
for f in pyproject.toml uv.lock \
  karaoke/__init__.py karaoke/cli.py karaoke/library.py \
  karaoke/lyrics/__init__.py karaoke/lyrics/normalize.py \
  karaoke/engine/__init__.py karaoke/engine/pins.py karaoke/engine/bundle.py karaoke/engine/romanize.py \
  karaoke/engine/align_core.py karaoke/engine/align.py karaoke/engine/separate.py \
  karaoke/engine/transcribe.py karaoke/engine/doctor.py karaoke/engine/main.py \
  karaoke/engine/colab_bootstrap.py \
  karaoke/runners/__init__.py karaoke/runners/base.py karaoke/runners/job.py karaoke/runners/fake.py \
  karaoke/runners/colab.py karaoke/runners/notebook.py karaoke/runners/local.py \
  notebooks/karaoke_job.ipynb; do
  [ -f "$f" ] || fail "missing $f"
done

# 2. Project Python is 3.12+, and no ML package is installed on this Mac.
uv run python - <<'PY' || fail "python version or local ML packages"
import importlib.util
import sys
assert sys.version_info >= (3, 12), sys.version
found = [m for m in ("torch", "torchaudio", "demucs", "whisper", "librosa") if importlib.util.find_spec(m)]
assert not found, f"ML packages installed locally: {found}"
PY

# 3. ML libraries only in the `ml` extra; the cloud job carries the same pins.
uv run python - <<'PY' || fail "dependency split"
import re
import tomllib
from karaoke.engine import pins
proj = tomllib.load(open("pyproject.toml", "rb"))["project"]
def names(specs):
    return {re.split(r"[<>=!~\[; ]", s, maxsplit=1)[0].lower() for s in specs}
ml_names = {"torch", "torchaudio", "demucs", "openai-whisper", "librosa"}
base = names(proj["dependencies"])
assert not (base & ml_names), f"ML in base dependencies: {base & ml_names}"
ml = proj["optional-dependencies"]["ml"]
assert ml_names <= names(ml), f"ml extra lacks {ml_names - names(ml)}"
assert "torchaudio==2.11.1" in ml and "demucs==4.1.0" in ml, ml
assert sorted(pins.CLOUD_REQUIREMENTS) == sorted(ml), "engine pins differ from the ml extra"
PY

# 4. Importing the base package loads no ML module.
uv run python - <<'PY' || fail "base import pulls ML modules"
import importlib
import pkgutil
import sys
import karaoke
mods = [m.name for m in pkgutil.walk_packages(karaoke.__path__, "karaoke.")
        if m.name.split(".")[1] in {"cli", "library", "lyrics", "runners", "engine"}]
for m in mods:
    importlib.import_module(m)
bad = sorted(m for m in sys.modules if m.split(".")[0] in {"torch", "torchaudio", "demucs", "whisper", "librosa"})
assert not bad, bad
assert len(mods) >= 20, mods
PY

# 5. End to end with the fake runner, in a throwaway home.
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export KARAOKE_HOME="$tmp"
uv run python - "$tmp" <<'PY' || fail "fixture"
import pathlib
import sys
import numpy as np
import soundfile as sf
d = pathlib.Path(sys.argv[1])
# Made-up text. BOM; line 1 uses Arabic yeh U+064A; an empty line; line 2 has a ZWNJ word.
text = ("﻿سلام دنيا\n\n"
        "می‌خوام بخونم امشب\n")
(d / "lyrics.txt").write_text(text, encoding="utf-8")
t = np.arange(4 * 44100) / 44100
sf.write(d / "song.wav", 0.2 * np.sin(2 * np.pi * 440 * t), 44100)
PY
uv run python -m karaoke.cli make "$tmp/song.wav" "$tmp/lyrics.txt" --lang fa --runner fake --title "S1 check" \
  || fail "make with the fake runner"
uv run python - "$tmp" <<'PY' || fail "fake make output"
import pathlib
import sys
import soundfile as sf
from karaoke import library
home = pathlib.Path(sys.argv[1])
projects = sorted(home.glob("songs/*/project.json"))
assert len(projects) == 1, projects
p = library.read(projects[0])
assert library.validate(p) == [], library.validate(p)
assert p["status"] == "ready" and p["language"] == "fa" and p["reviewed"] is False, p["status"]
words = [w["text"] for line in p["lines"] for w in line["words"]]
expected = ["سلام", "دنیا",
            "می‌خوام", "بخونم",
            "امشب"]
assert words == expected, words
assert [len(line["words"]) for line in p["lines"]] == [2, 3], p["lines"]
times = [(w["start"], w["end"]) for line in p["lines"] for w in line["words"]]
assert all(0 <= s <= e for s, e in times), times
assert all(times[i][1] <= times[i + 1][0] for i in range(len(times) - 1)), times
assert times[-1][1] > times[0][0], times
for stem in ("vocals.flac", "instrumental.flac"):
    info = sf.info(projects[0].parent / stem)
    assert info.format == "FLAC" and info.duration >= times[-1][1], (stem, info)
PY

# 6. A failed job keeps its folder and can be rerun.
if KARAOKE_FAKE_FAIL=align uv run python -m karaoke.cli make "$tmp/song.wav" "$tmp/lyrics.txt" \
     --lang fa --runner fake --title "S1 fail"; then
  fail "make must fail when the fake runner fails"
fi
job="$(uv run python - "$tmp" <<'PY'
import json
import pathlib
import sys
from karaoke import library
home = pathlib.Path(sys.argv[1])
failed = [p.parent for p in home.glob("jobs/*/job.json")
          if json.loads(p.read_text(encoding="utf-8"))["state"] == "failed"]
assert len(failed) == 1, failed
state = json.loads((failed[0] / "job.json").read_text(encoding="utf-8"))
assert state["attempts"] == 1 and state["error"], state
assert (failed[0] / "input" / "lyrics.json").is_file() and (failed[0] / "log.txt").is_file()
assert library.read(home / "songs" / state["song_id"] / "project.json")["status"] == "failed"
print(failed[0].name)
PY
)" || fail "failed job folder"
uv run python -m karaoke.cli rerun "$job" --runner fake || fail "rerun"
uv run python - "$tmp" "$job" <<'PY' || fail "rerun result"
import json
import pathlib
import sys
from karaoke import library
home, job = pathlib.Path(sys.argv[1]), sys.argv[2]
state = json.loads((home / "jobs" / job / "job.json").read_text(encoding="utf-8"))
assert state["state"] == "done" and state["attempts"] == 2, state
assert library.read(home / "songs" / state["song_id"] / "project.json")["status"] == "ready"
PY

# 7. Notebook fallback: valid, no stored outputs, runs the shared bootstrap.
uv run python - <<'PY' || fail "notebook"
import json
nb = json.load(open("notebooks/karaoke_job.ipynb", encoding="utf-8"))
assert nb["nbformat"] == 4, nb.get("nbformat")
code = [c for c in nb["cells"] if c["cell_type"] == "code"]
assert code, "no code cells"
assert all(not c.get("outputs") and c.get("execution_count") is None for c in code), "stored outputs"
src = "".join("".join(c["source"]) for c in code)
assert "karaoke.engine.colab_bootstrap" in src, "notebook must run the shared bootstrap"
PY

# 8. Nothing committable is media, song or job data, a bundle, or a credential.
files="$(git ls-files --cached --others --exclude-standard)"
if grep -Ei '\.(mp3|m4a|aac|flac|wav|ogg|opus|webm|mp4|mkv|mov|lrc|zip)$' <<<"$files"; then
  fail "media or bundle would be committed"
fi
if grep -E '^(songs|jobs)/' <<<"$files"; then fail "song or job data would be committed"; fi
if grep -Ei '(client_secret|oauth[-_]config|token\.json|credentials|(^|/)\.env$)' <<<"$files"; then
  fail "credential file would be committed"
fi
git check-ignore -q songs/x/project.json || fail "songs/ is not git-ignored"
git check-ignore -q jobs/x/input/lyrics.json || fail "jobs/ is not git-ignored (see plans/S1/plan.md section 0)"

echo "S1 checks passed"
```

## 8. Live cloud run (needs the user; gate for S1)

The order is cheapest first. Each result goes into `plans/S1/verification.md` with the real output.
Nothing is filled in by estimate.

1. **User.** Open colab.research.google.com once in the browser while signed in to Google. Accept the
   terms if asked.
2. **User, in their own Terminal.** The agent cannot paste the sign-in code. Run
   `cd ~/karaoke-builder && uv run colab new -s karaoke --gpu T4`. Open the printed URL, sign in, and paste
   the code back. If macOS asks for keychain access for `colab`, choose "Always Allow". Report the result.
   If it refuses a T4, that is `BLOCKED:` and the notebook fallback applies (step 7).
3. **Implementer or user.** Run `uv run python -m karaoke.cli doctor --runner colab`. It records the torch,
   torchaudio and CUDA versions, the GPU, `forced_align`/`MMS_FA` present, ffmpeg present, and that
   `MMS_FA.get_dict()` equals `MMS_LABELS`. If anything there is false, STOP and report (T4).
4. **Implementer.** Run `make` with a synthetic tone and made-up text through `--runner colab`. This checks
   upload, exec, download and paths, with no private data. Confirm the remote path mapping here.
5. **User provides** a real Persian song file and its correct lyrics as a UTF-8 text file, one sung line
   per line. Both stay **outside the repo**. Then run
   `uv run python -m karaoke.cli make <audio> <lyrics> --lang fa --runner colab`.
   Record from `metrics.json`, `job.json` and `doctor.json`:
   - seconds per stage and the total wall time;
   - upload and download time;
   - audio length;
   - GPU and versions;
   - the number of flagged lines.
6. **User (human check).**
   - Listen to `songs/<id>/vocals.flac` and `instrumental.flac`, in QuickTime Player or any player that
     shows the current time. That QuickTime opens FLAC is expected but unverified.
   - Use `uv run python -m karaoke.cli show <song_id> --line N` to spot-check five word start times by
     ear, and write down how far off each one is.
   - Do not claim an accuracy figure beyond those five observations (T7).
7. **Fallback** if the CLI path fails: `--runner notebook`, run by the user in the browser, and then
   `import-result`. The S1 gate allows "the user accepts the notebook fallback".
8. Finally, `uv run python -m karaoke.cli stop --runner colab`.

The user's song is uploaded to Google (already known from the master plan). MMS weights are licensed for
non-commercial use only, which is fine for a family evening.

## 9. Who does what

**The implementer can do without the user:**
- everything in sections 4 to 7;
- installing uv and Python 3.12;
- `colab --help`;
- all tests, with the fake runner and the mocked colab;
- the notebook;
- `verify.sh S1`;
- live step 4, once the user has signed in at step 2.

**Needs the user:**
- the yes or no on section 0 (the `jobs/` ignore line and `uv.lock` ownership);
- Google sign-in, and any keychain prompt (steps 1 and 2);
- one real Persian song and its lyrics file, outside the repo;
- the listening check and the five-word spot check;
- accepting the notebook fallback if the CLI cannot get a GPU.

## 10. Risks

| Risk | Mitigation |
|---|---|
| A free account gets no T4 through the CLI (T3). | `doctor` finds this first. Then the notebook runner, then the hand tapping planned in S4. No silent CPU fallback; a Colab CPU runtime is a user decision. |
| `colab exec` cuts off a quiet job (30 s idle default). | The bootstrap prints a heartbeat every 20 s, and `--timeout 600` is passed. |
| The upload or download size limit of the Contents API is unknown (one base64 request each way). Stems are an estimated 25 to 30 MB each, unmeasured. | Measured in live step 4/5. If it fails, split the result zip into parts in the bootstrap and runner. That stays inside owned paths. |
| Colab's torch is older than 2.11, so pip upgrades torch (a large download, time unknown). Or newer torch builds might not support the T4 (sm_75); unverified. | The bootstrap logs versions. `doctor` runs first. Prefer Colab's own torch when it is 2.11 or newer. |
| Colab's Python is older than 3.12. | Engine code is held to 3.10 syntax by `test_bundle.py`. |
| ffmpeg is missing on Colab (A12). | `doctor` checks. The fallback is `apt-get install -y ffmpeg` in the bootstrap, which runs only if ffmpeg is missing. |
| Whole-song emission runs out of GPU memory. | Emissions are computed in chunks of 30 s or less (section 3). |
| uroman romanizes Persian poorly, or MMS times on singing are poor (T7). | Low scores flag lines. S4 is the timing editor. Brief fallback: a Persian wav2vec2 model, after S1. `LOW_SCORE` is not tuned yet. |
| Model downloads in each new session (MMS, htdemucs_ft, Whisper large-v3) are slow. Time is unknown. | The `setup` and stage seconds in `metrics.json` show it. Warm-up is S3. |
| `colab status` exit-code semantics are unknown. | Mocked tests cover both branches. Confirmed in live step 4, with any fix kept inside `colab.py`. |
| Disk (9.4 GB free). | No ML locally. Stems are moved, not copied. The job's source copy and zips are deleted after success. Song folders are an estimated 60 to 80 MB each, unmeasured. |
| `uv lock` has trouble resolving the `ml` extra for macOS. Nothing gets installed, but the lock must resolve. | If it fails, the implementer reports it. Do not drop the extra; a fix through `tool.uv.environments` needs approval. |
| The lyrics leak into git through job folders. | Section 0, item 1, and check 8 in `S1.sh`. |

## 11. Acceptance mapping

| Criterion | Evidence |
|---|---|
| A word with ZWNJ stays one word, and ي/ك are converted. | `test_normalize.py`; `S1.sh` check 5 (BOM, U+064A and ZWNJ through the CLI). |
| The fake runner gives a valid `project.json` with one timing per lyric word, in order. | `test_fake_runner.py`; `S1.sh` check 5. |
| A failed job keeps its folder and can be rerun. | `test_fake_runner.py`, `test_colab_runner.py`; `S1.sh` check 6. |
| Importing the base package does not import torch. | `test_no_torch.py` (import blocker); `S1.sh` checks 2 and 4. |
| A real cloud run gives both stems and timings, with duration recorded. | Live steps 3 to 6 in `plans/S1/verification.md`, with real `metrics.json`/`doctor.json` output. Or the user accepts the notebook fallback. |

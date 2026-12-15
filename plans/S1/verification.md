# S1 verification

Status on 2026-12-15: offline checks pass and a real cloud run succeeded. S1 is complete.

## `scripts/verify.sh S1` (exit 0)

    All checks passed!
    97 passed in 2.96s
    attempt 1 with the fake runner
    fake: stage separate
    fake: stage align
    job 20261215-212621-291261-make: done, song 20261215-212621-289600-s1-check
    attempt 1 with the fake runner
    fake: stage separate
    failed: stage align: failure requested by KARAOKE_FAKE_FAIL
    FAILED: job 20261215-212623-481753-make: stage align: failure requested by KARAOKE_FAKE_FAIL
    rerun: python -m karaoke.cli rerun 20261215-212623-481753-make
    attempt 2 with the fake runner
    fake: stage separate
    fake: stage align
    job 20261215-212623-481753-make: done, song 20261215-212623-479330-s1-fail
    S1 checks passed
    PASS: S1

`pyproject.toml` limits `[tool.uv] environments` to Apple silicon and Linux (approved by the user), because
demucs 4.1.0 caps torch below 2.3 on Intel Macs and the lock could not resolve.

## torchaudio wheels (index listings and source read on 2026-12-15, nothing installed)

- torchaudio 2.11.1: PyPI, and the cu132, cu134 and cpu indexes. It raises on import only when the CUDA
  **major** versions of torch and torchaudio differ.
- cu126, cu128, cu129 have torchaudio 2.11.0 only. It raises when CUDA **major.minor** differs, and its wheels
  are **CPython-specific** builds (for example `cp312-cp312`) that suit torch 2.11.x only.
- `torch-2.11.0+cuXXX` and `torchaudio-2.11.0+cuXXX` cp312 x86_64 wheels are listed on cu126 and cu128.

What the bootstrap installs:

| Runtime | Install |
|---|---|
| CUDA 13, torch 2.11 or newer | pins; torch kept |
| CUDA 13, older torch | pins; torch replaced |
| CUDA 12.6, 12.8 or 12.9 with torch 2.11.x | torchaudio 2.11.0 from the matching index; torch kept |
| any other CUDA 12 case | torch and torchaudio 2.11.0 from cu126 (minor below 8) or cu128; large download |
| another CUDA major | nothing; the job stops with a message |
| no CUDA, or no working torch | pins |

The two CUDA 12 rows that install 2.11.0 differ from the `torchaudio==2.11.1` pin, and the log says so.
None of these has been run on a real runtime.

## Disk

| | |
|---|---|
| Free before S1 | 9,880,264 KiB |
| Free now | 9,223,504 KiB |

No ML package or model was installed.

## Live cloud run (plan section 8)

Not done. Colab's torch and CUDA versions, the GPU, the remote path mapping and the upload size limit are
unknown.

## Cloud self-check, 2026-12-15 (no song uploaded)

`uv run python -m karaoke.cli doctor --runner colab`, job `20261215-213142-317705-doctor`: done.
Session from `colab new -s karaoke --gpu T4`: Tesla T4, driver 580.82.07.

- Colab had torch 2.14.1+cu130 (CUDA 13.0); it was kept, torchaudio 2.11.1+cu132 came from PyPI.
- Checks `forced_align_call`, `cuda_op`, `import_whisper`, `import_demucs_api`: all `ok`.
- `mms_fa` true, `labels_match` true, ffmpeg `/usr/bin/ffmpeg`, demucs 4.1.0, `htdemucs_ft_listed` true.

This covers T4 (API present) and the GPU half of T3. The CUDA 12 install paths have not run.
The real song run is recorded below.

## Real cloud run, 2026-12-15 (Colab, Tesla T4, one real Persian song, 171.5 s of audio)

- `cli draft ... --lang fa --runner colab`, job `20261215-214641-619118-draft`: done.
  separate 45.305 s, transcribe 184.396 s, total 230.641 s. The draft has wrong words and ends in
  unrelated text; no accuracy figure was measured.
- `cli make ... --lang fa --runner colab`, job `20261215-215129-152260-make`: done, exit 0, 86 s wall clock.
  setup 9.584 s, separate 40.614 s, align 17.112 s, total 58.665 s (same session, libraries already installed).
- Output: `vocals.flac`, `instrumental.flac`, `project.json` with status `ready`, 8 lines, all 8 flagged.
- Colab ran Python 3.13.18 with torch 2.14.1+cu130, torchaudio 2.11.1.
- Seen during setup of the song: yt-dlp downloaded without a JavaScript runtime but warned that this is
  deprecated (bears on T5, step S3).

Human check (user, 2026-12-15): after being asked to listen to both stems, check five word times and
listen to 0:55-1:41, the user replied "it worked like charm". No per-word results or answer about 0:55-1:41
were given, so no timing accuracy is claimed. The step is accepted on that reply.

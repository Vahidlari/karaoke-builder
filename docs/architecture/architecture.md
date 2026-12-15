# Architecture — Karaoke Builder

**Status:** Approved 2026-12-15. Nothing here has been run yet; external tool behaviour is `unverified`.

## Components
    Mac                                              Cloud (Colab T4)
    Karaoke.command ─► server (FastAPI)              engine job
      library · lyrics · download · job queue  ─►     separate → align → refine
      web: host UI, TV player, editor, phone   ◄─     vocals, instrumental, timings
    TV = browser full screen over HDMI;  phones = same server over Wi-Fi

## Module layout
    karaoke/
      server/     routes, job queue, live state for phones
      web/        plain HTML, CSS, JS (no build step, no node)
      library.py  project.json read/write
      lyrics/     lrclib lookup, normalize, tokenize
      download.py yt-dlp
      runners/    base, colab, notebook, local, fake
      engine/     separation, transcribe, align, refine (needs the `ml` extra)
    tests/

## Data
    songs/<id>/  project.json  source.<ext>  vocals.flac  instrumental.flac
    jobs/<id>/   job.json (state)  input/  output/  log.txt

`project.json`:
    {"schema_version": 1, "title": "", "artist": "", "language": "fa|de|en",
     "status": "needs_lyrics|queued|processing|ready|failed", "reviewed": false,
     "lines": [{"text": "", "start": 0.0, "end": 0.0, "flagged": false,
                "words": [{"text": "", "start": 0.0, "end": 0.0, "score": 0.0}]}]}

## Decisions
- **A1** Local web app. Rejected: PySide6 (larger, custom drawing, still needs a server for phones).
- **A2** Start by double-clicking `Karaoke.command`. Rejected: typed command; packaged .app.
- **A3** Python 3.12 managed by uv; ML libraries only in the `ml` extra, never installed on this Mac.
- **A4** One `Runner` interface (job bundle in, result bundle out): `colab` (CLI), `notebook` (manual upload),
  `local` (stronger machines, untested), `fake` (development without cloud). Engine code travels with the job.
  Rejected: hosting the app in the cloud (sessions are temporary).
- **A5** One job at a time. The Colab session stays up between songs and stops when idle; a "Warm up" button
  prepares it before the evening.
- **A6** Jobs are folders with a state file, so a restart or a lost session resumes or retries.
- **A7** Stems are FLAC. Rejected: AAC (encoder delay can shift timing).
- **A8** `htdemucs_ft` for separation. Alignment: MMS forced aligner on romanized text, a whole-song pass for
  line windows (or LRCLIB line times when present), then per line. Low scores set `flagged`.
  MMS weights are non-commercial. `torch`/`torchaudio` versions are pinned in the job.
- **A9** Transcription draft uses Whisper in the same cloud session. Rejected: a hosted speech API (extra key
  and another service receiving audio).
- **A10** Player mixes both stems with Web Audio from one start time. The editor uses an audio element so
  0.75x keeps the pitch. Words are separate spans filled by a CSS gradient, right to left for Persian.
- **A11** The server listens on the network, but everything except the phone page answers only to the Mac
  itself. The phone page is read-only, gets no audio, and needs the token in the QR code.
- **A12** No ffmpeg on the Mac: the download is kept in its original format; conversion happens in the cloud.
- **A13** Automated tests use synthetic audio and text. The user checks sound, timing and looks by hand.

## Risks
| Risk | Fallback |
|---|---|
| Colab CLI sign-in fails or no free GPU | `notebook` runner; hand tapping over the original |
| yt-dlp breaks or needs a JavaScript runtime | install the runtime, or drop in a file |
| Persian word timing poor | timing editor; try a Persian wav2vec2 model |
| Phones cannot reach the Mac (firewall, network) | TV only |

## Build order
1. Colab runner and engine: song + lyrics → stems and word timings (riskiest, first).
2. Library, player with highlighting and voice slider.
3. Add-song flow: YouTube, lyrics lookup, job status.
4. Timing editor.
5. Timing refinement, countdown.
6. Phones.

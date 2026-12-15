# Karaoke Builder — Master Plan

## Context
The brief (`initial-description.md`) describes an app that turns a song (often Persian) into a karaoke video:
instrumental audio plus word-by-word highlighted lyrics, built semi-automatically with a manual timing editor.
The repo is empty apart from that file.

Constraints gathered while planning:
- **Deadline:** songs must be produced for Christmas Eve, 2026-12-24 (9 days from 2026-12-15).
- **This Mac:** M1, 8 GB RAM, 9.4 GB free disk that cannot be increased. No ffmpeg, node or uv; Python 3.9.6.
- **No paid cloud.** A free cloud is needed, and the app must run either locally or on a cloud.
- **Workflow:** two role-play conversations (PM↔UX designer, PM↔software architect), then a derived plan,
  then steps built in loops, modelled on synaptix_core `plan-issue` and `.tmp/issue*`.
- **Chosen:** you approve each step plan; artifacts are committed to the repo.

## Your two questions

### Free cloud
The Mac stays a light client (UI, timing editor, video render). Heavy models run on a free Google Colab T4.

| Option | Role |
|---|---|
| **Colab CLI** (`colab new --gpu T4`, `upload`, `exec`, `download`, `stop`) | First choice, fully automatic. Needs Python ≥3.12 (installed via uv) and Google sign-in. |
| **Colab notebook in the browser** | Fallback that needs no setup: upload a job zip, "Run all", download the result zip. |
| **Kaggle** (about 30 GPU hours/week reported, phone verification) | Second fallback if Colab refuses a GPU. |

Not verified: that a free account gets a T4 through the CLI, and how the CLI's OAuth setup works. Free GPU access
is not guaranteed. Spike S0 settles this first. Only batch jobs run in the cloud; the app UI is not hosted there.
Your songs are uploaded to Google.

### Can an LLM API replace the models?
Only partly.

| Stage | LLM / hosted API? |
|---|---|
| Removing vocals | No. LLM APIs do not do this; it stays Demucs on the GPU. |
| Drafting lyrics when you have none | Yes: a speech API (Gemini Transcribe, or Whisper on Groq) on free tiers. Draft only, you correct it. Free-tier Gemini audio may be used by Google to improve its products. |
| Word timing | Not reliably from a general LLM. A dedicated alignment API (ElevenLabs) exists; Persian support, free quota and accuracy on singing are unconfirmed. S0 may test it if local-model alignment disappoints. |
| Cleaning pasted lyrics | Unnecessary; deterministic rules are enough. |

So: Demucs and forced alignment on Colab; APIs are optional plug-ins, not dependencies.

### Footprint on this Mac (estimate, to be measured in S0)
Under 1 GB for tools (uv, Python 3.12, a web server, Colab CLI, a static ffmpeg with libass). **No PyTorch and
no models on the Mac.** Stems kept compressed, so about 100–200 MB per song including video. A "local" compute
backend exists in the design for stronger machines but cannot be tested here.

## Phases

```
P0 setup → P1 design talk → S0 spikes → P2 architecture talk → P3 derive plan → S1…S6 build loops
```
Spikes come before the architecture talk so it rests on measurements.

### P0 — Bootstrap the agent workflow
Create:
- `CLAUDE.md`: short project rules (no media in git, no fabricated results, Mac stays light, deadline).
- `.gitignore`: audio, video, stems, `songs/`, credentials.
- `.claude/skills/design-session/`, `arch-session/`, `derive-plan/`, `build-step/` (user-invoked only).
- `.claude/agents/planner.md` (opus, high effort), `implementer.md` (sonnet),
  `verifier.md` (opus, fresh context, no edit tools).
- `scripts/verify.sh <step>`, `scripts/check-plan.sh` (same idea as synaptix `check-artifacts.sh`).
- A Stop hook (`scripts/gate.py`, registered in `.claude/settings.json`): while `plans/ACTIVE` names a step,
  the agent cannot finish until that step's checks pass. It respects `stop_hook_active`, and lets the agent
  stop with a `BLOCKED:` report after the retry limit.

### P1 — Conversation: you (PM) ↔ Claude (UI/UX designer)
Interactive, in the main session; one topic at a time, with text wireframes and pushback.
Topics: the Christmas use case and who sings; screens and flow; lyrics entry; the timing editor (tap-to-time,
drag, nudge); how Persian RTL highlighting looks; countdown and title cards; waiting for cloud jobs and failures;
what is in and out for 12-24.
Output: `docs/design/ux-spec.md` with numbered decisions. **Gate: you approve it.**

### S0 — Feasibility spikes (time-boxed, throwaway code in `spikes/`)
Needs from you: a Google account, and 1–2 test songs with correct lyrics.
1. Colab: free T4 through the CLI; notebook fallback.
2. Separation: `htdemucs_ft` time and quality on one song.
3. Alignment: Persian word timing per line on the isolated vocal. Check the `torchaudio` version issue:
   `forced_align`/`MMS_FA` were announced for removal in 2.9 and reportedly partly restored later.
   MMS weights are non-commercial licensed.
4. Render: ffmpeg on the Mac with libass; Persian shaping, ZWNJ, and right-to-left `\kf` wipe direction.
5. Disk used on the Mac.

Output: `docs/spikes/go-no-go.md` with measured results. A failed item is a STOP and a discussion.

### P2 — Conversation: you (PM) ↔ Claude (software architect)
Topics, with my starting recommendation:

| Topic | Starting recommendation |
|---|---|
| UI | Local web app (Python server + your browser) instead of PySide6 or Tauri: far smaller on disk and quicker to build. |
| Compute | One `Runner` interface: `colab`, `notebook`, `local`. Same engine code; a job is a bundle in, a bundle out. |
| Data | One `project.json` per song, as in the brief, with a schema version. |
| Dependencies | Light client install; ML libraries only in the `ml` extra. |
| Plug-ins | Interfaces for separator, aligner, transcriber, renderer. |
| Failure | Resumable jobs; tap-to-time works even if alignment fails completely. |

Output: `docs/architecture/architecture.md` plus short decision records. **Gate: you approve it.**

### P3 — Derive the implementation plan
`/derive-plan` writes `docs/plan/implementation-plan.md`, carrying over the synaptix shape:
- Two progress lines at the top; deadline and cut order.
- **Traced facts** (`T#`, from spikes) and **locked decisions** (`D#`, from both talks, with rejected option).
- Step matrix: dependencies, owned files, which steps may run in parallel, gate to the next step as a check
  on disk (disk wins over progress lines).
- Per step: goal, in/out of scope, mandatory reading, tasks, acceptance criteria that fail if the behaviour
  is reverted, verification commands, what you check by ear or eye.

`scripts/check-plan.sh` must pass. **Gate: you approve the plan.**

## Build steps (preliminary; P3 finalises)

| Step | Delivers | Done when | Target |
|---|---|---|---|
| S1 Walking skeleton | `project.json`, CLI, Colab runner: song + pasted lyrics → MP4 | You play a first karaoke video | 12-18 |
| S2 Lyrics + alignment | Persian normalization, per-line alignment | Median word-start error measured against one hand-tapped song | 12-19 |
| S3 Timing editor | Waveform, tap-to-time, drag, ±10 ms nudge, shift all, 0.75× | You can fix a song without touching files | 12-20 |
| S4 App flow | Import, lyrics, job status, render, in one UI | A new song end to end from the browser | 12-21 |
| S5 Refinement | Onset snap, sustained notes, gap countdown | Error improves against the S2 baseline | 12-21 |
| — | **Feature freeze; you produce your songs** | | 12-22 – 12-23 |
| S6 After Christmas | Lyrics draft by API, custom RTL renderer, lead/back vocals, local backend, packaging | | later |

Cut order if behind: S6, then S5, then S4 (the CLI plus editor is enough to make songs).
P0–P3 need to finish by about 12-16 to hold these dates.

## The build loop (`/build-step S3`)

```
entry check on disk → planner writes plans/S3/plan.md → YOU APPROVE
  → implementer builds (tests first where testable)
  → scripts/verify.sh S3 → verifier reviews diff against acceptance criteria
  → fix and repeat (max 3 rounds, then BLOCKED with a report)
  → your ear/eye check → verification.md, progress lines, local commit
```
- Several ids (`/build-step S2 S3`): waves in order, parallel only when owned files do not overlap, each
  parallel implementer in its own git worktree, a fresh approval per wave.
- The verifier never edits; the orchestrator runs the checks itself instead of trusting a worker's report.
- An unreachable cloud or missing input is `BLOCKED:` with what you need to do, never an invented result.
- Local commits on a step branch are part of this plan; pushing is not, unless you ask.

Changes from the synaptix style: one reusable skill instead of a prompt file per issue; typed subagents with
model and effort set in their definitions; a hook enforces the checks instead of prose; worktrees isolate
parallel work. Agent teams (experimental) and dynamic workflows (no mid-run approval) are not used.

## Repo layout
```
karaoke/  engine (decode, separation, lyrics, align, render, project), runners, web UI
docs/     design, architecture, spikes, plan
plans/    <step>/plan.md, verification.md
.claude/  skills, agents, settings
scripts/  verify.sh, check-plan.sh, gate.py
tests/    synthetic audio and text fixtures (no copyrighted songs)
```

## Verification
- **Workflow:** `check-plan.sh` passes; a deliberately failing check makes the Stop hook hold the agent.
- **Per step:** `scripts/verify.sh <step>` (ruff, pytest, step smoke test) plus the verifier's verdict.
- **End to end:** import a Persian song with lyrics → Colab job → fix timing in the editor → MP4 with
  instrumental and highlighted lyrics, watched by you. Record processing time, timing error and Mac disk use.

## First action after approval
P0, then start the design conversation in the same session.

## Amendments from the design conversation
- **No S0 feasibility spikes** (user decision): the user tests by hand. S1 must exercise the free Colab GPU and
  Persian word timing first. Where this plan cites S0 or spike results, treat those facts as unverified.
- No MP4/ASS rendering (UX11). The browser player renders lyrics, so S0 tests browser RTL word highlighting
  instead of ffmpeg + libass, and S1 ends with a song playing in the app.
- Input adds YouTube links (yt-dlp) and lyrics lookup (LRCLIB).
- Phones following the lyrics is a new last step, first to be cut.

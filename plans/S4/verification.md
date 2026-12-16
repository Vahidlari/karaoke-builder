# S4 verification: timing editor

Automated checks and a headless smoke check, 2026-12-15/16. The human check (plan section 8) is not done.

## verify.sh S4 (exit 0), last lines

```
All checks passed!
318 passed, 1 warning in 4.75s
client 192.168.2.100: refused on 6 editor paths and on save
S4 server checks passed
S4 checks passed
PASS: S4
```

## verify.sh S2 (exit 0, run on this branch), result lines

```
All checks passed!
318 passed, 1 warning in 4.26s
S2 server checks passed
S2 checks passed
PASS: S2
```

The warning is Starlette's deprecation notice for `httpx` in `TestClient`.

## Disk

- `df -k /` available: 13866348 KiB before the work, 18603416 KiB after (other work ran on the Mac in between).
- `du -sh karaoke/web`: 92K.
- No dependency added; `pyproject.toml` and `uv.lock` unchanged.

## Smoke check in headless Chrome

Server on port 8791, throwaway `KARAOKE_HOME`, made-up text, synthetic audio. One fake song with stems (the
voice stem replaced by tone bursts) and one failed song with only `source.m4a`. Chrome ran with
`--disable-audio-output`: without it the audio clock did not advance in headless mode at all (also for a
plain `AudioContext` with no editor code).

Seen:
- List: "Not fixed yet" and "Processing failed: time it by hand", both with "Fix timing".
- Waveform drawn for both songs, also from the `.m4a` source. `audio.duration` known (12 s, 12.05 s).
- With stems: snapping on. Without stems: snapping off and disabled, no word blocks before timing.
- `?` opens the help, Esc closes it, `H` opens and closes it. `S` sets the rate to 0.75 and back.
- "Tap the whole song" with Space (hold on the last word of each line), then Save, on both songs:
  "Saved. The song is marked fixed.", `reviewed: true`, status `ready` on disk; `project.auto.json` written.
- `+` then `U`, a mouse drag then `U`: changed and restored. `T` then Esc: nothing changed.
- `Enter` plays the line and stops at its end plus 0.5 s.
- Leaving the page with unsaved changes raises the warning.
- Console errors: only `404` for `/favicon.ico`.

Not covered: hearing anything (pitch at 0.75x, timing of taps against the sound), a real song, a real
keyboard or Persian layout, dragging a word edge, clicking the waveform, playback in the TV player (its page
was only opened), Safari or other browsers. No timing quality is claimed.

## Deviations from the plan

1. `onsets`: only the first frame of a rise counts. With the formula as written, one rise still passes for
   up to 5 frames and could report a second onset just after 0.1 s (found by the case "two rises within
   0.1 s give one onset").
2. `nudge` and `drag`: on times that already overlap, a word never jumps against the direction of the edit.
   On problem-free times the clamps are those of the plan.
3. Small key details: with the help open only `?`/`H`/Esc act; Enter on a focused button or link does what
   that control does; `S` also works while tapping.

## Noted for the human check

- `T` on a line that has no times yet starts playback at 0 (`tapFrom` as planned).
- Undo leaves the page marked unsaved, even when the times are back to the saved ones.

## Orchestrator run and review

On the merged branch `w3-integration`: `bash scripts/verify.sh S4` gives ruff clean, `468 passed, 1 warning`,
`client 192.168.2.100: refused on 6 editor paths and on save`, `PASS: S4` (the owned-paths check is skipped off
the S4 branch; the reviewer checked it by hand). `verify.sh S2` and `S3` also pass there.

Independent review: PASS, all four acceptance criteria met. Open, not fixed:

- Low: the editor's save does not take the job queue's lock. "Looks right" and Save on the same song within
  milliseconds could lose the confirmed lyrics. Found by reading the code, not reproduced.
- Low: a second Save before the first answers shows "The song changed since this page was loaded".

## Human check (user)

Not done.

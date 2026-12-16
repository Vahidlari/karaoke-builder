# S8: countdown before a line, and mouse scrolling in Fix timing

## Context
Singers do not know when to come back in after a pause, and moving along the timeline in Fix timing is
tedious. The countdown was part of S5; it is taken out of S5 into this step so it does not wait for timing
refinement. S7 (previous step) is finished and committed; this builds on it.

## What you get

**Countdown on the TV**
- A large ring above the upcoming line. It drains smoothly over the last 3 seconds, with 3, 2, 1 inside;
  each number gives a short pulse (no pulse if the Mac is set to reduce motion).
- Automatic before every line that follows a pause of 5 seconds or more, including the intro.
- Works on existing songs as they are. **No copies, and no song files change.**
- Follows the lyrics delay setting, pause and seek.

**Fix timing**
- A button for the selected line cycles **Countdown: auto → on → off**. Undo and Save work as usual.
- Lines that will get a countdown show a "3·2·1" mark in the list.
- "On" with a pause shorter than 3 s counts only what fits; with no pause nothing shows, and the page says so.
- Saving an on/off choice marks the song "fixed", like any other save.

**Scrolling the timeline**
- Mouse wheel or trackpad swipe over the waveform moves left and right.
- Dragging an empty part of the waveform pans it. A plain click still sets the play position.
- After scrolling, the view stops following playback until you press play, click the waveform or select a line.

## Changes
- **Data:** an optional `countdown` (true or false; absent means automatic) on each line.
  - `karaoke/library.py`: `validate` accepts it, `replace_lines` keeps it.
  - `karaoke/server/routes_editor.py` and `routes_player.py`: send it; the save route stores it.
- **`karaoke/web/player_core.js`:** `countdown(lines, t)` returns the number and remaining fraction, or
  nothing. **`player.js`, `player.html`, `player.css`:** draw the ring in `draw()`, in a space that is always
  reserved so the lyrics do not jump.
- **`karaoke/web/editor_core.js`:** keep `countdown` through `copy`, `setLineText` and `toSave`; add
  `hasCountdown`, `cycleCountdown` and `scrollView`. A test checks that editor and player agree on which
  lines get one.
- **`karaoke/web/editor.js`, `editor.html`:** the button, the mark, wheel and drag panning, help text.
- **Process files:** `docs/plan/implementation-plan.md` (add S8, remove countdown from S5),
  `docs/design/ux-spec.md`, `plans/S8/plan.md`, `scripts/checks/S8.sh`.
- **`.gitignore`:** add `songs copy*/` and `goftibia.txt`. Both hold lyrics or audio and are currently not
  ignored, so they could be committed by accident. The files themselves are not touched.

Branch `s8-countdown-scroll` from `s7-lyrics-editing`; local commits only.

## Verification
- JavaScript cases: countdown for a long pause and not a short one; intro; on and off override; short and
  zero pause; the number sequence; scrolling stops at both ends of the song.
- Route and library tests: the choice is saved, sent to the player and kept after editing words; a non-boolean
  is refused; songs without the field still load.
- `scripts/verify.sh S8` (ruff, all tests, step checks, including the S7 checks).
- Headless Chrome with a made-up song: ring appears and disappears at the right times, button cycles, wheel
  and drag move the timeline. Screenshots checked for layout.
- **Your check:** play one song on the TV and judge the size and timing of the ring; try wheel and drag with
  your own mouse.

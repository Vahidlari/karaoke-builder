# S7: edit lyrics and line timing on the Fix timing page

## Context
Once a song is fixed by hand its words are locked: the lyrics check refuses a reviewed song, and running it
again would discard the timing. Line length also cannot be changed in one action. S7 adds this to the Fix
timing page, keeping existing timing, with no Colab and no reprocessing. Feature freeze is 12-21, so S7
goes **before S5 and S6** (both cuttable).

## What you get
| Action | Behaviour |
|---|---|
| Edit words | Text field on the selected line. Unchanged words keep their times. Changed words share the time of the words they replace. Line is marked "looks wrong". |
| Add line before / after | Type the words. They get a temporary slot in the gap; with no gap, they borrow from the neighbouring word. Then tap with **T**. |
| Delete line | Removes it. Undo restores it. The last line cannot be deleted. |
| Line length | A line bar above the word blocks, with handles. Words stretch in proportion; it stops at the neighbouring lines. |
| Duplicate | Selected line, or a range (Shift-click the last line), placed at the play position with its word timing. |
| Visible handles | Drawn on word and line blocks, wider grab area (6 → 10 px). |

Tapping **one** line again, and Duplicate, shorten neighbouring words that overlap. If a word would be left
shorter than 0.05 s, nothing changes and a message says which line to move. "Tap the whole song" is unchanged.

Not in S7: shift from here on, split, merge.

## Changes

**`karaoke/web/editor_core.js`** (pure functions, tested in JavaScriptCore)
- New: `setLineText`, `insertLine`, `removeLine`, `resizeLine`, `duplicateLines`, and a shared `fit`
  helper that trims neighbours.
- Reuse `copy`, `neighbours`, `clamp`, `createHistory`, `problems`. Every edit also updates `line.text`.
- `createTapper`: apply `fit` only when one line is tapped (`first === last`).

**`karaoke/web/editor.js`, `editor.html`, `editor.css`**
- Buttons for the selected line; inline `dir="auto"` input for edit and add (Enter saves, Esc cancels).
- `onKeyDown`/`onKeyUp` ignore keys typed in that input, so Space and letters do not trigger shortcuts.
- Line bar in `renderStrip`, reusing the `startDrag`/`endDrag` flow and `apply()` so Undo works.
- Help text updated.

**`karaoke/server/routes_editor.py`, `karaoke/library.py`**
- `PUT /api/editor/songs/{id}` accepts changed words and line count. It replaces the "words differ" check
  (`_matches`) with: at least one line, each line has words, each word is one token after
  `normalize_text` (`karaoke/lyrics/normalize.py`).
- New `library.replace_lines`: builds lines, computes line start/end, keeps scores of unchanged words
  (0.0 for new ones). `update_timings` stays for the job runner.
- Unchanged: origin check, version check, `timing_problems`, `project.auto.json`.
- Before a save that changes words, copy the old file to `project.previous.json`.
- The response returns the normalized words so the page shows what was stored.

The player needs no change: it reads the same `lines`.

**Process files**
- `docs/design/ux-spec.md`: add these actions to screen 3.
- `docs/plan/implementation-plan.md`: add step S7, its matrix row, target date and cut order.
- `plans/S7/plan.md` (this plan), `scripts/checks/S7.sh` (modelled on `S4.sh`).

## Order of work
On a branch `s7-lyrics-editing` from `w3-integration`, local commits only:
1. Process files.
2. Save route and `replace_lines`, with tests.
3. Core functions, with tests.
4. Page controls.

## Verification
- `tests/js/editor_core_cases.js`: unchanged words keep times; add with and without a gap; delete; resize
  scales and stops at neighbours; duplicate a range; refusal when there is no room; a seeded random mix of
  edits never creates an overlap. Made-up text only.
- `tests/test_routes_editor.py`: changed words and line count save; empty or multi-token words refused;
  stale version still refused; backup written. The tests that expect "words differ" are replaced, because
  that rule is intentionally removed.
- `scripts/verify.sh S7` (ruff, all tests, step checks).
- **Your check:** on a copy of one fixed song, edit a word, add a line and tap it, delete a line, resize a
  line, duplicate a refrain, save, and play it in the player with Persian text.

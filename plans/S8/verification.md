# S8 verification

## scripts/verify.sh S8 (2026-12-16)
All checks passed; 494 tests passed; S2, S4 and S7 checks passed; PASS: S8.

## Headless Chrome, made-up 30 s song, fake runner
- Ring shows 3 and 1 before the intro line and before the line after a long pause; not during the short pause.
- The button cycles auto, on, off and the list marks follow.
- Wheel and sideways swipe scroll; scrolling stops at the start; drag pans without moving the play position;
  a click moves it.
- One of eight runs logged exceptions in the audio start: the browser was slow to resume audio and the test
  script then clicked the still hidden progress bar. Six repeated runs logged no exception.

## Human check
Not done yet.

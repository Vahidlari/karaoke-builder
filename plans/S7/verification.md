# S7 verification

## scripts/verify.sh S7 (2026-12-16)
```
All checks passed!
486 passed, 1 warning in 7.28s
NOTE: on branch s7-lyrics-editing, not s4-timing-editor: the owned-paths check is skipped
S4 server checks passed
S4 checks passed
PASS: S7
```

## Headless Chrome, made-up song, fake runner
Edit words (typed Persian), add line, delete, undo, line bar drag, copy and paste, Shift-click range and
save all worked; the stored lines matched the page. Only console error: missing favicon.

## Differences from the plan
- "Duplicate" is two buttons, Copy and Paste at play position: selecting the source line moves the play
  position to it.
- The S4 test "an overlap with the line before is reported, not fixed" is replaced: one line tapped again
  now shortens its neighbours, as approved.
- No separate verifier agent was run.

## Human check
Not done yet.

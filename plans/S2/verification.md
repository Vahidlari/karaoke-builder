# S2 verification

## Automated (2026-12-15, branch s2-tv-player, not committed)

`bash scripts/verify.sh S2`, exit 0:

```
All checks passed!
216 passed, 1 warning in 6.80s
attempt 1 with the fake runner
fake: stage separate
fake: stage align
attempt 1 with the fake runner
fake: stage separate
fake: stage align
client 192.168.2.100: refused on 8 paths
S2 server checks passed
S2 checks passed
PASS: S2
```

- 119 of the tests are S2's; 51 of those are in `tests/test_player_js.py`. The warning is Starlette's
  `httpx2` deprecation notice.
- `df -k /`, available KiB: 10247544 before the code was written, 10261180 after.
- `du -sh karaoke/web`: 40K.

## Smoke check through the launcher, real library

`KARAOKE_NO_BROWSER=1 ./Karaoke.command`, then `GET /api/player/songs` (no lyric text):

| id | language | status | reviewed | playable | label | action |
|---|---|---|---|---|---|---|
| 20261215-214641-610798-az-khoone-javanan | fa | needs_lyrics | false | false | Needs lyrics | null |
| 20261215-215129-144696-az-khoone-javanan | fa | ready | false | true | Not fixed yet | lines |

The server was then stopped (launcher exit 143).

## Headless Chrome (made-up songs, synthetic tone, muted, no window)

Seen: FLAC stems decode; `rtl`; voice 0 on load and after reload; `L`, Space, arrows and `]` work; words fill
right to left, letters join, a ZWNJ word stays whole, no clipping in the screenshots; controls hide; end of
song shows "Back to songs" and Space starts again; no request left the Mac; only `favicon.ico` gave 404.

Not covered: the real song, sound, the TV, full screen, and `open -a "Google Chrome"` itself.

## Deviations from the plan

1. `app.py` adds module routes to the app directly instead of `include_router`: FastAPI 0.168.1 nests
   included routers, so `app.routes` would not list their paths (S2.sh check 3). A routes module must declare
   its routes on its own `router`; a nested `include_router` is a start-up error.
2. `Karaoke.command` has `trap 'exit 143' TERM`. Without it bash exited before uvicorn had closed, and S2.sh
   check 5 failed with "the server still answers".
3. `tests/test_launcher.py` hides `uv` with `BASH_ENV`: the planned `PATH=/usr/bin:/bin` cannot, because the
   launcher adds `/opt/homebrew/bin`.
4. The built-in `/docs`, `/redoc` and `/openapi.json` are off (their pages load scripts from the internet).
5. No commit (instructed).
6. `S2.sh`: the last assertion used `git check-ignore -q` with three paths, which exits 128 and could never
   fail. `-q` is replaced by `>/dev/null`.

## Orchestrator run and review, 2026-12-15

After the change above, `scripts/verify.sh S2` exit 0: ruff clean, 216 passed, 1 warning (Starlette, httpx2),
`client 192.168.2.100: refused on 8 paths`, `PASS: S2`. Independent review: PASS, no high or medium findings.
Low, open: a 500 from the error middleware would lack the CSP headers (no route raises one now); `kill` of the
launcher's bash PID alone waits for uv; Space with the Play button focused might toggle twice (unchecked).

## Human check (user, 2026-12-15)

Reply, after the test steps were given: "seems to be working. I noticed that the given text did not 100% match
the actual lyrics but works in general".

No per-item results were given (browser, right to left, letter joining, clipping, slider, delay, Space after
Pause, Wi-Fi off, closing the server), so none is claimed. The step is accepted on that reply. The text
mismatch is in the song's lyrics input; the player shows the words stored in `project.json`.

## Follow-up on the user's request, 2026-12-15

"+" / "-" replace "[" / "]" for the lyrics delay ("=" and "_" work too). "?" or "H", and a button, open a
keyboard help panel; Escape closes it. Capital "F" now also toggles full screen.

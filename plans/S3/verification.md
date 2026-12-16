# S3 verification (2026-12-15)

## Orchestrator run and review (supersedes the blocked state below)

With the user's approval extended to the same assertion in `tests/test_routes_player.py` (commit 2480107),
`bash scripts/verify.sh S3` in the S3 worktree: ruff clean, `366 passed, 1 warning in 7.31s`,
`client 192.168.2.100: refused on 9 paths`, `PASS: S3`. On the merged branch `w3-integration`:
`468 passed, 1 warning in 6.96s`, `PASS: S3`.

Independent review: PASS, all four acceptance criteria met, no security finding above low. Open, not fixed:

- Closing Karaoke with Ctrl-C or the window can mark a running cloud job `failed` instead of queueing it
  again; press Retry. Not tested.
- Two servers on different ports sharing one `KARAOKE_HOME` could run the same job twice.
- A song folder deleted while its job waits leaves the job `running`.
- A pure playlist link walks every entry and then fails.
- Re-confirming lyrics replaces the old timed lines even if the new alignment then fails.

## Fix after the user's first try (2026-12-16)

The user's YouTube link failed with `HTTP Error 403: Forbidden`. Measured on this Mac: IPv6 to youtube.com and
lrclib.net times out, IPv4 answers. A YouTube lookup took 243 s, and 2 s with IPv4 only; an LRCLIB search took
16.1 s, and 0.1 s with IPv4 only. Both clients now use IPv4 only. After the change `verify.sh S3` passes
(468 tests) and a public test video downloads in 2 s. Whether this cures the 403 on the user's link is not
yet known.

## First implementer run (blocked at the time)

**`bash scripts/verify.sh S3`: does not pass yet.** Ruff is clean. Pytest:

```
FAILED tests/test_routes_player.py::test_pages - AssertionError: assert '/son...
1 failed, 365 passed, 1 warning in 20.66s
```

Line 151 of that S2 test asserts that `/` redirects to `/player`. The approved plan makes `/` redirect to
`/songs`. The plan named only the same assertion in `scripts/checks/S2.sh` (line 158). The test file is outside
S3's owned paths and was not edited.

The parts run separately:

```
uv run ruff check .                  All checks passed!
uv run pytest -q --deselect tests/test_routes_player.py::test_pages
                                     365 passed, 1 deselected, 1 warning in 32.22s
bash scripts/checks/S3.sh            client 192.168.2.100: refused on 9 paths
                                     S3 server checks passed
                                     S3 checks passed
```

`bash scripts/checks/S2.sh` fails on the expected assertion (`/` answers with `location: /songs`).

The three pages were also loaded in headless Chrome against a fake-runner server: the list, its buttons, the
key lists and the search link rendered. No clicks or key presses were tried there.

`df -k /` available: 13866196 KiB before, 13791136 KiB after.

## Deviations from the plan

- "Looks right" drops a draft job that is still waiting, so it cannot set the song back to "Needs lyrics".
- A job that fails while Karaoke is closing is queued again.
- `GET /api/songs/{id}` also returns `drafting`.
- An upload without a `Content-Length` is refused (411).
- A timed LRCLIB line without any letter or digit (for example a note sign) is dropped.
- A failed song that was already fixed by hand gets no Retry or Edit button, and retry refuses it.

## By hand (the user fills this in; plan section 8)

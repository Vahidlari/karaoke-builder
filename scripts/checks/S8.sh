#!/usr/bin/env bash
# Step S8 checks: countdown and timeline scrolling. Run by scripts/verify.sh S8 after ruff and pytest.
# Offline only. How the ring looks on the TV and how scrolling feels are the human check.
set -euo pipefail
cd "$(dirname "$0")/../.."
fail() { echo "FAIL: $*"; exit 1; }

out="$(uv run pytest -v -rs tests/test_editor_js.py tests/test_player_js.py tests/test_routes_editor.py 2>&1)" \
  || { echo "$out"; fail "countdown tests"; }
if grep -qE '[0-9]+ skipped' <<<"$out"; then echo "$out"; fail "tests were skipped"; fi
for name in \
  "test_case[countdown: intro and a long pause count 3 2 1, a short pause does not]" \
  "test_case[countdown: the line's own choice wins]" \
  "test_case[scroll: stops at both ends of the song]" \
  "test_editor_and_player_agree_on_countdowns" \
  "test_countdown_choice_is_saved_and_sent_to_the_player"; do
  grep -qF "$name PASSED" <<<"$out" || { echo "$out"; fail "not passed: $name"; }
done
for f in "songs copy/x" goftibia.txt; do git check-ignore -q "$f" || fail "not ignored: $f"; done

# The earlier editor and player checks still hold.
bash scripts/checks/S7.sh
bash scripts/checks/S2.sh

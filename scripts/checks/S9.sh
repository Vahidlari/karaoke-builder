#!/usr/bin/env bash
# Step S9 checks: text direction. Run by scripts/verify.sh S9 after ruff and pytest.
set -euo pipefail
cd "$(dirname "$0")/../.."
fail() { echo "FAIL: $*"; exit 1; }

out="$(uv run pytest -v -rs tests/test_player_js.py tests/test_routes_editor.py 2>&1)" \
  || { echo "$out"; fail "direction tests"; }
if grep -qE '[0-9]+ skipped' <<<"$out"; then echo "$out"; fail "tests were skipped"; fi
for name in "test_case[a song's own direction wins over its language]" \
  "test_text_direction_is_saved_and_used_everywhere"; do
  grep -qF "$name PASSED" <<<"$out" || { echo "$out"; fail "not passed: $name"; }
done

# The earlier editor and player checks still hold.
bash scripts/checks/S8.sh

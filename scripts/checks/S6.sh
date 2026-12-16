#!/usr/bin/env bash
# Step S6 checks: phones. Run by scripts/verify.sh S6 after ruff and pytest.
# Offline only. Two real phones on the home Wi-Fi are the human check.
set -euo pipefail
cd "$(dirname "$0")/../.."
fail() { echo "FAIL: $*"; exit 1; }

out="$(uv run pytest -v -rs tests/test_routes_phone.py tests/test_player_js.py 2>&1)" \
  || { echo "$out"; fail "phone tests"; }
if grep -qE '[0-9]+ skipped' <<<"$out"; then echo "$out"; fail "tests were skipped"; fi
for name in test_without_the_token_the_phone_is_refused test_the_phone_can_only_read_what_is_under_phone \
  test_state_follows_the_tv; do
  grep -qF "$name PASSED" <<<"$out" || { echo "$out"; fail "not passed: $name"; }
done

# The earlier player and editor checks still hold.
bash scripts/checks/S9.sh

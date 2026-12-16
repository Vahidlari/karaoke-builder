#!/usr/bin/env bash
# Step S7 checks: lyric and line editing. Run by scripts/verify.sh S7 after ruff and pytest.
# Offline only: synthetic audio, made-up text. Trying it by ear is the human check in plans/S7/verification.md.
set -euo pipefail
cd "$(dirname "$0")/../.."
fail() { echo "FAIL: $*"; exit 1; }

# 1. The editing cases ran in JavaScriptCore and passed.
out="$(uv run pytest -v -rs tests/test_editor_js.py tests/test_routes_editor.py 2>&1)" || { echo "$out"; fail "editor tests"; }
if grep -qE '[0-9]+ skipped' <<<"$out"; then echo "$out"; fail "editor tests were skipped"; fi
for name in \
  "text: unchanged words keep their times, a replaced word takes its slot" \
  "add line: with no gap it borrows from the word before" \
  "delete line: removes it, never the last one" \
  "line length: words stretch in proportion and stop at the neighbours" \
  "duplicate: a range keeps its word timing at the new place" \
  "line edits: seeded random edits never create a problem"; do
  grep -qF "test_case[$name] PASSED" <<<"$out" || { echo "$out"; fail "case missing or not passed: $name"; }
done
grep -qF "test_save_changed_words_and_lines PASSED" <<<"$out" || fail "save of changed words not tested"

# 2. The timing editor's own checks still hold.
bash scripts/checks/S4.sh

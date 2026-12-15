#!/usr/bin/env bash
# Structural check of the implementation plan. Proves sections exist, not that they are true.
set -uo pipefail
cd "$(dirname "$0")/.."
P="${1:-docs/plan/implementation-plan.md}"
[ -f "$P" ] || { echo "FAIL: $P missing"; exit 1; }
fails=0
need() { grep -qE -- "$2" "$P" || { echo "FAIL: $1"; fails=$((fails + 1)); }; }

sed -n 1p "$P" | grep -q '^\*\*Latest implemented step:\*\*' || { echo "FAIL: progress line 1"; fails=$((fails + 1)); }
sed -n 2p "$P" | grep -q '^\*\*Latest completed wave:\*\*' || { echo "FAIL: progress line 2"; fails=$((fails + 1)); }
for s in 'Deadline and cut order' 'Traced facts' 'Design decisions' 'Step matrix' 'Out of scope' 'Global rules'; do
  need "section $s" "^## $s"
done
need "traced-fact anchors" '^### T[0-9]+'
need "decision anchors" '^### D[0-9]+'

steps=$(grep -cE '^## Step S[0-9]+' "$P")
[ "$steps" -ge 1 ] || { echo "FAIL: no '## Step S<n>' sections"; fails=$((fails + 1)); }
for f in 'Goal' 'In scope' 'Out of scope' 'Mandatory reading' 'Tasks' 'Acceptance' 'Verification' 'Human check'; do
  n=$(grep -cE "^\*\*$f" "$P")
  [ "$n" -ge "$steps" ] || { echo "FAIL: '$f' in $n of $steps steps"; fails=$((fails + 1)); }
done

[ "$fails" -eq 0 ] && { echo "PASS: $steps step(s)"; exit 0; }
echo "FAIL: $fails problem(s)"; exit 1

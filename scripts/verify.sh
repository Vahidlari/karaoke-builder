#!/usr/bin/env bash
# Usage: scripts/verify.sh <step-id>. A step without its own check file cannot pass.
set -euo pipefail
cd "$(dirname "$0")/.."
step="${1:?usage: verify.sh <step-id>}"
check="scripts/checks/$step.sh"
[ -f "$check" ] || { echo "FAIL: no checks defined at $check"; exit 1; }
if [ -f pyproject.toml ]; then
  uv run ruff check .
  uv run pytest -q
fi
bash "$check"
echo "PASS: $step"

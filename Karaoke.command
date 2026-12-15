#!/bin/bash
# Double-click in Finder to start Karaoke. Keep this window open; close it to stop Karaoke.
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  echo "BLOCKED: uv is not installed. Install it with: brew install uv"
  read -r -p "Press Return to close." _
  exit 3
fi
echo "Karaoke is starting. Keep this window open; close it to stop Karaoke."
# With a trap, bash waits for the server to finish before it exits on TERM.
trap 'exit 143' TERM
uv run --frozen python -m karaoke.server.app "$@"
status=$?
if [ "$status" -ne 0 ]; then read -r -p "Karaoke stopped (exit $status). Press Return to close." _; fi
exit "$status"

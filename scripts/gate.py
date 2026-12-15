#!/usr/bin/env python3
"""Stop hook: while plans/ACTIVE names a step, hold the agent until its checks pass."""
import json
import os
import subprocess
import sys
from pathlib import Path

MAX_BLOCKS = 3


def main():
    event = json.load(sys.stdin)
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parent.parent)
    active = root / "plans" / "ACTIVE"
    counter = root / "plans" / ".gate-count"

    if not active.exists() or event.get("background_tasks"):
        return
    if "BLOCKED:" in (event.get("last_assistant_message") or ""):
        return

    step = active.read_text().strip()
    result = subprocess.run(
        ["bash", str(root / "scripts" / "verify.sh"), step],
        cwd=root, capture_output=True, text=True,
    )
    if result.returncode == 0:
        counter.unlink(missing_ok=True)
        return

    count = 0
    if event.get("stop_hook_active") and counter.exists():
        count = int(counter.read_text() or 0)
    if count >= MAX_BLOCKS:
        counter.unlink(missing_ok=True)
        print(json.dumps({"systemMessage": f"Gate: step {step} still fails after {MAX_BLOCKS} retries."}))
        return

    counter.write_text(str(count + 1))
    tail = (result.stdout + result.stderr)[-3000:]
    print(json.dumps({
        "decision": "block",
        "reason": f"Checks for step {step} fail. Fix them, or reply with 'BLOCKED: <reason>'.\n{tail}",
    }))


if __name__ == "__main__":
    main()

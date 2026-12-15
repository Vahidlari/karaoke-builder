import os
import subprocess
from pathlib import Path

LAUNCHER = Path(__file__).resolve().parents[1] / "Karaoke.command"


def text():
    return LAUNCHER.read_text(encoding="utf-8")


def test_is_an_executable_bash_script():
    assert LAUNCHER.is_file() and os.access(LAUNCHER, os.X_OK)
    assert text().splitlines()[0] in ("#!/bin/bash", "#!/usr/bin/env bash")
    assert subprocess.run(["bash", "-n", str(LAUNCHER)]).returncode == 0


def test_runs_the_server_from_its_own_folder():
    assert 'cd "$(dirname "$0")"' in text()
    assert "uv run --frozen python -m karaoke.server.app" in text()


def test_says_blocked_without_uv(tmp_path):
    # The launcher adds the Homebrew folder to PATH itself, so a short PATH cannot hide uv. BASH_ENV
    # makes the script's own `command -v uv` lookup fail instead; the script is run unchanged.
    hide = tmp_path / "hide_uv.sh"
    hide.write_text('command() { if [ "$*" = "-v uv" ]; then return 1; fi; builtin command "$@"; }\n',
                    encoding="utf-8")
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "BASH_ENV": str(hide),
           "KARAOKE_NO_BROWSER": "1", "KARAOKE_HOME": str(tmp_path)}
    done = subprocess.run([str(LAUNCHER)], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=30)
    assert done.returncode == 3, (done.returncode, done.stdout, done.stderr)
    assert done.stdout.startswith("BLOCKED: uv is not installed.")

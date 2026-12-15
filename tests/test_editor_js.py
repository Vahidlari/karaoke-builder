"""Runs the editor logic in JavaScriptCore (osascript). Fails, never skips, without it."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "karaoke" / "web" / "editor_core.js"
CASES = ROOT / "tests" / "js" / "editor_core_cases.js"
NAMES = re.findall(r'^test\("([^"]+)"', CASES.read_text(encoding="utf-8"), re.M)


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    assert shutil.which("osascript"), "osascript is required for the editor tests"
    script = tmp_path_factory.mktemp("js") / "script.js"
    script.write_text(CORE.read_text(encoding="utf-8") + "\n" + CASES.read_text(encoding="utf-8"),
                      encoding="utf-8")
    done = subprocess.run(["osascript", "-l", "JavaScript", str(script)], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_all_cases_ran(results):
    assert len(NAMES) == len(set(NAMES))
    assert len(NAMES) >= 45
    assert sorted(results) == sorted(NAMES)


@pytest.mark.parametrize("name", NAMES)
def test_case(results, name):
    assert results[name] == "ok", results[name]

"""Runs the player logic in JavaScriptCore (osascript). Fails, never skips, without it."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "karaoke" / "web"
CASES = ROOT / "tests" / "js" / "player_core_cases.js"
NAMES = re.findall(r'^test\("([^"]+)"', CASES.read_text(encoding="utf-8"), re.M)


def jxa(tmp_path, source):
    assert shutil.which("osascript"), "osascript is required for the player tests"
    script = tmp_path / "script.js"
    script.write_text(source, encoding="utf-8")
    done = subprocess.run(["osascript", "-l", "JavaScript", str(script)], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    source = (WEB / "player_core.js").read_text(encoding="utf-8") + "\n" + CASES.read_text(encoding="utf-8")
    return json.loads(jxa(tmp_path_factory.mktemp("js"), source))


def test_all_cases_ran(results):
    assert len(NAMES) == len(set(NAMES))
    assert sorted(results) == sorted(NAMES)


@pytest.mark.parametrize("name", NAMES)
def test_case(results, name):
    assert results[name] == "ok", results[name]


@pytest.mark.parametrize("path", sorted(WEB.glob("*.js")), ids=lambda p: p.name)
def test_javascript_parses(tmp_path, path):
    source = json.dumps(path.read_text(encoding="utf-8"))
    assert jxa(tmp_path, f"function run() {{ new Function({source}); return 'ok'; }}") == "ok"

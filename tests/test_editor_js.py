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


def test_editor_and_player_agree_on_countdowns(tmp_path):
    """The rule is written twice; both must pick the same lines."""
    script = tmp_path / "agree.js"
    player = CORE.with_name("player_core.js").read_text(encoding="utf-8")
    script.write_text(CORE.read_text(encoding="utf-8") + "\n" + player + """
function run() {
  const wrong = [];
  for (const choice of [undefined, true, false]) {
    for (const first of [0, 0.2, 3, 5, 9]) {
      for (const pause of [0, 0.2, 0.31, 2, 4.9, 5, 8]) {
        const spans = [[first, first + 2], [first + 2 + pause, first + 6 + pause]];
        const plain = spans.map(([start, end]) => ({ start, end, countdown: choice }));
        const timed = spans.map(([start, end]) => ({ countdown: choice, words: [{ start, end }] }));
        for (const i of [0, 1]) {
          const shown = Boolean(KaraokeCore.countdown(plain, spans[i][0] - 0.001));
          if (shown !== KaraokeEditor.hasCountdown(timed, i)) wrong.push([choice, first, pause, i]);
        }
      }
    }
  }
  return JSON.stringify(wrong);
}
""", encoding="utf-8")
    done = subprocess.run(["osascript", "-l", "JavaScript", str(script)], capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == []

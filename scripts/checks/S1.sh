#!/usr/bin/env bash
# Step S1 checks: cloud engine and runners. Run by scripts/verify.sh S1 after ruff and pytest.
# Offline only: fake runner, synthetic audio, made-up text. The real cloud run is recorded by hand
# in plans/S1/verification.md.
set -euo pipefail
cd "$(dirname "$0")/../.."
fail() { echo "FAIL: $*"; exit 1; }

# 1. Owned files exist.
for f in pyproject.toml uv.lock \
  karaoke/__init__.py karaoke/cli.py karaoke/library.py \
  karaoke/lyrics/__init__.py karaoke/lyrics/normalize.py \
  karaoke/engine/__init__.py karaoke/engine/pins.py karaoke/engine/bundle.py karaoke/engine/romanize.py \
  karaoke/engine/align_core.py karaoke/engine/align.py karaoke/engine/separate.py \
  karaoke/engine/transcribe.py karaoke/engine/doctor.py karaoke/engine/main.py \
  karaoke/engine/colab_bootstrap.py \
  karaoke/runners/__init__.py karaoke/runners/base.py karaoke/runners/job.py karaoke/runners/fake.py \
  karaoke/runners/colab.py karaoke/runners/notebook.py karaoke/runners/local.py \
  notebooks/karaoke_job.ipynb; do
  [ -f "$f" ] || fail "missing $f"
done

# 2. Project Python is 3.12+, and no ML package is installed on this Mac.
uv run python - <<'PY' || fail "python version or local ML packages"
import importlib.util
import sys
assert sys.version_info >= (3, 12), sys.version
found = [m for m in ("torch", "torchaudio", "demucs", "whisper", "librosa") if importlib.util.find_spec(m)]
assert not found, f"ML packages installed locally: {found}"
PY

# 3. ML libraries only in the `ml` extra; the cloud job carries the same pins.
uv run python - <<'PY' || fail "dependency split"
import re
import tomllib
from karaoke.engine import pins
proj = tomllib.load(open("pyproject.toml", "rb"))["project"]
def names(specs):
    return {re.split(r"[<>=!~\[; ]", s, maxsplit=1)[0].lower() for s in specs}
ml_names = {"torch", "torchaudio", "demucs", "openai-whisper", "librosa"}
base = names(proj["dependencies"])
assert not (base & ml_names), f"ML in base dependencies: {base & ml_names}"
ml = proj["optional-dependencies"]["ml"]
assert ml_names <= names(ml), f"ml extra lacks {ml_names - names(ml)}"
assert "torchaudio==2.11.1" in ml and "demucs==4.1.0" in ml, ml
assert sorted(pins.CLOUD_REQUIREMENTS) == sorted(ml), "engine pins differ from the ml extra"
PY

# 4. Importing the base package loads no ML module.
uv run python - <<'PY' || fail "base import pulls ML modules"
import importlib
import pkgutil
import sys
import karaoke
mods = [m.name for m in pkgutil.walk_packages(karaoke.__path__, "karaoke.")
        if m.name.split(".")[1] in {"cli", "library", "lyrics", "runners", "engine"}]
for m in mods:
    importlib.import_module(m)
bad = sorted(m for m in sys.modules if m.split(".")[0] in {"torch", "torchaudio", "demucs", "whisper", "librosa"})
assert not bad, bad
assert len(mods) >= 20, mods
PY

# 5. End to end with the fake runner, in a throwaway home.
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export KARAOKE_HOME="$tmp"
uv run python - "$tmp" <<'PY' || fail "fixture"
import pathlib
import sys
import numpy as np
import soundfile as sf
d = pathlib.Path(sys.argv[1])
# Made-up text. BOM; line 1 uses Arabic yeh U+064A; an empty line; line 2 has a ZWNJ word.
text = ("﻿سلام دنيا\n\n"
        "می‌خوام بخونم امشب\n")
(d / "lyrics.txt").write_text(text, encoding="utf-8")
t = np.arange(4 * 44100) / 44100
sf.write(d / "song.wav", 0.2 * np.sin(2 * np.pi * 440 * t), 44100)
PY
uv run python -m karaoke.cli make "$tmp/song.wav" "$tmp/lyrics.txt" --lang fa --runner fake --title "S1 check" \
  || fail "make with the fake runner"
uv run python - "$tmp" <<'PY' || fail "fake make output"
import pathlib
import sys
import soundfile as sf
from karaoke import library
home = pathlib.Path(sys.argv[1])
projects = sorted(home.glob("songs/*/project.json"))
assert len(projects) == 1, projects
p = library.read(projects[0])
assert library.validate(p) == [], library.validate(p)
assert p["status"] == "ready" and p["language"] == "fa" and p["reviewed"] is False, p["status"]
words = [w["text"] for line in p["lines"] for w in line["words"]]
expected = ["سلام", "دنیا",
            "می‌خوام", "بخونم",
            "امشب"]
assert words == expected, words
assert [len(line["words"]) for line in p["lines"]] == [2, 3], p["lines"]
times = [(w["start"], w["end"]) for line in p["lines"] for w in line["words"]]
assert all(0 <= s <= e for s, e in times), times
assert all(times[i][1] <= times[i + 1][0] for i in range(len(times) - 1)), times
assert times[-1][1] > times[0][0], times
for stem in ("vocals.flac", "instrumental.flac"):
    info = sf.info(projects[0].parent / stem)
    assert info.format == "FLAC" and info.duration >= times[-1][1], (stem, info)
PY

# 6. A failed job keeps its folder and can be rerun.
if KARAOKE_FAKE_FAIL=align uv run python -m karaoke.cli make "$tmp/song.wav" "$tmp/lyrics.txt" \
     --lang fa --runner fake --title "S1 fail"; then
  fail "make must fail when the fake runner fails"
fi
job="$(uv run python - "$tmp" <<'PY'
import json
import pathlib
import sys
from karaoke import library
home = pathlib.Path(sys.argv[1])
failed = [p.parent for p in home.glob("jobs/*/job.json")
          if json.loads(p.read_text(encoding="utf-8"))["state"] == "failed"]
assert len(failed) == 1, failed
state = json.loads((failed[0] / "job.json").read_text(encoding="utf-8"))
assert state["attempts"] == 1 and state["error"], state
assert (failed[0] / "input" / "lyrics.json").is_file() and (failed[0] / "log.txt").is_file()
assert library.read(home / "songs" / state["song_id"] / "project.json")["status"] == "failed"
print(failed[0].name)
PY
)" || fail "failed job folder"
uv run python -m karaoke.cli rerun "$job" --runner fake || fail "rerun"
uv run python - "$tmp" "$job" <<'PY' || fail "rerun result"
import json
import pathlib
import sys
from karaoke import library
home, job = pathlib.Path(sys.argv[1]), sys.argv[2]
state = json.loads((home / "jobs" / job / "job.json").read_text(encoding="utf-8"))
assert state["state"] == "done" and state["attempts"] == 2, state
assert library.read(home / "songs" / state["song_id"] / "project.json")["status"] == "ready"
PY

# 7. Notebook fallback: valid, no stored outputs, runs the shared bootstrap.
uv run python - <<'PY' || fail "notebook"
import json
nb = json.load(open("notebooks/karaoke_job.ipynb", encoding="utf-8"))
assert nb["nbformat"] == 4, nb.get("nbformat")
code = [c for c in nb["cells"] if c["cell_type"] == "code"]
assert code, "no code cells"
assert all(not c.get("outputs") and c.get("execution_count") is None for c in code), "stored outputs"
src = "".join("".join(c["source"]) for c in code)
assert "karaoke.engine.colab_bootstrap" in src, "notebook must run the shared bootstrap"
PY

# 8. Nothing committable is media, song or job data, a bundle, or a credential.
files="$(git ls-files --cached --others --exclude-standard)"
if grep -Ei '\.(mp3|m4a|aac|flac|wav|ogg|opus|webm|mp4|mkv|mov|lrc|zip)$' <<<"$files"; then
  fail "media or bundle would be committed"
fi
if grep -E '^(songs|jobs)/' <<<"$files"; then fail "song or job data would be committed"; fi
if grep -Ei '(client_secret|oauth[-_]config|token\.json|credentials|(^|/)\.env$)' <<<"$files"; then
  fail "credential file would be committed"
fi
git check-ignore -q songs/x/project.json || fail "songs/ is not git-ignored"
git check-ignore -q jobs/x/input/lyrics.json || fail "jobs/ is not git-ignored (see plans/S1/plan.md section 0)"

echo "S1 checks passed"

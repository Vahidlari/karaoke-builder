import json
import zipfile

import numpy as np
import pytest
import soundfile as sf

from karaoke import cli, library


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setenv("KARAOKE_HOME", str(tmp_path / "home"))
    audio, lyrics = tmp_path / "a.wav", tmp_path / "l.txt"
    sf.write(audio, np.zeros(2 * 44100), 44100)
    lyrics.write_text("\ufeffone two\nthree\n", encoding="utf-8")
    return str(audio), str(lyrics)


def only(pattern):
    found = list(library.data_root().glob(pattern))
    assert len(found) == 1, found
    return found[0]


def make(files, *extra):
    return cli.main(["make", *files, "--lang", "en", "--runner", "fake", *extra])


def test_make_and_show_with_bom_file(files, capsys):
    assert make(files) == 0
    project = library.read(only("songs/*/project.json"))
    assert project["lines"][0]["words"][0]["text"] == "one"
    song = only("songs/*").name
    capsys.readouterr()
    assert cli.main(["show", song, "--line", "2"]) == 0
    out = capsys.readouterr().out
    assert "three" in out and "one" not in out
    assert cli.main(["show", song]) == 0


def test_failure_exit_1_then_rerun(files, capsys, monkeypatch):
    monkeypatch.setenv("KARAOKE_FAKE_FAIL", "align")
    assert make(files) == 1
    job = only("jobs/*").name
    assert f"FAILED: job {job}" in capsys.readouterr().out
    monkeypatch.delenv("KARAOKE_FAKE_FAIL")
    assert cli.main(["rerun", job]) == 0


@pytest.mark.parametrize("argv", [
    ["make"],
    ["show", "no-such-song"],
    ["rerun", "no-such-job"],
    ["make", "missing.wav", "missing.txt", "--lang", "en", "--runner", "fake"],
])
def test_usage_errors_exit_2(files, argv):
    assert cli.main(argv) == 2


def test_empty_lyrics_exit_2(files, tmp_path):
    empty = tmp_path / "e.txt"
    empty.write_text("\n  \n")
    assert make((files[0], str(empty))) == 2


def test_unavailable_exit_3(files, capsys, monkeypatch):
    monkeypatch.setattr("importlib.util.find_spec", lambda name, *a: None)
    assert cli.main(["make", *files, "--lang", "en", "--runner", "local"]) == 3
    assert "BLOCKED:" in capsys.readouterr().out


def test_draft_keeps_needs_lyrics(files):
    assert cli.main(["draft", files[0], "--lang", "en", "--runner", "fake"]) == 0
    assert library.read(only("songs/*/project.json"))["status"] == "needs_lyrics"
    assert only("songs/*/draft_lyrics.txt").read_text(encoding="utf-8").strip()


def test_import_result(files, tmp_path):
    assert cli.main(["make", *files, "--lang", "en", "--runner", "notebook"]) == 0
    job_dir = only("jobs/*")
    project = library.read(only("songs/*/project.json"))
    out = tmp_path / "out"
    out.mkdir()
    time = iter(range(100))
    lines = [{"flagged": False, "words": [
        {"text": w["text"], "start": (t := next(time)), "end": t + 0.5, "score": 1.0} for w in line["words"]
    ]} for line in project["lines"]]
    (out / "timings.json").write_text(json.dumps({"lines": lines}))
    for stem in ("vocals.flac", "instrumental.flac"):
        sf.write(out / stem, np.zeros(4 * 44100), 44100)
    result = tmp_path / "result.zip"
    with zipfile.ZipFile(result, "w") as zf:
        for path in out.iterdir():
            zf.write(path, f"output/{path.name}")
    assert cli.main(["import-result", job_dir.name, str(result)]) == 0
    assert library.read(only("songs/*/project.json"))["status"] == "ready"


def test_doctor_warmup_stop_with_fake(files, capsys):
    assert cli.main(["doctor", "--runner", "fake"]) == 0
    assert "fake" in capsys.readouterr().out
    assert cli.main(["warmup", "--runner", "fake"]) == 0
    assert cli.main(["stop", "--runner", "fake"]) == 0

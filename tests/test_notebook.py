import json
import zipfile
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from karaoke import cli, library
from karaoke.runners import base, fake, job

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "karaoke_job.ipynb"


def test_notebook_is_clean_and_runs_the_bootstrap():
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert code and all(c["outputs"] == [] and c["execution_count"] is None for c in code)
    assert "karaoke.engine.colab_bootstrap" in "".join("".join(c["source"]) for c in code)


def test_notebook_runner_waits_then_import_result(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("KARAOKE_HOME", str(tmp_path))
    audio = tmp_path / "a.wav"
    sf.write(audio, np.zeros(44100), 44100)
    song = job.create_song(audio, "one two", "en", "x")
    job_dir = job.create_job(song, "make", "notebook")
    job.run_job(job_dir, base.get_runner("notebook"))
    assert json.loads((job_dir / "job.json").read_text())["state"] == "awaiting_result"
    assert (job_dir / f"bundle-{job_dir.name}.zip").is_file()
    assert "import-result" in capsys.readouterr().out

    remote = tmp_path / "remote"
    with zipfile.ZipFile(job_dir / f"bundle-{job_dir.name}.zip") as zf:
        zf.extractall(remote)
    fake.FakeRunner().run(remote, lambda line: None)
    result = tmp_path / "result.zip"
    with zipfile.ZipFile(result, "w") as zf:
        for path in (remote / "output").iterdir():
            zf.write(path, f"output/{path.name}")
    assert cli.main(["import-result", job_dir.name, str(result)]) == 0
    assert library.read(library.songs_dir() / song / "project.json")["status"] == "ready"


@pytest.mark.parametrize("content", [b"not a zip", None])
def test_import_of_bad_result_fails_the_job(tmp_path, monkeypatch, content):
    monkeypatch.setenv("KARAOKE_HOME", str(tmp_path))
    audio = tmp_path / "a.wav"
    sf.write(audio, np.zeros(44100), 44100)
    job_dir = job.create_job(job.create_song(audio, "one", "en", "x"), "make", "notebook")
    result = tmp_path / "result.zip"
    if content is None:
        zipfile.ZipFile(result, "w").close()
    else:
        result.write_bytes(content)
    assert cli.main(["import-result", job_dir.name, str(result)]) == 1

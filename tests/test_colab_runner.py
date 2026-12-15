import json
import shutil
import zipfile

import numpy as np
import pytest
import soundfile as sf

from karaoke import library
from karaoke.engine import colab_bootstrap
from karaoke.runners import base, colab, fake, job
from karaoke.runners.colab import BOOTSTRAP, ColabRunner


class FakeColab:
    """Stands in for the `colab` CLI. Never touches the network."""

    def __init__(self, tmp_path, has_session=False, fail=()):
        self.calls, self.has_session, self.fail = [], has_session, fail
        self.tmp_path = tmp_path

    def __call__(self, args, interactive=False, log=None):
        self.calls.append((list(args), interactive))
        verb = args[1]
        if verb in self.fail:
            if log:
                log(f"made-up {verb} failure")
            return 1
        if verb == "status":
            return 0 if self.has_session else 1
        if verb == "upload":
            self.bundle = self.tmp_path / "uploaded.zip"
            shutil.copy(args[4], self.bundle)
        if verb == "download":
            job_dir = self.tmp_path / "remote"
            shutil.rmtree(job_dir, ignore_errors=True)
            with zipfile.ZipFile(self.bundle) as zf:
                zf.extractall(job_dir)
            fake.FakeRunner().run(job_dir, lambda line: None)
            with zipfile.ZipFile(args[5], "w") as zf:
                for path in (job_dir / "output").iterdir():
                    zf.write(path, f"output/{path.name}")
        return 0


@pytest.fixture
def made(tmp_path, monkeypatch):
    monkeypatch.setenv("KARAOKE_HOME", str(tmp_path / "home"))
    audio = tmp_path / "آهنگ ساختگی.wav"
    sf.write(audio, np.zeros(44100), 44100)
    song = job.create_song(audio, "سلام دنیا", "fa", "x")
    return song, job.create_job(song, "make", "colab")


def state(job_dir):
    return json.loads((job_dir / "job.json").read_text(encoding="utf-8"))


def test_exact_commands(tmp_path, made):
    song, job_dir = made
    fc = FakeColab(tmp_path)
    job.run_job(job_dir, ColabRunner(command=fc, cli="colab"))
    name = job_dir.name
    assert [c[0] for c in fc.calls] == [
        ["colab", "status", "-s", "karaoke"],
        ["colab", "new", "-s", "karaoke", "--gpu", "T4"],
        ["colab", "upload", "-s", "karaoke", str(job_dir / f"bundle-{name}.zip"), f"content/kb_{name}.zip"],
        ["colab", "exec", "-s", "karaoke", "-f", str(BOOTSTRAP), "--timeout", "600",
         "--env", f"KB_JOB_ZIP=/content/kb_{name}.zip"],
        ["colab", "download", "-s", "karaoke", f"content/kb/{name}-result.zip", str(job_dir / "result.zip")],
    ]
    assert [c[1] for c in fc.calls] == [False, True, False, False, False]
    assert {"upload", "exec", "download", "total"} <= set(state(job_dir)["durations"])
    assert library.read(library.songs_dir() / song / "project.json")["status"] == "ready"
    assert not list(job_dir.glob("*.zip"))


def test_existing_session_skips_new(tmp_path, made):
    fc = FakeColab(tmp_path, has_session=True)
    job.run_job(made[1], ColabRunner(command=fc, cli="colab"))
    assert "new" not in [c[0][1] for c in fc.calls]


def test_new_failing_is_unavailable_and_names_the_notebook(tmp_path, made):
    fc = FakeColab(tmp_path, fail=("new",))
    with pytest.raises(base.RunnerUnavailable, match="notebook"):
        job.run_job(made[1], ColabRunner(command=fc, cli="colab"))
    assert [c[0][1] for c in fc.calls] == ["status", "new"]
    assert state(made[1])["state"] == "failed"


def test_exec_failure_keeps_log(tmp_path, made):
    fc = FakeColab(tmp_path, has_session=True, fail=("exec", "download"))
    with pytest.raises(base.JobFailed):
        job.run_job(made[1], ColabRunner(command=fc, cli="colab"))
    assert state(made[1])["state"] == "failed"
    assert "made-up exec failure" in (made[1] / "log.txt").read_text(encoding="utf-8")
    assert list(made[1].glob("input/source.*"))


def test_persian_path_with_spaces_is_one_argument(tmp_path, monkeypatch):
    home = tmp_path / "پوشه من"
    monkeypatch.setenv("KARAOKE_HOME", str(home))
    audio = tmp_path / "a.wav"
    sf.write(audio, np.zeros(44100), 44100)
    job_dir = job.create_job(job.create_song(audio, "سلام", "fa", "x"), "make", "colab")
    fc = FakeColab(tmp_path)
    job.run_job(job_dir, ColabRunner(command=fc, cli="colab"))
    upload = next(c[0] for c in fc.calls if c[0][1] == "upload")
    assert upload[4] == str(job_dir / f"bundle-{job_dir.name}.zip") and " " in upload[4]


def test_warm_up_and_stop(tmp_path):
    fc = FakeColab(tmp_path, has_session=True)
    runner = ColabRunner(command=fc, cli="colab")
    runner.warm_up()
    runner.stop()
    assert [c[0][1:] for c in fc.calls] == [["status", "-s", "karaoke"], ["stop", "-s", "karaoke"]]


def test_exec_failure_fails_the_job_even_when_the_download_works(tmp_path, made):
    song, job_dir = made
    fc = FakeColab(tmp_path, has_session=True, fail=("exec",))
    with pytest.raises(base.JobFailed, match="exit code 1"):
        job.run_job(job_dir, ColabRunner(command=fc, cli="colab"))
    assert (job_dir / "output" / "timings.json").is_file()
    assert state(job_dir)["state"] == "failed"
    assert library.read(library.songs_dir() / song / "project.json")["status"] == "failed"
    assert not (library.songs_dir() / song / "vocals.flac").exists()


def test_download_path_matches_where_the_bootstrap_writes(tmp_path, made):
    fc = FakeColab(tmp_path, has_session=True)
    job.run_job(made[1], ColabRunner(command=fc, cli="colab"))
    remote = next(c[0][4] for c in fc.calls if c[0][1] == "download")
    assert f"/{colab.REMOTE_ROOT}/kb/" == colab_bootstrap.ROOT + "/"
    assert "/" + remote == f"{colab_bootstrap.ROOT}/{made[1].name}-result.zip"

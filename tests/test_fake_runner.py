import json

import numpy as np
import pytest
import soundfile as sf

from karaoke import library
from karaoke.runners import base, job


@pytest.fixture
def song(tmp_path, monkeypatch):
    monkeypatch.setenv("KARAOKE_HOME", str(tmp_path))
    audio = tmp_path / "tone.wav"
    sf.write(audio, 0.1 * np.sin(np.linspace(0, 1000, 3 * 44100)), 44100)
    return job.create_song(audio, "one two\nthree four five\n", "en", "Made up")


def state(job_dir):
    return json.loads((job_dir / "job.json").read_text(encoding="utf-8"))


def project(song_id):
    return library.read(library.songs_dir() / song_id / "project.json")


def test_fake_runner_gives_ordered_timings(song):
    job_dir = job.create_job(song, "make", "fake")
    job.run_job(job_dir, base.get_runner("fake"))
    result = project(song)
    assert result["status"] == "ready" and library.validate(result) == []
    words = [w for line in result["lines"] for w in line["words"]]
    assert [w["text"] for w in words] == ["one", "two", "three", "four", "five"]
    assert all(words[i]["start"] < words[i]["end"] <= words[i + 1]["start"] for i in range(4))
    for stem in ("vocals.flac", "instrumental.flac"):
        info = sf.info(library.songs_dir() / song / stem)
        assert info.format == "FLAC" and info.duration >= words[-1]["end"]
    assert state(job_dir)["state"] == "done"
    assert state(job_dir)["durations"]["total"] >= 0
    assert not list(job_dir.glob("input/source.*"))


def test_failed_job_is_kept_and_can_be_rerun(song, monkeypatch):
    job_dir = job.create_job(song, "make", "fake")
    monkeypatch.setenv("KARAOKE_FAKE_FAIL", "align")
    with pytest.raises(base.JobFailed):
        job.run_job(job_dir, base.get_runner("fake"))
    assert state(job_dir)["state"] == "failed" and state(job_dir)["error"]
    assert project(song)["status"] == "failed"
    assert (job_dir / "input" / "source.wav").is_file()
    assert (job_dir / "input" / "lyrics.json").is_file() and (job_dir / "log.txt").is_file()
    monkeypatch.delenv("KARAOKE_FAKE_FAIL")
    job.run_job(job_dir, base.get_runner("fake"))
    assert state(job_dir)["state"] == "done" and state(job_dir)["attempts"] == 2
    assert project(song)["status"] == "ready"


def test_done_job_can_be_rerun(song):
    job_dir = job.create_job(song, "make", "fake")
    job.run_job(job_dir, base.get_runner("fake"))
    job.run_job(job_dir, base.get_runner("fake"))
    assert state(job_dir)["attempts"] == 2 and project(song)["status"] == "ready"


def test_reviewed_song_is_not_overwritten(song):
    path = library.songs_dir() / song / "project.json"
    library.write(path, library.read(path) | {"reviewed": True})
    job_dir = job.create_job(song, "make", "fake")
    with pytest.raises(base.JobFailed):
        job.run_job(job_dir, base.get_runner("fake"))
    assert project(song)["lines"][0]["end"] == 0.0
    assert not (library.songs_dir() / song / "vocals.flac").exists()

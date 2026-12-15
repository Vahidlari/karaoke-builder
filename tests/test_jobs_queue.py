import json
import threading
import time

import numpy as np
import pytest
import soundfile as sf

from karaoke import library
from karaoke.runners import base, job
from karaoke.runners.fake import FakeRunner
from karaoke.server import jobs


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KARAOKE_HOME", str(tmp_path))
    monkeypatch.setenv("KARAOKE_RUNNER", "fake")
    for name in ("KARAOKE_FAKE_FAIL", "KARAOKE_IDLE_STOP_MIN"):
        monkeypatch.delenv(name, raising=False)
    tone = 0.2 * np.sin(2 * np.pi * 440 * np.arange(3 * 8000) / 8000)
    sf.write(tmp_path / "tone.wav", tone, 8000)
    return tmp_path


def song(home, lyrics="one two\nthree four\n"):
    return job.create_song(home / "tone.wav", lyrics, "en", "made")


def status(song_id):
    return library.read(job.project_path(song_id))["status"]


class Spy(FakeRunner):
    def __init__(self, sleep=0.0, unavailable=False):
        self.sleep, self.unavailable = sleep, unavailable
        self.running, self.most = 0, 0
        self.warmed, self.stopped, self.ran = 0, 0, []

    def run(self, job_dir, log):
        if self.unavailable:
            raise base.RunnerUnavailable("no GPU today")
        self.running += 1
        self.most = max(self.most, self.running)
        time.sleep(self.sleep)
        self.ran.append(job_dir.name)
        super().run(job_dir, log)
        self.running -= 1

    def warm_up(self):
        self.warmed += 1
        self.unavailable = False

    def stop(self):
        self.stopped += 1


def queue(runner=None, **options):
    runner = runner or Spy()
    return jobs.SongQueue(runner_name="fake", get_runner=lambda name: runner, **options)


def test_enqueue_make(home):
    q, song_id = queue(), song(home)
    job_dir = q.enqueue_make(song_id)
    state = job.read_job(job_dir)
    assert state["queue"] is True and state["state"] == "created" and state["queued_at"]
    assert status(song_id) == "queued"
    assert not (library.songs_dir() / song_id / "vocals.flac").exists()
    assert "line_starts" not in json.loads((job_dir / "input" / "lyrics.json").read_text())
    q.run_pending()
    assert status(song_id) == "ready" and job.read_job(job_dir)["state"] == "done"


def test_line_starts_and_align_only(home):
    q, song_id = queue(), song(home)
    job_dir = q.enqueue_make(song_id, [0.5, 1.5])
    assert json.loads((job_dir / "input" / "lyrics.json").read_text())["line_starts"] == [0.5, 1.5]
    q.run_pending()
    again = q.enqueue_make(song_id)
    assert job.read_job(again)["stages"] == ["align"]


def test_bad_runner_name():
    with pytest.raises(ValueError):
        jobs.SongQueue(runner_name="nope")


def test_queued_job_survives_a_restart(home):
    song_id = song(home)
    queue().enqueue_make(song_id)
    later = queue()
    later.recover()
    later.run_pending()
    assert status(song_id) == "ready"


def test_cut_off_job_is_run_again(home):
    song_id = song(home)
    job_dir = queue().enqueue_make(song_id)
    job.write_job(job_dir, job.read_job(job_dir) | {"state": "running", "attempts": 1})
    library.set_status(job.project_path(song_id), "processing")
    later = queue()
    later.recover()
    assert job.read_job(job_dir)["state"] == "created" and status(song_id) == "queued"
    assert "requeued after a restart" in (job_dir / "log.txt").read_text()
    later.run_pending()
    assert status(song_id) == "ready" and job.read_job(job_dir)["attempts"] == 2


def test_cli_jobs_are_left_alone(home):
    song_id = song(home)
    job_dir = job.create_job(song_id, "make", "fake")
    q = queue()
    q.recover()
    q.run_pending()
    assert job.read_job(job_dir)["state"] == "created" and q.pending() == []


def test_jobs_run_in_order(home):
    runner = Spy()
    q = queue(runner)
    first = q.enqueue_make(song(home))
    second = q.enqueue_make(song(home))
    assert q.pending() == [first, second]
    q.run_pending()
    assert runner.ran == [first.name, second.name]


def test_worker_runs_one_at_a_time(home):
    runner = Spy(sleep=0.2)
    q = queue(runner)
    ids = [song(home) for _ in range(3)]
    for song_id in ids:
        q.enqueue_make(song_id)
    q.start()
    deadline = time.monotonic() + 20
    while len(runner.ran) < 3 or q.snapshot()["current"]:
        assert time.monotonic() < deadline
        time.sleep(0.05)
    began = time.monotonic()
    q.close()
    assert time.monotonic() - began < 3
    assert runner.most == 1 and all(status(s) == "ready" for s in ids)


def test_snapshot_while_a_job_runs(home):
    gate, inside = threading.Event(), threading.Event()

    class Slow(Spy):
        def run(self, job_dir, log):
            log("stage separate: start")
            inside.set()
            gate.wait(10)
            super().run(job_dir, log)

    q, song_id = queue(Slow()), song(home)
    job_dir = q.enqueue_make(song_id)
    worker = threading.Thread(target=q.run_pending)
    worker.start()
    assert inside.wait(10)
    snap = q.snapshot()
    assert snap["state"] == "busy" and snap["current"]["song_id"] == song_id
    assert snap["current"]["job"] == job_dir.name and snap["current"]["stage"] == "Separating the voice"
    with pytest.raises(RuntimeError, match="busy"):
        q.request_stop()
    gate.set()
    worker.join(10)


def test_failure_and_retry(home, monkeypatch):
    monkeypatch.setenv("KARAOKE_FAKE_FAIL", "align")
    q, song_id = queue(), song(home)
    job_dir = q.enqueue_make(song_id)
    q.run_pending()
    assert status(song_id) == "failed" and "align" in job.read_job(job_dir)["error"]
    assert q.snapshot()["pending"] == []
    monkeypatch.delenv("KARAOKE_FAKE_FAIL")
    assert q.retry(song_id) == job_dir
    assert status(song_id) == "queued"
    q.run_pending()
    assert status(song_id) == "ready" and job.read_job(job_dir)["attempts"] == 2
    with pytest.raises(LookupError):
        q.retry(song_id)


def test_unavailable_pauses_and_warm_up_clears(home):
    runner = Spy(unavailable=True)
    q = queue(runner)
    one, two = song(home), song(home)
    first, second = q.enqueue_make(one), q.enqueue_make(two)
    q.run_pending()
    assert job.read_job(first)["state"] == "failed" and status(one) == "failed"
    assert job.read_job(second)["state"] == "created" and status(two) == "queued"
    snap = q.snapshot()
    assert snap["state"] == "unavailable" and "no GPU today" in snap["message"]
    q.request_warm_up()
    q.run_pending()
    assert status(two) == "ready" and q.snapshot()["state"] == "ready"


def test_warm_up_runs_a_doctor_job(home):
    runner = Spy()
    q = queue(runner)
    q.request_warm_up()
    q.run_pending()
    assert runner.warmed == 1 and q.snapshot()["state"] == "ready"
    [state] = [job.read_job(p.parent) for p in library.jobs_dir().glob("*/job.json")]
    assert state["kind"] == "doctor" and state["state"] == "done"


def test_idle_stop(home):
    now = [1000.0]
    runner = Spy()
    q = queue(runner, idle_stop_s=60, clock=lambda: now[0])
    now[0] += 500
    q.check_idle()
    assert runner.stopped == 0  # never used
    q.enqueue_make(song(home))
    q.run_pending()
    now[0] += 59
    q.check_idle()
    assert runner.stopped == 0
    now[0] += 2
    q.check_idle()
    q.check_idle()
    assert runner.stopped == 1 and q.snapshot()["state"] == "stopped"


def test_idle_minutes_from_the_environment(monkeypatch):
    assert jobs.SongQueue().idle_stop_s == 900
    monkeypatch.setenv("KARAOKE_IDLE_STOP_MIN", "2")
    assert jobs.SongQueue().idle_stop_s == 120


def test_stop_on_request(home):
    runner = Spy()
    q = queue(runner)
    q.request_stop()
    q.run_pending()
    assert runner.stopped == 1 and q.snapshot()["state"] == "stopped"


def test_draft(home):
    q, song_id = queue(), song(home, lyrics=None)
    q.enqueue_draft(song_id)
    assert status(song_id) == "needs_lyrics" and q.has_draft(song_id)
    q.run_pending()
    folder = library.songs_dir() / song_id
    assert status(song_id) == "needs_lyrics" and not q.has_draft(song_id)
    assert all((folder / name).is_file() for name in ("draft_lyrics.txt", "vocals.flac",
                                                      "instrumental.flac"))


def test_confirming_drops_a_waiting_draft(home):
    runner = Spy()
    q, song_id = queue(runner), song(home)
    draft = q.enqueue_draft(song_id)
    make = q.enqueue_make(song_id)
    assert q.pending() == [make]
    q.run_pending()
    assert runner.ran == [make.name] and job.read_job(draft)["state"] == "created"


@pytest.mark.parametrize("log, want", [
    ("", "Starting the cloud"),
    ("attempt 1 with the colab runner\nstage separate: start\n", "Separating the voice"),
    ("stage separate: done in 4 s\nstage align: start\n... still working, 30 s\n", "Timing the words"),
    ("fake: stage separate\nfake: stage transcribe\n", "Writing a lyrics draft"),
    ("stage doctor: start\n", "Checking the cloud"),
])
def test_stage_of(log, want):
    assert jobs.stage_of(log) == want


def made_job(root, name, state="done", runner="colab", kind="make", stages=("separate", "align"),
             total=80.0, audio=160.0):
    folder = root / name
    (folder / "output").mkdir(parents=True)
    data = {"id": name, "state": state, "runner": runner, "kind": kind, "stages": list(stages),
            "durations": {} if total is None else {"total": total}}
    (folder / "job.json").write_text(json.dumps(data))
    if audio is not None:
        (folder / "output" / "metrics.json").write_text(json.dumps({"audio_seconds": audio}))


def test_history_and_estimate(tmp_path):
    made_job(tmp_path, "a", total=80, audio=160)
    made_job(tmp_path, "b", total=100, audio=100)
    made_job(tmp_path, "c", total=300, audio=100)
    made_job(tmp_path, "d", state="failed")
    made_job(tmp_path, "e", total=None)
    made_job(tmp_path, "f", runner="fake", total=1)
    made_job(tmp_path, "g", stages=("align",), total=9, audio=None)
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "job.json").write_text("{")
    past = jobs.history(tmp_path)
    assert len(past) == 5
    make = ["separate", "align"]
    assert jobs.estimate_seconds(past, "colab", "make", make, 200) == pytest.approx(200.0)
    assert jobs.estimate_seconds(past, "colab", "make", make, None) == pytest.approx(100.0)
    assert jobs.estimate_seconds(past, "colab", "make", ["align"], 200) == pytest.approx(9.0)
    assert jobs.estimate_seconds(past, "colab", "draft", make, 200) is None
    assert jobs.estimate_seconds([], "colab", "make", make, 200) is None

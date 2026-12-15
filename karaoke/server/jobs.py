"""The job queue: one job at a time, with its state in S1's job folders, so a restart loses nothing."""

import json
import os
import re
import statistics
import threading
import time
import traceback
from datetime import UTC, datetime

from karaoke import library
from karaoke.runners import base, job

IDLE_STOP_MIN = 15
LOG_TAIL = 64 * 1024
STAGE = re.compile(r"stage (separate|align|transcribe|doctor)")
STAGE_TEXT = {"separate": "Separating the voice", "align": "Timing the words",
              "transcribe": "Writing a lyrics draft", "doctor": "Checking the cloud"}


def stage_of(log_text):
    found = STAGE.findall(log_text)
    return STAGE_TEXT[found[-1]] if found else "Starting the cloud"


def _json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def all_jobs(jobs_dir=None):
    """(folder, state) of every readable job."""
    root = jobs_dir or library.jobs_dir()
    found = ((path.parent, _json(path)) for path in sorted(root.glob("*/job.json")))
    return [(folder, state) for folder, state in found if state]


def history(jobs_dir):
    """What finished jobs took, for the time estimates."""
    out = []
    for folder, state in all_jobs(jobs_dir):
        total = (state.get("durations") or {}).get("total")
        if state.get("state") == "done" and total:
            out.append({"runner": state.get("runner"), "kind": state.get("kind"),
                        "stages": list(state.get("stages") or []), "total": total,
                        "audio_seconds": _json(folder / "output" / "metrics.json").get("audio_seconds")})
    return out


def estimate_seconds(past, runner, kind, stages, audio_seconds):
    """From recorded runs of the same sort only; None without one."""
    same = [p for p in past if (p["runner"], p["kind"], p["stages"]) == (runner, kind, list(stages))]
    if not same:
        return None
    if audio_seconds and all(p["audio_seconds"] for p in same):
        return statistics.median(p["total"] / p["audio_seconds"] for p in same) * audio_seconds
    return statistics.median(p["total"] for p in same)


def make_stages(song_id):
    """Only the alignment once both stems exist; else None for the default stages."""
    folder = library.songs_dir() / song_id
    return ["align"] if all((folder / name).is_file() for name in job.STEMS) else None


def _now():
    return datetime.now(UTC).isoformat(timespec="microseconds")


def _song_status(kind):
    """The status of a song whose job of this kind waits."""
    return "queued" if kind == "make" else "needs_lyrics"


class SongQueue:
    """Jobs marked `queue: true` in their job.json. Jobs from the command line are never touched."""

    def __init__(self, runner_name=None, idle_stop_s=None, get_runner=base.get_runner, clock=time.monotonic):
        self.runner_name = runner_name or os.environ.get("KARAOKE_RUNNER") or "colab"
        if self.runner_name not in base.NAMES:
            raise ValueError(f"unknown runner: {self.runner_name}")
        if idle_stop_s is None:
            idle_stop_s = float(os.environ.get("KARAOKE_IDLE_STOP_MIN") or IDLE_STOP_MIN) * 60
        self.idle_stop_s = idle_stop_s
        self._get_runner, self._clock = get_runner, clock
        self._runner = None  # made on first use: starting the server never calls the cloud
        self.lock = threading.RLock()  # also held by routes that check, then add
        self._wake = threading.Event()
        self._closing = False
        self.thread = None
        self._state, self._message, self._gpu = "not_started", "", None
        self._paused = self._warming = self._used = False
        self._warm_up_wanted = self._stop_wanted = False
        self._current = None
        self._last_activity = clock()

    @property
    def runner(self):
        if self._runner is None:
            self._runner = self._get_runner(self.runner_name)
        return self._runner

    # Adding work

    def _queue_jobs(self, *states):
        """(folder, state) of the queue's jobs in one of these states, oldest first."""
        found = [(f, s) for f, s in all_jobs() if s.get("queue") is True and s.get("state") in states]
        return sorted(found, key=lambda item: (item[1].get("queued_at", ""), item[0].name))

    def _mark(self, job_dir):
        job.write_job(job_dir, job.read_job(job_dir) | {"queue": True, "queued_at": _now()})

    def enqueue_make(self, song_id, line_starts=None):
        with self.lock:
            job_dir = job.create_job(song_id, "make", self.runner_name, make_stages(song_id))
            if line_starts is not None:
                path = job_dir / "input" / "lyrics.json"
                library.write_json(path, _json(path) | {"line_starts": list(line_starts)})
            # A draft still waiting would set the song back to "needs lyrics", so it is dropped.
            for folder, state in self._queue_jobs("created"):
                if state["song_id"] == song_id and state["kind"] == "draft":
                    job.write_job(folder, state | {"queue": False})
            self._mark(job_dir)
            library.set_status(job.project_path(song_id), "queued")
        self._wake.set()
        return job_dir

    def enqueue_draft(self, song_id):
        with self.lock:
            job_dir = job.create_job(song_id, "draft", self.runner_name)
            self._mark(job_dir)
        self._wake.set()
        return job_dir

    def has_draft(self, song_id):
        return any(s["song_id"] == song_id and s["kind"] == "draft"
                   for _, s in self._queue_jobs("created", "running"))

    def failed_job(self, song_id):
        """The song's newest failed queue job, or None."""
        found = [f for f, s in self._queue_jobs("failed") if s["song_id"] == song_id]
        return found[-1] if found else None

    def retry(self, song_id):
        with self.lock:
            job_dir = self.failed_job(song_id)
            if job_dir is None:
                raise LookupError(f"no failed job for {song_id}")
            state = job.read_job(job_dir)
            job.write_job(job_dir, state | {"state": "created", "error": None, "queued_at": _now()})
            library.set_status(job.project_path(song_id), _song_status(state["kind"]))
            if self._paused:
                self._paused, self._state, self._message = False, "not_started", ""
        self._wake.set()
        return job_dir

    def request_warm_up(self):
        self._warm_up_wanted = True
        self._wake.set()

    def request_stop(self):
        with self.lock:
            if self._current or self._warming:
                raise RuntimeError("busy")
            self._stop_wanted = True
        self._wake.set()

    # Doing work

    def _requeue(self, job_dir, why):
        state = job.read_job(job_dir)
        job.write_job(job_dir, state | {"state": "created", "error": None})
        job.logger(job_dir)(why)
        if state["song_id"]:
            library.set_status(job.project_path(state["song_id"]), _song_status(state["kind"]))

    def recover(self):
        """A job still "running" was cut off when the last server stopped: queue it again."""
        with self.lock:
            for job_dir, _ in self._queue_jobs("running"):
                try:
                    self._requeue(job_dir, "requeued after a restart")
                except (library.ProjectError, OSError):
                    traceback.print_exc()

    def pending(self):
        return [folder for folder, _ in self._queue_jobs("created")]

    def run_next(self):
        """One task in the calling thread; False when there is nothing to do."""
        with self.lock:
            if self._warm_up_wanted:
                self._warm_up_wanted, self._warming = False, True
                task = self._warm_up
            elif self._stop_wanted:
                self._stop_wanted = False
                task = self._stop
            else:
                waiting = [] if self._paused else self._queue_jobs("created")
                if not waiting:
                    return False
                job_dir, state = waiting[0]
                self._begin(job_dir, state)
                task = lambda: self._run(job_dir)  # noqa: E731
        try:
            task()
        finally:
            self._current, self._warming = None, False
            self._last_activity = self._clock()
        return True

    def run_pending(self):
        while self.run_next():
            pass

    def _begin(self, job_dir, state):
        self._current = {"job": job_dir.name, "song_id": state["song_id"], "kind": state["kind"],
                         "dir": job_dir, "began": self._clock()}

    def _pause(self, error):
        self._paused, self._state, self._message = True, "unavailable", str(error)

    def _run(self, job_dir):
        try:
            self._used = True
            job.run_job(job_dir, self.runner)
            self._state, self._message = "ready", ""
        except base.RunnerUnavailable as error:
            self._pause(error)  # the other jobs stay waiting instead of failing one after another
        except job.JobFailed:
            self._state, self._message = "ready", ""  # the job and the song carry the error
            if self._closing:  # cut off by the server stopping, not a real failure
                self._requeue(job_dir, "requeued: Karaoke was closed")
        except Exception as error:  # the worker must not die
            traceback.print_exc()
            state = job.read_job(job_dir)
            if state["state"] == "created":  # never started: do not pick it again and again
                job.write_job(job_dir, state | {"state": "failed", "error": str(error)})

    def _warm_up(self):
        try:
            self._used = True
            self.runner.warm_up()
            job_dir = job.create_job(None, "doctor", self.runner_name)
            self._begin(job_dir, job.read_job(job_dir))
            job.run_job(job_dir, self.runner)
            self._gpu = _json(job_dir / "output" / "doctor.json").get("gpu_name")
            self._paused, self._state, self._message = False, "ready", ""
        except base.RunnerUnavailable as error:
            self._pause(error)
        except Exception as error:
            traceback.print_exc()
            self._state, self._message = "unavailable", f"The cloud check failed: {error}"

    def _stop(self):
        try:
            self.runner.stop()
            self._state, self._message, self._gpu = "stopped", "", None
        except base.RunnerUnavailable as error:
            self._state, self._message = "unavailable", str(error)
        except Exception as error:
            traceback.print_exc()
            self._state, self._message = "unavailable", f"Stopping the cloud failed: {error}"
        self._used = False

    def check_idle(self):
        """Stop the runner once after a while without work."""
        with self.lock:
            if not self._used or self._current or self._warming or self.pending():
                return
            if self._clock() - self._last_activity < self.idle_stop_s:
                return
            self._used = False
        self._stop()

    def start(self):
        self.recover()
        self.thread = threading.Thread(target=self._work, name="karaoke-queue", daemon=True)
        self.thread.start()

    def _work(self):
        while not self._closing:
            try:
                self._wake.clear()
                if not self.run_next():
                    self.check_idle()
                    if not self._closing:  # close() may have set the event before the clear
                        self._wake.wait(5)
            except Exception:  # for example an unreadable disk: try again shortly
                traceback.print_exc()
                self._wake.wait(5)

    def close(self):
        self._closing = True
        self._wake.set()
        if self.thread:
            self.thread.join(2)

    # Looking

    def snapshot(self):
        current, warming = self._current, self._warming
        if warming or (self._warm_up_wanted and not current):
            state = "warming"
        elif current:
            state = "busy"
        else:
            state = "unavailable" if self._paused else self._state
        if current:
            try:
                with open(current["dir"] / "log.txt", "rb") as f:
                    f.seek(max(0, f.seek(0, os.SEEK_END) - LOG_TAIL))
                    log = f.read().decode("utf-8", errors="replace")
            except OSError:
                log = ""
            current = {key: current[key] for key in ("job", "song_id", "kind")} | {
                "stage": stage_of(log), "elapsed_s": max(0.0, self._clock() - current["began"])}
        running = current["job"] if current else None
        return {
            "runner": self.runner_name, "state": state, "message": self._message, "gpu": self._gpu,
            "idle_stop_min": self.idle_stop_s / 60, "current": current,
            "pending": [{"job": f.name, "song_id": s["song_id"], "kind": s["kind"]}
                        for f, s in self._queue_jobs("created") if f.name != running],
        }

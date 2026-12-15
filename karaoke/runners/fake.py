"""No cloud: silent-tone stems and evenly spaced timings, for development and tests."""

import json
import os
from pathlib import Path

import numpy as np
import soundfile as sf

from karaoke.runners.base import JobFailed

RATE = 44100


class FakeRunner:
    name = "fake"

    def run(self, job_dir, log):
        job_dir = Path(job_dir)
        source, output = job_dir / "input", job_dir / "output"
        output.mkdir(exist_ok=True)
        job = json.loads((source / "job.json").read_text(encoding="utf-8"))
        lyrics = source / "lyrics.json"
        lines = json.loads(lyrics.read_text(encoding="utf-8"))["lines"] if lyrics.exists() else []
        count = sum(len(line["words"]) for line in lines)
        duration = 2 + 0.6 * count
        for audio in (*source.glob("source.*"), *source.glob("vocals.flac")):
            try:
                duration = sf.info(audio).duration
            except sf.LibsndfileError:
                log(f"fake: cannot read {audio.name}, using {duration} s")
        for stage in job["stages"]:
            if os.environ.get("KARAOKE_FAKE_FAIL") == stage:
                error = {"stage": stage, "error": "failure requested by KARAOKE_FAKE_FAIL"}
                (output / "error.json").write_text(json.dumps(error), encoding="utf-8")
                raise JobFailed(f"stage {stage}: {error['error']}")
            log(f"fake: stage {stage}")
            self._stage(stage, output, lines, count, duration)

    def _stage(self, stage, output, lines, count, duration):
        if stage == "separate":
            tone = 0.1 * np.sin(2 * np.pi * 220 * np.arange(int(duration * RATE)) / RATE)
            for name in ("vocals.flac", "instrumental.flac"):
                sf.write(output / name, np.column_stack([tone, tone]), RATE, subtype="PCM_16")
        elif stage == "align":
            slot = duration / (count + 1)
            times = iter(range(count))
            timed = []
            for line in lines:
                words = []
                for word in line["words"]:
                    start = next(times) * slot
                    words.append(
                        {"text": word["text"], "start": start, "end": start + 0.8 * slot, "score": 1.0}
                    )
                timed.append({"flagged": False, "words": words})
            (output / "timings.json").write_text(
                json.dumps({"lines": timed}, ensure_ascii=False), encoding="utf-8"
            )
        elif stage == "transcribe":
            (output / "draft_lyrics.txt").write_text("made up draft line\n", encoding="utf-8")
        elif stage == "doctor":
            (output / "doctor.json").write_text(json.dumps({"runner": "fake"}), encoding="utf-8")

    def warm_up(self):
        pass

    def stop(self):
        pass

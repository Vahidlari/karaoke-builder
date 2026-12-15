"""Run the stages of one job: python -m karaoke.engine.main <workdir>."""

import json
import os
import sys
import time
import traceback
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path

from karaoke.engine import align, doctor, separate, transcribe

OUTPUTS = {
    "separate": ["vocals.flac", "instrumental.flac"],
    "align": ["timings.json"],
    "transcribe": ["draft_lyrics.txt"],
    "doctor": ["doctor.json"],
}
STAGES = {"separate": separate.run, "align": align.run, "transcribe": transcribe.run, "doctor": doctor.run}
PACKAGES = ("torch", "torchaudio", "demucs", "openai-whisper")


@dataclass
class Context:
    input_dir: Path
    output_dir: Path
    job: dict
    metrics: dict = field(default_factory=dict)

    def vocals(self):
        made = self.output_dir / "vocals.flac"
        return made if made.exists() else self.input_dir / "vocals.flac"


def _versions():
    found = {"python": sys.version.split()[0]}
    for name in PACKAGES:
        try:
            found[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            found[name] = None
    return found


def _write_json(path, data):
    temp = path.with_name(path.name + ".part")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temp, path)


def run(workdir, stages=None):
    """Return 0, or 1 after writing error.json. Stages whose outputs exist are skipped."""
    stages = stages or STAGES
    workdir = Path(workdir)
    output = workdir / "output"
    output.mkdir(parents=True, exist_ok=True)
    (output / "error.json").unlink(missing_ok=True)
    job = json.loads((workdir / "input" / "job.json").read_text(encoding="utf-8"))
    previous = output / "metrics.json"
    metrics = json.loads(previous.read_text(encoding="utf-8")) if previous.exists() else {}
    context = Context(workdir / "input", output, job, metrics)
    if os.environ.get("KB_SETUP_SECONDS"):
        metrics["setup"] = float(os.environ["KB_SETUP_SECONDS"])
    began = time.monotonic()
    code, name = 0, None
    try:
        for name in job["stages"]:
            done = name in OUTPUTS and all((output / item).exists() for item in OUTPUTS[name])
            if done and name != "doctor":  # doctor always looks at the runtime again
                print(f"stage {name}: already done", flush=True)
                continue
            print(f"stage {name}: start", flush=True)
            start = time.monotonic()
            stages[name](context)
            elapsed = time.monotonic() - start
            if name == "separate":
                elapsed -= metrics.get("decode", 0.0)  # reported on its own
            metrics[name] = round(elapsed, 3)
            print(f"stage {name}: done in {metrics[name]} s", flush=True)
    except Exception as error:
        code = 1
        trace = traceback.format_exc()
        print(trace, flush=True)
        _write_json(output / "error.json", {"stage": name, "error": str(error), "traceback": trace})
    metrics["total"] = round(time.monotonic() - began, 3)
    metrics["versions"] = _versions()
    _write_json(output / "metrics.json", metrics)
    return code


if __name__ == "__main__":
    sys.exit(run(sys.argv[1]))

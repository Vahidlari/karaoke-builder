"""For a stronger machine with the `ml` extra installed. Untested."""

import importlib.util
from pathlib import Path

from karaoke.engine import bundle, colab_bootstrap
from karaoke.runners.base import JobFailed, RunnerUnavailable


class LocalRunner:
    name = "local"

    def run(self, job_dir, log):
        if importlib.util.find_spec("torch") is None:
            raise RunnerUnavailable("needs the ml extra; not for this Mac")
        job_dir = Path(job_dir)
        work = job_dir / "work"
        archive = bundle.build(job_dir)
        code = colab_bootstrap.main(str(archive), root=work, install=False)
        bundle.unpack_result(work / f"{job_dir.name}-result.zip", job_dir / "output")
        if code:
            raise JobFailed(f"the engine failed with exit code {code}")

    def warm_up(self):
        pass

    def stop(self):
        pass

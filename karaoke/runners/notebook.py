"""Manual fallback: build the bundle and tell the user what to do in the browser."""

from pathlib import Path

from karaoke.engine import bundle
from karaoke.runners import job


class NotebookRunner:
    name = "notebook"

    def run(self, job_dir, log):
        job_dir = Path(job_dir)
        archive = bundle.build(job_dir)
        job.write_job(job_dir, job.read_job(job_dir) | {"state": "awaiting_result"})
        log(
            "Next steps:\n"
            "  1. Open notebooks/karaoke_job.ipynb in Colab (File > Upload notebook).\n"
            "  2. Choose a T4 runtime (Runtime > Change runtime type).\n"
            f"  3. Run all, and upload {archive} when asked.\n"
            f"  4. Download result-{job_dir.name}.zip.\n"
            f"  5. Run: uv run python -m karaoke.cli import-result {job_dir.name} <downloaded zip>"
        )

    def warm_up(self):
        pass

    def stop(self):
        pass

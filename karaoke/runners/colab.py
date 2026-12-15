"""Run jobs on a Colab T4 through the `colab` command line tool."""

import shutil
import subprocess
import sys
import time
from pathlib import Path

from karaoke.engine import bundle
from karaoke.runners import job
from karaoke.runners.base import JobFailed, RunnerUnavailable

SESSION = "karaoke"
REMOTE_ROOT = "content"  # unverified: that upload path `content/x` is `/content/x` in the runtime
BOOTSTRAP = Path(bundle.__file__).resolve().parent / "colab_bootstrap.py"
FALLBACK = "Use the notebook instead: rerun with --runner notebook."


def run_command(args, interactive=False, log=None):
    """Return the exit code. Interactive commands keep the terminal, for the sign-in prompt."""
    if interactive:
        return subprocess.run(args).returncode
    process = subprocess.Popen(
        args,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )
    for line in process.stdout:
        (log or print)(line.rstrip("\n"))
    return process.wait()


def find_cli():
    local = Path(sys.executable).parent / "colab"
    return str(local) if local.exists() else shutil.which("colab")


class ColabRunner:
    name = "colab"

    def __init__(self, command=run_command, cli=None):
        self.command = command
        self.cli = cli or find_cli()

    def _call(self, verb, *args, **options):
        if not self.cli:
            raise RunnerUnavailable(f"the colab command is not installed (run uv sync). {FALLBACK}")
        return self.command([self.cli, verb, "-s", SESSION, *args], **options)

    def warm_up(self, log=None):
        if self._call("status", log=log) == 0:
            return
        if self._call("new", "--gpu", "T4", interactive=True):
            raise RunnerUnavailable(
                "could not start a Colab T4 session. Sign in with "
                f"`uv run colab new -s {SESSION} --gpu T4` in your own Terminal. {FALLBACK}"
            )

    def stop(self):
        if self._call("stop"):
            raise RunnerUnavailable("colab stop failed; check `uv run colab sessions`")

    def _step(self, job_dir, name, *args, log):
        began = time.monotonic()
        code = self._call(name, *args, log=log)
        job.add_duration(job_dir, name, time.monotonic() - began)
        return code

    def run(self, job_dir, log):
        job_dir = Path(job_dir)
        name = job_dir.name
        self.warm_up(log)
        archive = bundle.build(job_dir)
        remote_zip = f"{REMOTE_ROOT}/kb_{name}.zip"
        if self._step(job_dir, "upload", str(archive), remote_zip, log=log):
            raise JobFailed("upload failed; see log.txt")
        options = ["-f", str(BOOTSTRAP), "--timeout", "600", "--env", f"KB_JOB_ZIP=/{remote_zip}"]
        failed = self._step(job_dir, "exec", *options, log=log)
        result = job_dir / "result.zip"
        result.unlink(missing_ok=True)
        # Also after a failure: the result then carries error.json and any finished stems.
        remote_result = f"{REMOTE_ROOT}/kb/{name}-result.zip"
        missing = self._step(job_dir, "download", remote_result, str(result), log=log)
        if not missing:
            bundle.unpack_result(result, job_dir / "output")
        if failed:
            raise JobFailed(f"the cloud job failed with exit code {failed}; see log.txt")
        if missing:
            raise JobFailed("download failed; see log.txt")

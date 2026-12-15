"""Standard library only. The one entry point of the colab and notebook runners.

`colab exec` puts its own lines in front of this file, so it must not use `from __future__`.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

ROOT = "/content/kb"
HEARTBEAT = 20
TORCH_INDEX = "https://download.pytorch.org/whl/"
# CUDA 12 has no torchaudio 2.11.1, only 2.11.0. Those wheels need the same CUDA major.minor as torch,
# and are CPython-specific builds that suit torch 2.11.x only.
CUDA12_VERSION = "2.11.0"
CUDA12_TAGS = ("cu126", "cu128", "cu129")


class SetupError(Exception):
    pass


def job_zip_from(argv):
    # In a Colab kernel argv belongs to the kernel, so the environment comes first.
    return os.environ.get("KB_JOB_ZIP") or (argv[1] if len(argv) > 1 else None)


def stream(command, env=None):
    """Run a command, pass its output on, and print a heartbeat so `colab exec` keeps waiting."""
    process = subprocess.Popen(
        command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace"
    )
    finished = threading.Event()

    def beat():
        began = time.monotonic()
        while not finished.wait(HEARTBEAT):
            print(f"... still working, {time.monotonic() - began:.0f} s", flush=True)

    threading.Thread(target=beat, daemon=True).start()
    try:
        for line in process.stdout:
            print(line, end="", flush=True)
        return process.wait()
    finally:
        finished.set()


def installed_torch():
    """(version, CUDA version) of the runtime's torch, or (None, None). Never raises."""
    code = "import torch; print(torch.__version__); print(torch.version.cuda or '')"
    try:
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
        version, cuda = done.stdout.split("\n")[:2]
    except (OSError, subprocess.SubprocessError, ValueError):
        return None, None
    return version, cuda or None


def plan_install(requirements, torch_version, cuda):
    """The `pip install` argument lists that keep the runtime's torch when it meets the pin, and a note.

    torchaudio refuses to import when its CUDA version does not fit torch's: the major version for the
    PyPI build (CUDA 13), major and minor for the CUDA 12 builds.
    """
    pins = list(requirements)
    if torch_version is None:
        return [pins], "no working torch found: installing the pins"
    release = tuple(int(part) for part in re.match(r"(\d+)\.(\d+)", torch_version).groups())
    if cuda is None:
        return [pins], f"torch {torch_version} has no CUDA (not a GPU runtime): installing the pins"
    major, minor = (int(part) for part in cuda.split(".")[:2])
    if major == 12:
        return _plan_cuda12(pins, torch_version, release, minor)
    if major != 13:
        raise SetupError(
            f"torch {torch_version} uses CUDA {cuda}, and no torchaudio build is known for it. "
            "Nothing was installed."
        )
    if release < (2, 11):
        return [pins], f"torch {torch_version} is older than the pin: pip replaces it (a large download)"
    note = f"keeping torch {torch_version} (CUDA {cuda}), torchaudio from PyPI"
    return [_with_torch(pins, torch_version)], note


def _with_torch(pins, version):
    """Name the torch version exactly, so pip fails rather than replace it."""
    return [f"torch=={version}" if re.match(r"torch(?![a-z])", pin) else pin for pin in pins]


def _plan_cuda12(pins, torch_version, release, minor):
    others = [pin for pin in pins if not pin.startswith("torchaudio")]
    tag = f"cu12{minor}"
    if release == (2, 11) and tag in CUDA12_TAGS:
        audio = f"torchaudio=={CUDA12_VERSION}+{tag}"
        note = (
            f"keeping torch {torch_version}. There is no 2.11.1 torchaudio for CUDA 12, "
            f"so {audio} is installed instead of the pin."
        )
        first = ["--no-deps", "--index-url", TORCH_INDEX + tag, audio]
        return [first, _with_torch(others, torch_version)], note
    tag = "cu126" if minor < 8 else "cu128"
    version = f"{CUDA12_VERSION}+{tag}"
    pair = [f"torch=={version}", f"torchaudio=={version}"]
    note = (
        f"torch {torch_version} has no matching torchaudio: replacing it with {' and '.join(pair)}, "
        "instead of the pin. This is a large download."
    )
    return [["--index-url", TORCH_INDEX + tag, *pair], _with_torch(others, version)], note


def setup(requirements):
    """Install what the job needs. Returns an exit code, or raises SetupError."""
    try:
        stream(["nvidia-smi"])  # for the log only
    except OSError as error:
        print(f"nvidia-smi not available: {error}", flush=True)
    version, cuda = installed_torch()
    print(f"installed before setup: torch {version}, CUDA {cuda}", flush=True)
    if not shutil.which("ffmpeg"):
        for command in (["apt-get", "update", "-q"], ["apt-get", "install", "-y", "-q", "ffmpeg"]):
            code = stream(command)
            if code:
                return code
    if requirements:
        commands, note = plan_install(requirements, version, cuda)
        print(note, flush=True)
        for arguments in commands:
            code = stream([sys.executable, "-m", "pip", "install", "-q", *arguments])
            if code:
                return code
    reports = (
        "import torch; print('torch', torch.__version__, 'cuda', torch.version.cuda, "
        "'gpu', torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)",
        "import torchaudio; print('torchaudio', torchaudio.__version__)",
    )
    codes = [stream([sys.executable, "-c", report]) for report in reports]
    return next((code for code in codes if code), 0)


def main(job_zip, root=ROOT, install=True):
    """Unzip, set up, run the engine, zip the output. Returns the exit code."""
    root = Path(root)
    with zipfile.ZipFile(job_zip) as zf:
        job = json.loads(zf.read("input/job.json"))
        workdir = root / job["id"]
        shutil.rmtree(workdir / "karaoke", ignore_errors=True)
        zf.extractall(workdir)
    path = os.pathsep.join(filter(None, [str(workdir), os.environ.get("PYTHONPATH")]))
    env = os.environ | {"PYTHONPATH": path}
    began = time.monotonic()
    code, reason = 0, None
    if install:
        try:
            code = setup(job.get("cloud_requirements"))
        except SetupError as error:
            code, reason = 1, str(error)
            print(reason, flush=True)
        env["KB_SETUP_SECONDS"] = f"{time.monotonic() - began:.3f}"
    output = workdir / "output"
    output.mkdir(exist_ok=True)
    if code:
        error = {"stage": "setup", "error": reason or f"setup failed with exit code {code}"}
        (output / "error.json").write_text(json.dumps(error), encoding="utf-8")
    else:
        code = stream([sys.executable, "-u", "-m", "karaoke.engine.main", str(workdir)], env=env)
    with zipfile.ZipFile(root / f"{job['id']}-result.zip", "w") as zf:
        for path in sorted(output.iterdir()):
            if path.is_file() and path.suffix != ".part":
                zf.write(path, f"output/{path.name}")
    return code


if __name__ == "__main__":
    sys.exit(main(job_zip_from(sys.argv)))

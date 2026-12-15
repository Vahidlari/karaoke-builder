"""The runner interface: a job folder with input goes in, its output folder is filled."""

from collections.abc import Callable
from typing import Protocol

NAMES = ("colab", "notebook", "local", "fake")


class JobFailed(Exception):
    pass


class RunnerUnavailable(Exception):
    pass


class Runner(Protocol):
    name: str

    def run(self, job_dir, log: Callable[[str], None]) -> None:
        """Raise JobFailed or RunnerUnavailable."""

    def warm_up(self) -> None: ...

    def stop(self) -> None: ...


def get_runner(name):
    if name == "fake":
        from karaoke.runners.fake import FakeRunner as runner
    elif name == "colab":
        from karaoke.runners.colab import ColabRunner as runner
    elif name == "notebook":
        from karaoke.runners.notebook import NotebookRunner as runner
    elif name == "local":
        from karaoke.runners.local import LocalRunner as runner
    else:
        raise ValueError(f"unknown runner: {name}")
    return runner()

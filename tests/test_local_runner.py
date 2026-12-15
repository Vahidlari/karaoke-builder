import importlib.util

import pytest

from karaoke.runners import base


def test_local_needs_the_ml_extra(tmp_path, monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: None)
    with pytest.raises(base.RunnerUnavailable, match="ml extra"):
        base.get_runner("local").run(tmp_path, print)

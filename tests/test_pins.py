import re
import tomllib
from pathlib import Path

from karaoke.engine import pins

PROJECT = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text())["project"]
ML = {"torch", "torchaudio", "demucs", "openai-whisper", "librosa"}


def names(specs):
    return {re.split(r"[<>=!~\[; ]", s, maxsplit=1)[0].lower() for s in specs}


def test_cloud_requirements_equal_ml_extra():
    assert pins.CLOUD_REQUIREMENTS == PROJECT["optional-dependencies"]["ml"]


def test_no_ml_in_base_dependencies():
    assert not names(PROJECT["dependencies"]) & ML

import json
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

from karaoke.engine import doctor, main


@pytest.fixture
def cloud(monkeypatch, tmp_path):
    """Stand-ins for the ML modules; nothing real is imported."""
    torch, torchaudio = MagicMock(), MagicMock()
    torch.__version__, torch.version.cuda = "x", "13.0"
    torch.cuda.is_available.return_value = True
    torch.cuda.get_device_name.return_value = "stub gpu"
    torchaudio.__version__ = "y"
    torchaudio.pipelines.MMS_FA.get_dict.return_value = {"-": 0}
    demucs = ModuleType("demucs")
    pretrained = ModuleType("demucs.pretrained")
    pretrained.REMOTE_ROOT = tmp_path
    modules = {"torch": torch, "torchaudio": torchaudio, "whisper": MagicMock(), "demucs": demucs,
               "demucs.api": ModuleType("demucs.api"), "demucs.pretrained": pretrained}
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(doctor.metadata, "version", lambda name: "z")
    return SimpleNamespace(torch=torch, torchaudio=torchaudio, context=main.Context(tmp_path, tmp_path, {}))


def report(cloud):
    return json.loads((cloud.context.output_dir / "doctor.json").read_text())


def test_doctor_exercises_align_cuda_and_imports(cloud):
    doctor.run(cloud.context)
    assert cloud.torchaudio.functional.forced_align.call_count == 1
    assert cloud.torch.zeros.call_args.args[0] == (1, 5, 29)
    assert cloud.torch.ones.call_args.kwargs == {"device": "cuda"}
    checks = report(cloud)["checks"]
    assert checks == dict.fromkeys(["forced_align_call", "cuda_op", "import_whisper", "import_demucs_api"],
                                   "ok")


@pytest.mark.parametrize("broken", ["forced_align_call", "cuda_op", "import_whisper", "import_demucs_api"])
def test_doctor_writes_the_report_then_fails(cloud, monkeypatch, broken):
    if broken == "forced_align_call":
        cloud.torchaudio.functional.forced_align.side_effect = RuntimeError("no kernel")
    elif broken == "cuda_op":
        cloud.torch.ones.side_effect = RuntimeError("bad driver")
    else:
        name = "whisper" if broken == "import_whisper" else "demucs.api"
        monkeypatch.setitem(sys.modules, name, None)
    with pytest.raises(RuntimeError, match=broken):
        doctor.run(cloud.context)
    assert report(cloud)["checks"][broken] != "ok"

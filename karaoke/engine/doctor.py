"""Check the cloud runtime before any song is uploaded."""

import importlib
import json
import shutil
from importlib import metadata

from karaoke.engine.romanize import MMS_LABELS


def _attempt(check):
    try:
        check()
    except Exception as error:  # every failure goes into the report
        return f"{type(error).__name__}: {error}"
    return "ok"


def run(context):
    import torch
    import torchaudio
    from demucs.pretrained import REMOTE_ROOT

    cuda = torch.cuda.is_available()
    pipeline = getattr(torchaudio.pipelines, "MMS_FA", None)
    labels = pipeline.get_dict() if pipeline else None
    def forced_align_call():
        # On the CPU, as the align stage calls it: 1 batch, 5 frames, 29 labels.
        log_probs = torch.zeros((1, 5, len(MMS_LABELS))).log_softmax(-1)
        targets = torch.tensor([[1, 2]], dtype=torch.int32)
        torchaudio.functional.forced_align(log_probs, targets, blank=0)

    checks = {
        "forced_align_call": _attempt(forced_align_call),
        "cuda_op": _attempt(lambda: torch.ones(2, device="cuda").sum().item()),
        "import_whisper": _attempt(lambda: importlib.import_module("whisper")),
        "import_demucs_api": _attempt(lambda: importlib.import_module("demucs.api")),
    }
    report = {
        "checks": checks,
        "torch": torch.__version__,
        "torchaudio": torchaudio.__version__,
        "cuda_build": torch.version.cuda,
        "cuda_available": cuda,
        "gpu_name": torch.cuda.get_device_name(0) if cuda else None,
        "forced_align": hasattr(torchaudio.functional, "forced_align"),
        "mms_fa": pipeline is not None,
        "mms_dict": labels,
        "labels_match": labels is not None and sorted(labels, key=labels.get) == list(MMS_LABELS),
        "ffmpeg": shutil.which("ffmpeg"),
        "demucs": metadata.version("demucs"),
        "htdemucs_ft_listed": (REMOTE_ROOT / "htdemucs_ft.yaml").exists(),
    }
    print(json.dumps(report, indent=1), flush=True)
    (context.output_dir / "doctor.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    failed = [f"{name} ({result})" for name, result in checks.items() if result != "ok"]
    if failed:
        raise RuntimeError(f"doctor checks failed: {', '.join(failed)}")

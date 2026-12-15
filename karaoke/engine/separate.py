"""Voice and music separation with htdemucs_ft."""

import os
import subprocess
import time

import numpy as np
import soundfile as sf

RATE = 44100


def decode(source):
    """Any audio file to float32 stereo at 44.1 kHz, through ffmpeg."""
    command = ["ffmpeg", "-v", "error", "-i", str(source), "-f", "f32le", "-ac", "2", "-ar", str(RATE), "-"]
    done = subprocess.run(command, capture_output=True)
    if done.returncode:
        raise RuntimeError(f"ffmpeg failed: {done.stderr.decode(errors='replace')}")
    return np.frombuffer(done.stdout, dtype=np.float32).reshape(-1, 2)


def write_flac(path, audio):
    temp = path.with_name(path.name + ".part")
    sf.write(temp, np.clip(audio, -1.0, 1.0), RATE, format="FLAC", subtype="PCM_16")
    os.replace(temp, path)


def run(context):
    import torch
    from demucs.api import Separator

    sources = sorted(context.input_dir.glob("source.*"))
    if not sources:
        raise RuntimeError("the job has no source audio")
    if not torch.cuda.is_available():
        raise RuntimeError("no GPU: choose a T4 runtime")
    context.metrics.update(device="cuda", gpu_name=torch.cuda.get_device_name(0))
    start = time.monotonic()
    audio = decode(sources[0])
    context.metrics["decode"] = round(time.monotonic() - start, 3)
    context.metrics["audio_seconds"] = round(len(audio) / RATE, 3)

    separator = Separator(model="htdemucs_ft", device="cuda")
    if separator.samplerate != RATE:
        raise RuntimeError(f"unexpected model sample rate {separator.samplerate}")
    _, stems = separator.separate_tensor(torch.from_numpy(audio.T.copy()), RATE)
    vocals = stems.pop("vocals")
    instrumental = sum(stems.values())
    write_flac(context.output_dir / "vocals.flac", vocals.cpu().numpy().T)
    write_flac(context.output_dir / "instrumental.flac", instrumental.cpu().numpy().T)

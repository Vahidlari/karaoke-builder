"""Draft lyrics from the vocals with Whisper. The Mac normalizes the text when it applies the result."""

import os

import soundfile as sf


def run(context):
    import torch
    import torchaudio
    import whisper

    audio, rate = sf.read(context.vocals(), dtype="float32", always_2d=True)
    waveform = torchaudio.functional.resample(torch.from_numpy(audio.mean(axis=1)), rate, 16000)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = whisper.load_model("large-v3", device=device)
    result = model.transcribe(waveform.numpy(), language=context.job["language"])
    text = "".join(f"{segment['text'].strip()}\n" for segment in result["segments"])
    temp = context.output_dir / "draft_lyrics.txt.part"
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, context.output_dir / "draft_lyrics.txt")

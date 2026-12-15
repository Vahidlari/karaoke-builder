"""Forced alignment of the lyrics on the vocals with torchaudio's MMS_FA model."""

import json
import os

import soundfile as sf

from karaoke.engine import align_core as core


def _emission(model, waveform, device):
    """Log probabilities for the whole song, computed in chunks of at most 30 s."""
    import torch

    pieces = []
    for start, stop, skip, keep in core.plan_chunks(waveform.shape[1]):
        with torch.inference_mode():
            output, _ = model(waveform[:, start:stop].to(device))
        output = output[0, skip:] if keep is None else output[0, skip : skip + keep]
        pieces.append(output.cpu())
    return torch.cat(pieces)


def _aligner(emission, dictionary):
    import torch
    import torchaudio

    ratio = core.HOP / core.SAMPLE_RATE

    def align_window(groups, start, end):
        first = max(0, int(start / ratio))
        frames = emission[first : int(end / ratio) + 1]
        targets = []
        for number, words in enumerate(groups):
            if number:
                targets.append("*")
            targets.extend(token for word in words for token in word)
        ids = torch.tensor([[dictionary[t] for t in targets]], dtype=torch.int32)
        labels, scores = torchaudio.functional.forced_align(frames[None], ids, blank=dictionary["-"])
        merged = torchaudio.functional.merge_tokens(labels[0], scores[0].exp(), blank=dictionary["-"])
        spans = [(s.start, s.end, s.score) for s in merged if s.token != dictionary["*"]]
        counts = [len(word) for words in groups for word in words]
        return core.spans_to_words(counts, spans, ratio, first * ratio)

    return align_window


def run(context):
    import torch
    import torchaudio

    data = json.loads((context.input_dir / "lyrics.json").read_text(encoding="utf-8"))
    audio, rate = sf.read(context.vocals(), dtype="float32", always_2d=True)
    duration = len(audio) / rate
    waveform = torch.from_numpy(audio.mean(axis=1))[None]
    waveform = torchaudio.functional.resample(waveform, rate, core.SAMPLE_RATE)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    context.metrics.setdefault("audio_seconds", round(duration, 3))
    context.metrics.setdefault("device", device)
    bundle = torchaudio.pipelines.MMS_FA
    model = bundle.get_model(with_star=True).to(device).eval()
    emission = _emission(model, waveform, device)
    lines = core.align_song(
        data["lines"], duration, _aligner(emission, bundle.get_dict()), data.get("line_starts")
    )
    temp = context.output_dir / "timings.json.part"
    temp.write_text(json.dumps({"lines": lines}, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, context.output_dir / "timings.json")

"""Cloud packages. Must equal the `ml` extra in pyproject.toml."""

CLOUD_REQUIREMENTS = [
    "torch>=2.11",
    "torchaudio==2.11.1",
    "demucs==4.1.0",
    "openai-whisper==20250625",
    "librosa>=0.10",
]

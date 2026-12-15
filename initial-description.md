# Karaoke Maker — Project Brief

Desktop app that takes a song file (often **Persian/Farsi**) and produces a karaoke video clip:
instrumental audio + lyrics highlighted word-by-word (or syllable-by-syllable) with accurate timing.

## Core principle
Timing must be near-perfect. Fully automatic ASR on sung Persian is not reliable, so the design is
**semi-automatic**: correct lyric text + forced alignment + signal-based refinement + a fast manual
timing editor.

## Pipeline
1. **Decode** – ffmpeg → 44.1 kHz WAV.
2. **Source separation** – Demucs `htdemucs_ft` (default). Keep behind an interface so BS-RoFormer /
   MelBand-RoFormer can be swapped in later. Outputs: `vocals.wav`, `instrumental.wav`.
3. **Lyrics text**
   - Preferred: user pastes real lyrics.
   - Fallback: Whisper large-v3 on the *vocal stem only* (language=fa) → draft for user to correct.
4. **Persian text normalization**
   - Arabic ي/ك → Persian ی/ک; strip tatweel and optional diacritics.
   - Preserve ZWNJ (U+200C, half-space, e.g. می‌خوام) — never split a word on it.
   - Tokenize into lines → words → (optional) syllables. Short vowels are unwritten, so syllable
     splitting needs a rules engine or dictionary; word-level highlighting is the v1 target.
5. **Forced alignment** (CTC)
   - torchaudio MMS forced aligner on uroman-romanized text, or a Persian wav2vec2/XLS-R CTC model.
   - Align romanized tokens, map timestamps back to original Persian words.
   - Align **line by line** within rough windows (not the whole song at once) — handles repeated
     choruses and long instrumental gaps.
6. **Timing refinement (DSP on vocal stem)**
   - Snap word starts to nearest vocal onset (librosa onset detection).
   - Extend word ends while vocal energy / pitch (pYIN or CREPE) persists — CTC under-estimates
     sustained sung notes.
   - Detect instrumental gaps → show countdown before each verse.
7. **Timing editor UI** (essential)
   - Waveform of vocal stem, draggable word boundaries, ±10 ms nudge, shift-all ±100 ms.
   - "Tap to time": user taps a key on each word during playback.
   - Playback at 0.75x.
8. **Render**
   - v1: export ASS subtitles with `\kf` karaoke tags, burn in with ffmpeg + libass (HarfBuzz shaping).
     Verify RTL wipe direction; if wrong, fall back to per-word color change.
   - v2: custom renderer (Skia or Qt + HarfBuzz) with right-to-left clip-mask wipe, frames piped to ffmpeg.
   - Mix: instrumental + optional low-volume guide vocal. Output MP4 (1080p default).

## Stack
- Python core: PyTorch, demucs, torchaudio, librosa, ffmpeg (subprocess).
- UI: PySide6 (Qt). Alternative: Tauri frontend + Python sidecar.
- Packaging: PyInstaller; models downloaded on first run; GPU (CUDA/MPS) if available, CPU fallback.

## Project file (single source of truth)
JSON per song, e.g.:
```json
{
  "source": "song.mp3",
  "stems": {"vocals": "vocals.wav", "instrumental": "instrumental.wav"},
  "language": "fa",
  "lines": [
    {"words": [{"text": "سلام", "start": 12.34, "end": 12.91}]}
  ]
}
```
Every stage reads/writes this file so re-rendering never requires re-running separation/alignment.

## Suggested module layout
```
karaoke/
  io/decode.py          # ffmpeg wrappers
  separation/           # base interface + demucs impl
  lyrics/normalize_fa.py
  lyrics/asr.py         # Whisper fallback
  align/ctc_align.py    # MMS / wav2vec2 forced alignment
  align/refine.py       # onset snapping, sustain extension, gap detection
  render/ass_export.py
  render/ffmpeg_mux.py
  ui/                   # PySide6 app, waveform timeline editor
  project.py            # JSON project model
tests/
```

## Known pitfalls
- Residual reverb in the vocal stem blurs word boundaries.
- Backing vocals can confuse alignment; consider lead/back vocal separation models later.
- Repeated choruses → always align per line.

## Suggested build order
1. CLI: decode → separate → align (pasted lyrics) → ASS → MP4. Test on 3–5 Persian songs.
2. Add refinement (onset snap, sustain extension); measure timing error against hand-timed songs.
3. Add PySide6 timing editor.
4. Whisper fallback, packaging, custom RTL renderer.
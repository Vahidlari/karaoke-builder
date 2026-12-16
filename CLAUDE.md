# Karaoke Builder

Turns a song (often Persian) into a karaoke video. Brief: `initial-description.md`.
Master plan: `docs/plan/master-plan.md`.

## Deadline
Songs must be ready for 2026-12-24. Feature freeze 2026-12-21.

## Hard constraints
- This Mac: M1, 8 GB RAM, under 10 GB free disk. Never install PyTorch or model weights on it.
- Heavy compute runs on a free cloud (Colab first). No paid services without the user's say-so.
- Never commit audio, video, stems, song lyrics, or credentials.
- Never invent a measurement or result. Missing input or unreachable service: report `BLOCKED:`.

## How work is done
- No separate spikes; the user tests by hand. Order: `/design-session`, `/arch-session`, `/derive-plan`, then `/build-step <ids>`.
- The user approves every step plan before implementation.
- Work and commit directly on `main`; do not create branches. Never push unless asked.
- Disk state wins over progress lines.

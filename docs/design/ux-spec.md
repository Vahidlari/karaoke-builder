# UX spec — Karaoke Builder

**Status:** Approved 2026-12-15

## Goal
Prepare karaoke songs on the Mac and play them from the same app on a TV on 2026-12-24.
About 90% of songs are prepared in advance; a few are added on the night.

## Users
- **Host:** adds songs, fixes timing, runs the player.
- **Singers:** young guests, all can read Persian script. They watch the TV and may follow on their phones.
- Songs are mostly Persian, occasionally German or English.

## Flow
    Add song → check lyrics → process (background) → fix timing → play

## Screens

### 1. Song list
    [+ Add song]
    Song A   Ready          [Play] [Fix timing]
    Song B   Separating…    about 6 min left
    Song C   Needs lyrics   [Find] [Paste]
    Song D   Not fixed yet  [Play line by line] [Fix timing]

### 2. Add song
    [ Paste YouTube link or drop an audio file ]
    Title · Artist · Language (guessed, editable)
    [ found lyrics, editable ]
    [ Looks right – make karaoke ]

### 3. Fix timing
    [0.75×] [▶]
    waveform of the voice with word boundaries
    line list: ok / looks wrong [Tap it again]
Tap the space bar per word; drag or nudge (±10 ms) a word; shift everything (±100 ms).
Taps snap to where the voice starts.
Selected line: edit its words, add a line before or after, delete it, duplicate it (or a range,
Shift-click) at the play position. The line bar above the words changes the line's length.
Wheel, swipe or drag on the waveform scrolls the timeline.
Text direction: auto (by language), right to left or left to right, saved with the song.

### 4. TV player (full screen)
    current line, filling word by word
    next line
    countdown 3 · 2 · 1 (a draining ring) after pauses of 5 s or more; per line on/off in Fix timing
    Singer's voice slider · QR code for phones   (auto-hide)

### 5. Phone page
Current and next line with the TV's highlighting and countdown, following the Mac. Read-only.
QR code on the TV's start screen; Q shows or hides it.

## Decisions
- **UX1** The TV is the main screen. Rejected: phones only.
- **UX2** Guests follow the lyrics on their phones over the home Wi-Fi (built last, dropped if late).
  Rejected: phones as microphones; song requests from phones.
- **UX3** A song added on the night may take up to 20 minutes to process.
- **UX4** Lyrics show in the song's own script (Persian RTL; German and English LTR). No Finglish line.
- **UX5** Input is a YouTube / YouTube Music link; a local audio file is the backup.
  Downloading breaks YouTube's terms of service; for private use only, nothing is re-uploaded.
- **UX6** Lyrics check is one screen. Lookup order: LRCLIB, then web search and paste, then a transcription
  draft. Rejected: lyrics written from memory by an LLM (invents lines).
- **UX7** Only the host adds songs, on the Mac.
- **UX8** Word-by-word highlighting with accurate timing is the normal mode. Accuracy comes from the fixes.
- **UX9** Fixing one song takes at most 15 minutes; only wrong parts, with a full tap-through as fallback.
- **UX10** A slider (and arrow keys) changes the original singer's volume during playback. Default: off.
- **UX11** The app is the player. No video files are made. Rejected: MP4 export (not needed, extra work).
  This departs from the brief, which asked for a video clip.
- **UX12** A new song not yet fixed offers two choices: fix now, or play line by line.
- **UX13** Prepared songs play without internet.

## When things fail
| Failure | Behaviour |
|---|---|
| No free cloud GPU | Retry or use the notebook fallback; or tap timing by hand over the original song (no voice slider). |
| No lyrics found | Paste them, or use the transcription draft. |
| Automatic timing poor | Lines are flagged; tap them again, or play line by line. |
| Download fails | Drop in an audio file. |

## Scope for 2026-12-24
**In:** link or file input, lyrics lookup and check, vocal removal, automatic timing, timing fixes, TV player
with voice slider and countdown, phones following the lyrics (last).

**Later or dropped:** guests adding songs, video export, fancy backgrounds and effects, other computers.

## Unverified, checked by hand during the build
- How many of the chosen Persian songs does LRCLIB have?
- How long does one song take on the free cloud?
- Does the TV need an audio/lyrics sync offset over HDMI?

"""Alignment logic without torch: spans to word times, line windows, ordering and flags.

A word time is (start, end, score) in seconds, or None when nothing could be aligned.
"""

SAMPLE_RATE = 16000
HOP = 320  # wav2vec2 samples per emission frame
CHUNK_CORE = 26 * SAMPLE_RATE
CHUNK_CONTEXT = 2 * SAMPLE_RATE
# Unmeasured defaults. Retune after the first real song.
LOW_SCORE = 0.2  # a line is flagged when a word's mean token probability is below this
PAD = 0.5  # seconds added around a line window


def plan_chunks(samples):
    """(start, stop, frames to skip, frames to keep or None) covering the audio once."""
    chunks = []
    core = 0
    while True:
        start = max(0, core - CHUNK_CONTEXT)
        stop = core + CHUNK_CORE + CHUNK_CONTEXT
        skip = (core - start) // HOP
        if stop >= samples:
            chunks.append((start, samples, skip, None))
            return chunks
        chunks.append((start, stop, skip, CHUNK_CORE // HOP))
        core += CHUNK_CORE


def spans_to_words(token_counts, spans, ratio, offset):
    """`spans` are (start_frame, end_frame, score), one per token, in word order."""
    if len(spans) != sum(token_counts):
        raise ValueError(f"expected {sum(token_counts)} token spans, got {len(spans)}")
    words, at = [], 0
    for count in token_counts:
        own = spans[at : at + count]
        at += count
        if not own:
            words.append(None)
            continue
        score = sum(s[2] for s in own) / len(own)
        words.append((offset + own[0][0] * ratio, offset + own[-1][1] * ratio, score))
    return words


def interpolate(words, start, end):
    """Fill missing words evenly between their neighbours (or the window edges), with score 0."""
    out, i = list(words), 0
    while i < len(out):
        if out[i] is not None:
            i += 1
            continue
        j = i
        while j < len(out) and out[j] is None:
            j += 1
        left = out[i - 1][1] if i else start
        right = max(left, out[j][0] if j < len(out) else end)
        step = (right - left) / (j - i)
        for k in range(i, j):
            out[k] = (left + step * (k - i), left + step * (k - i + 1), 0.0)
        i = j
    return out


def windows_from_line_starts(line_starts, duration):
    ends = [*line_starts[1:], duration - PAD]
    return [
        (max(0.0, min(s - PAD, duration)), max(0.0, min(e + PAD, duration)))
        for s, e in zip(line_starts, ends, strict=True)
    ]


def windows_from_pass1(line_words, duration):
    """Windows from the whole-song pass. A line without times spans the gap between its neighbours."""
    spans = []
    for words in line_words:
        known = [w for w in words if w is not None]
        spans.append((known[0][0], known[-1][1]) if known else None)
    windows = []
    for i, span in enumerate(spans):
        if span is None:
            before = next((s[1] for s in reversed(spans[:i]) if s), 0.0)
            after = next((s[0] for s in spans[i + 1 :] if s), duration)
            span = (before, max(before, after))
        windows.append((max(0.0, span[0] - PAD), min(duration, span[1] + PAD)))
    return windows


def enforce_order(lines, duration):
    """Monotonic word times inside the song, each end clipped to the next start."""
    flat, previous = [], 0.0
    for words in lines:
        for start, end, score in words:
            start = min(max(start, previous), duration)
            end = min(max(end, start), duration)
            previous = start
            flat.append([start, end, score])
    for word, following in zip(flat, flat[1:], strict=False):
        word[1] = min(word[1], following[0])
    iterator = iter(flat)
    return [[tuple(next(iterator)) for _ in words] for words in lines]


def align_song(lines, duration, align_window, line_starts=None):
    """Two-pass alignment.

    `lines` are {"words": [{"text", "tokens"}]}. `align_window(groups, start, end)` takes lines of word
    token lists and returns one word time per word, in absolute seconds.
    """
    tokens = [[word["tokens"] for word in line["words"]] for line in lines]
    if line_starts and len(line_starts) == len(lines) and None not in line_starts:
        windows = windows_from_line_starts(line_starts, duration)
    elif any(any(line) for line in tokens):
        flat = iter(align_window(tokens, 0.0, duration))
        windows = windows_from_pass1([[next(flat) for _ in line] for line in tokens], duration)
    else:  # nothing to align, for example digits only: share the song between the lines
        step = duration / max(len(lines), 1)
        windows = [(i * step, (i + 1) * step) for i in range(len(lines))]

    timed, failures, last_error = [], 0, None
    for number, (line, (start, end)) in enumerate(zip(tokens, windows, strict=True), 1):
        words = [None] * len(line)
        if any(line):
            try:
                words = align_window([line], start, end)
            except Exception as error:  # one bad line must not lose the song
                failures, last_error = failures + 1, error
                print(f"line {number} could not be aligned: {error}", flush=True)
        timed.append(interpolate(words, start, end))
    if failures and failures == sum(1 for line in tokens if any(line)):
        raise RuntimeError("no line could be aligned") from last_error

    out = []
    for line, words in zip(lines, enforce_order(timed, duration), strict=True):
        out.append(
            {
                "flagged": any(score < LOW_SCORE for _, _, score in words),
                "words": [
                    {"text": word["text"], "start": round(s, 3), "end": round(e, 3), "score": round(p, 4)}
                    for word, (s, e, p) in zip(line["words"], words, strict=True)
                ],
            }
        )
    return out

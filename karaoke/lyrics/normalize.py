"""Lyric text normalization and word splitting for fa, de and en."""

import re
import unicodedata

ZWNJ = "\u200c"
_DROP = dict.fromkeys(map(ord, "\ufeff\u200e\u200f"))
_PERSIAN = str.maketrans({"ي": "ی", "ك": "ک"})
# Tatweel, the harakat U+064B..U+0652 and the superscript alef U+0670.
_PERSIAN.update(dict.fromkeys([0x0640, *range(0x064B, 0x0653), 0x0670]))


def _words(line, lang):
    words = line.split()  # never splits on ZWNJ: it is not whitespace
    if lang == "fa":
        words = [re.sub(f"{ZWNJ}+", ZWNJ, w).strip(ZWNJ) for w in words]
    return [w for w in words if w]


def normalize_text(text, lang):
    """Normalize text, keeping the line breaks."""
    text = unicodedata.normalize("NFC", text.translate(_DROP))
    if lang == "fa":
        text = text.translate(_PERSIAN)
    return "\n".join(" ".join(_words(line, lang)) for line in text.splitlines())


def tokenize(text, lang):
    """Lines of words; empty lines are dropped."""
    return [line.split() for line in normalize_text(text, lang).split("\n") if line]

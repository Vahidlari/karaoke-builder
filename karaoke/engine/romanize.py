"""Romanize words into MMS aligner labels. Runs on the Mac when the job is built."""

from functools import lru_cache

# torchaudio 2.11.1 MMS_FA labels; "-" is the blank and "*" the star. `doctor` compares these.
MMS_LABELS = tuple("-aienoutsrmkldghybpwcvjzf'qx*")
_UROMAN_CODES = {"fa": "fas", "de": "deu", "en": "eng"}
_ALLOWED = frozenset(MMS_LABELS) - {"-", "*"}


@lru_cache(maxsize=1)
def _uroman():
    import uroman

    return uroman.Uroman()


def romanize(words, lang):
    """One list of labels per word; empty when the word has no letters."""
    out = []
    for word in words:
        text = _uroman().romanize_string(word, lcode=_UROMAN_CODES[lang]).lower()
        tokens = [c for c in text if c in _ALLOWED]
        out.append(tokens if any(c.isalpha() for c in tokens) else [])
    return out

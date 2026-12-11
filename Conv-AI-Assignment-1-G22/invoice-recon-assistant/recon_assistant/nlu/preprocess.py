"""Text normalisation applied before entity extraction and intent classification.

Owner: Member 1 (NLU).
"""
from __future__ import annotations

import re
import unicodedata

MAX_INPUT_CHARS = 500

_QUOTES = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"}
_CONTRACTIONS = {"what's": "what is", "it's": "it is", "can't": "cannot", "don't": "do not",
                 "didn't": "did not", "isn't": "is not", "wasn't": "was not", "i'm": "i am",
                 "that's": "that is", "we've": "we have", "couldn't": "could not"}
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def clean(text: str) -> str:
    """Unicode-normalise, strip control characters, unify quotes and spacing.

    Case is preserved so that entity extraction can still report IDs as typed.
    """
    text = unicodedata.normalize("NFKC", text or "")
    for src, dst in _QUOTES.items():
        text = text.replace(src, dst)
    text = _CONTROL.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:MAX_INPUT_CHARS]


def for_classifier(text: str) -> str:
    """Lower-case, expand contractions and drop punctuation (except the mask tokens)."""
    text = text.lower()
    for src, dst in _CONTRACTIONS.items():
        text = re.sub(rf"\b{re.escape(src)}\b", dst, text)
    text = re.sub(r"[^a-z0-9_\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def is_gibberish(text: str) -> bool:
    """Cheap check for keyboard-mash input: few vowels or no real word at all."""
    letters = [c for c in text.lower() if c.isalpha()]
    if not letters:
        return not any(ch.isdigit() for ch in text)
    vowel_ratio = sum(c in "aeiou" for c in letters) / len(letters)
    return len(letters) >= 6 and vowel_ratio < 0.15

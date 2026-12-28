"""Text normalisation before detection, with a map back to original offsets.

Normalisation defeats simple evasions (full-width characters, zero-width joiners).
It is not a complete defence against homoglyphs or encoded text; see docs/threat-model.md T-21/T-22.
"""

from __future__ import annotations

import unicodedata

ZERO_WIDTH = frozenset({"\u200b", "\u200c", "\u200d", "\u2060", "\ufeff"})
# Non-breaking, figure and en dashes are common in pasted text. NFKC leaves U+2010 to U+2012 unchanged, so a
# word such as "Event‑Buch" split into two tokens. Each maps to one ASCII hyphen, so offsets are preserved.
DASH_VARIANTS = frozenset({"\u2010", "\u2011", "\u2012"})


def normalise_with_map(text: str) -> tuple[str, list[int]]:
    """Return normalised text and, for each normalised character, the index of its source character."""
    out: list[str] = []
    origin: list[int] = []
    for index, char in enumerate(text):
        if char in ZERO_WIDTH:
            continue
        if char in DASH_VARIANTS:
            out.append("-")
            origin.append(index)
            continue
        for normalised in unicodedata.normalize("NFKC", char):
            out.append(normalised)
            origin.append(index)
    return "".join(out), origin


def to_original_span(origin: list[int], start: int, end: int) -> tuple[int, int]:
    """Map a half-open span in normalised text back to the original text."""
    if end <= start:
        raise ValueError("empty span")
    return origin[start], origin[end - 1] + 1

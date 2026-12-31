"""Text normalisation before detection, with a map back to original offsets.

Normalisation defeats simple evasions (full-width characters, zero-width joiners).
It is not a complete defence against homoglyphs or encoded text; see docs/threat-model.md T-21/T-22.
"""

from __future__ import annotations

import unicodedata

# Invisible characters that can split a value without changing how it looks. Every format character (Unicode
# category Cf: zero-width space and joiners, soft hyphen, direction marks and isolates, invisible operators) is
# dropped before detection, as are the combining grapheme joiner, the variation selectors and the Hangul fillers.
INVISIBLE_MARKS = frozenset(
    {"\u034f", "\u115f", "\u1160", "\u180b", "\u180c", "\u180d", "\u180f", "\u3164", "\uffa0"}
    | {chr(code) for code in range(0xFE00, 0xFE10)}
    | {chr(code) for code in range(0xE0100, 0xE01F0)}
)


def _is_invisible(char: str) -> bool:
    return char in INVISIBLE_MARKS or unicodedata.category(char) == "Cf"

# Non-breaking, figure and en dashes are common in pasted text. NFKC leaves U+2010 to U+2012 unchanged, so a
# word such as "Event‑Buch" split into two tokens. Each maps to one ASCII hyphen, so offsets are preserved.
DASH_VARIANTS = frozenset({"\u2010", "\u2011", "\u2012"})


def normalise_with_map(text: str) -> tuple[str, list[int]]:
    """Return normalised text and, for each normalised character, the index of its source character."""
    out: list[str] = []
    origin: list[int] = []
    for index, char in enumerate(text):
        if _is_invisible(char):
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

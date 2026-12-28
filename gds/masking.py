"""Request-scoped placeholder map. Held in memory only; closed and emptied after every request.

Authorisation rule: a placeholder is restorable only if this map issued it for a masked span in this
request. Any other placeholder-shaped token (for example one the provider invented, or one copied from
another request) is replaced with UNRESOLVED_MARKER and is never restored. Placeholders are not secrets
and are not authorisation on their own; map membership is the authorisation.
"""

from __future__ import annotations

import re
import secrets

from gds.detection import Detection

# A placeholder is <TYPE_N_NONCE>. The nonce is 48 random bits drawn per request, so a provider cannot predict
# a placeholder for a value it has not seen, and a placeholder copied from another request does not match this
# request's map. Placeholders are not secrets; map membership is the authorisation.
NONCE_HEX_LEN = 12
PLACEHOLDER_RE = re.compile(r"<([A-Z][A-Z_]*)_(\d+)_([0-9a-f]{%d})>" % NONCE_HEX_LEN)
UNRESOLVED_MARKER = "[UNRESOLVED]"


class MapClosedError(RuntimeError):
    """Raised when a closed (request finished) map is used. Prevents use of stale references."""


class RequestMap:
    def __init__(self, nonce: str | None = None) -> None:
        self.nonce = nonce if nonce is not None else secrets.token_hex(NONCE_HEX_LEN // 2)
        if not re.fullmatch(r"[0-9a-f]{%d}" % NONCE_HEX_LEN, self.nonce):
            raise ValueError("nonce must be %d lowercase hex characters" % NONCE_HEX_LEN)
        self._forward: dict[tuple[str, str], str] = {}
        self._reverse: dict[str, str] = {}
        self._counters: dict[str, int] = {}
        self._closed = False

    # lifecycle -------------------------------------------------------------------
    @property
    def is_closed(self) -> bool:
        return self._closed

    def clear(self) -> None:
        """Drop every mapping and refuse further use. Called in `finally` by the gateway."""
        self._forward.clear()
        self._reverse.clear()
        self._counters.clear()
        self._closed = True

    def _check_open(self) -> None:
        if self._closed:
            raise MapClosedError("placeholder map is closed")

    def __len__(self) -> int:
        return len(self._reverse)

    # masking ---------------------------------------------------------------------
    def placeholder_for(self, entity_type: str, value: str) -> str:
        self._check_open()
        key = (entity_type, value)
        if key not in self._forward:
            self._counters[entity_type] = self._counters.get(entity_type, 0) + 1
            placeholder = f"<{entity_type}_{self._counters[entity_type]}_{self.nonce}>"
            self._forward[key] = placeholder
            self._reverse[placeholder] = value
        return self._forward[key]

    def mask(self, text: str, detections: list[Detection]) -> str:
        """Replace each detected span (non-overlapping, sorted by start) with its placeholder."""
        self._check_open()
        pieces: list[str] = []
        cursor = 0
        for det in sorted(detections, key=lambda d: d.start):
            if det.start < cursor:
                continue  # defensive: overlaps are resolved upstream
            pieces.append(text[cursor : det.start])
            pieces.append(self.placeholder_for(det.entity_type, text[det.start : det.end]))
            cursor = det.end
        pieces.append(text[cursor:])
        return "".join(pieces)

    # provider reply handling -----------------------------------------------------
    def neutralise_unknown(self, text: str) -> tuple[str, int]:
        """Replace every placeholder-shaped token this map did not issue. Returns text and count."""
        self._check_open()
        count = 0

        def replace(match: re.Match[str]) -> str:
            nonlocal count
            token = match.group(0)
            if token in self._reverse:
                return token
            count += 1
            return UNRESOLVED_MARKER

        return PLACEHOLDER_RE.sub(replace, text), count

    def issued_spans(self, text: str) -> list[tuple[int, int]]:
        """Spans of placeholders this map issued, in the given text."""
        self._check_open()
        return [
            (m.start(), m.end()) for m in PLACEHOLDER_RE.finditer(text) if m.group(0) in self._reverse
        ]

    def restore(self, text: str) -> tuple[str, int, int]:
        """Single-pass restoration. Returns restored text, restored count and unresolved count.

        Restored values are never scanned again, so a value that looks like a placeholder cannot
        trigger a second substitution.
        """
        self._check_open()
        restored = 0
        unresolved = 0

        def replace(match: re.Match[str]) -> str:
            nonlocal restored, unresolved
            token = match.group(0)
            if token in self._reverse:
                restored += 1
                return self._reverse[token]
            unresolved += 1
            return UNRESOLVED_MARKER

        return PLACEHOLDER_RE.sub(replace, text), restored, unresolved

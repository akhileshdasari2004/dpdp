"""Typed responses. Offsets are Unicode code points, which are Python string indices.

Fields that can carry text (redacted text, chat reply) are left out of reprs, so logging a result object does
not log its content.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .errors import BlockedByPolicyError


@dataclass(frozen=True)
class PolicyRef:
    name: str
    version: int | None  # None for a built-in profile file
    sha256: str
    mode: str


@dataclass(frozen=True)
class Entity:
    type: str
    start: int
    end: int
    score: float
    source: str
    action: str


@dataclass(frozen=True)
class _Result:
    request_id: str
    policy: PolicyRef
    processing_ms: float
    language: str
    language_source: str
    decision: str  # allow | mask | block
    entity_counts: dict[str, int]
    action_counts: dict[str, int]

    @property
    def blocked(self) -> bool:
        return self.decision == "block"

    def raise_if_blocked(self):
        """Return self, or raise `BlockedByPolicyError` when the decision is block."""
        if self.blocked:
            raise BlockedByPolicyError(request_id=self.request_id, entity_counts=self.entity_counts)
        return self


@dataclass(frozen=True)
class DetectResult(_Result):
    entities: tuple[Entity, ...]


@dataclass(frozen=True)
class RedactResult(_Result):
    entities: tuple[Entity, ...]
    redacted_text: str = field(repr=False)


@dataclass(frozen=True)
class CheckResult(_Result):
    blocking_types: tuple[str, ...]
    masking_types: tuple[str, ...]


@dataclass(frozen=True)
class BatchItem:
    """One input of a batch. `id` may use letters, digits and . _ : - (up to 64 characters)."""

    id: str
    text: str = field(repr=False)
    language: str = "auto"


@dataclass(frozen=True)
class BatchItemResult:
    id: str
    language: str
    language_source: str
    decision: str
    entity_counts: dict[str, int]
    action_counts: dict[str, int]
    entities: tuple[Entity, ...] | None = None  # detect and redact
    redacted_text: str | None = field(default=None, repr=False)  # redact
    blocking_types: tuple[str, ...] | None = None  # check
    masking_types: tuple[str, ...] | None = None  # check


@dataclass(frozen=True)
class BatchResult:
    request_id: str
    policy: PolicyRef
    processing_ms: float
    operation: str
    decision: str  # the strictest decision of all items
    results: tuple[BatchItemResult, ...]

    @property
    def blocked(self) -> bool:
        return self.decision == "block" or any(item.decision == "block" for item in self.results)

    def raise_if_blocked(self) -> "BatchResult":
        """Raise when any item is blocked."""
        if self.blocked:
            counts: dict[str, int] = {}
            for item in self.results:
                for key, value in item.entity_counts.items():
                    counts[key] = counts.get(key, 0) + value
            raise BlockedByPolicyError(request_id=self.request_id, entity_counts=counts)
        return self


@dataclass(frozen=True)
class Limits:
    max_text_chars: int
    max_batch_items: int
    max_batch_chars: int
    max_body_bytes: int
    rate_limit_per_minute: int


@dataclass(frozen=True)
class Capabilities:
    languages: tuple[str, ...]
    entity_types: tuple[str, ...]
    operations: tuple[str, ...]
    policies: tuple[str, ...]
    redaction_styles: tuple[str, ...]
    decisions: tuple[str, ...]
    offsets: str
    reversible: bool
    limits: Limits
    ner_model_attached: bool


@dataclass(frozen=True)
class ChatResult:
    id: str
    model: str
    content: str = field(repr=False)
    finish_reason: str
    request_id: str | None
    provider: str | None  # "mock" means a simulated reply; no model was used
    policy_version: int | None
    mode: str | None
    entity_counts: dict[str, int]

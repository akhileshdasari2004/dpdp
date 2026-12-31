"""Versioned allow / mask / block policy. Decisions are pure functions of detections and policy."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator

from gds.detection import ENTITIES, UNVALIDATED_NUMBER, UNVALIDATED_PHONE, Detection

Action = Literal["allow", "mask", "block"]


def _not_a_boolean(value: object) -> object:
    if isinstance(value, bool):  # YAML reads `yes` as true, which would become a score of 1.0
        raise ValueError("a score is a number, not true or false")
    return value


Score = Annotated[float, BeforeValidator(_not_a_boolean), Field(ge=0.0, le=1.0, allow_inf_nan=False)]
# Every type a policy may name: what the detector can report, and nothing else.
SUPPORTED_ENTITY_TYPES = frozenset({*ENTITIES, UNVALIDATED_NUMBER, UNVALIDATED_PHONE})


# The class names reach the caller as the rejection reason. No policy text is put in them.
class UnknownEntityType(ValueError):
    """`entities` or `entity_min_scores` names a type the detector does not report, so the rule would do nothing."""


class DuplicatePolicyKey(ValueError):
    """A key appears twice in one mapping. YAML would keep the last one without saying so."""


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["enforce", "monitor"] = "enforce"
    default_action: Action = "mask"
    entities: dict[str, Action] = Field(default_factory=dict)
    min_score: Score = 0.5
    entity_min_scores: dict[str, Score] = Field(default_factory=dict)
    allow_list: list[str] = Field(default_factory=list, max_length=500)
    # When true, provider replies are also scanned for PERSON, LOCATION and ORGANIZATION spans (strict profile).
    # Default false keeps the documented standard behaviour: statistical NER is not run on replies.
    reply_scan_ner_types: bool = False
    # When true, credential-shaped strings (known key prefixes, or key=value with a secret-like key) are detected
    # without the entropy filter, so low-entropy test keys are blocked too. Strict profile only.
    strict_credentials: bool = False
    # When true, card-length digit runs that fail the Luhn check and phone-shaped runs that fail validation are
    # masked as UNVALIDATED_NUMBER and UNVALIDATED_PHONE. Strict profile only; they are never blocked.
    uncertain_detections: bool = False

    @field_validator("allow_list")
    @classmethod
    def _encodable(cls, items: list[str]) -> list[str]:
        for item in items:
            item.encode("utf-8")  # an unpaired surrogate would break every later response that shows the policy
        return items

    def action_for(self, entity_type: str) -> Action:
        return self.entities.get(entity_type, self.default_action)

    def normalised_allow_list(self) -> frozenset[str]:
        return frozenset(item.strip().lower() for item in self.allow_list if item.strip())


def reject_duplicate_keys(text: str) -> None:
    """Walk the node tree (nothing is constructed) and refuse a mapping that states one key twice."""
    pending, seen = [yaml.compose(text, Loader=yaml.SafeLoader)], set()
    while pending:
        node = pending.pop()
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, yaml.MappingNode):
            keys = [(key.tag, key.value) for key, _ in node.value if isinstance(key, yaml.ScalarNode)]
            if len(keys) != len(set(keys)):
                raise DuplicatePolicyKey("a key is stated twice")
            pending.extend(value for _, value in node.value)
        elif isinstance(node, yaml.SequenceNode):
            pending.extend(node.value)


def parse_policy_yaml(text: str) -> tuple[Policy, str]:
    """Parse YAML with safe_load only. Returns the policy and the SHA-256 of the exact text."""
    reject_duplicate_keys(text)
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ValueError("policy must be a YAML mapping")
    data.pop("version", None)  # the version is assigned by the store, never by the author
    policy = Policy.model_validate(data)
    if (policy.entities.keys() | policy.entity_min_scores.keys()) - SUPPORTED_ENTITY_TYPES:
        raise UnknownEntityType("unknown entity type")
    return policy, hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Decision:
    actions: list[tuple[Detection, Action]]
    blocked: bool
    entity_counts: dict[str, int] = field(default_factory=dict)
    action_counts: dict[str, int] = field(default_factory=dict)


def decide(detections: list[Detection], policy: Policy) -> Decision:
    actions = [(det, policy.action_for(det.entity_type)) for det in detections]
    entity_counts: dict[str, int] = {}
    action_counts: dict[str, int] = {"allow": 0, "mask": 0, "block": 0}
    for det, action in actions:
        entity_counts[det.entity_type] = entity_counts.get(det.entity_type, 0) + 1
        action_counts[action] += 1
    blocked = policy.mode == "enforce" and action_counts["block"] > 0
    return Decision(actions=actions, blocked=blocked, entity_counts=entity_counts, action_counts=action_counts)

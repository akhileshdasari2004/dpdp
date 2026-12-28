"""Uncertain detections (strict profile): candidates that a validator rejects are masked, never blocked.

These tests pin the rules, the priority of validated detections, the allow list, and the non-weakening rule.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gds.detection import Detector, UNVALIDATED_NUMBER, UNVALIDATED_PHONE, uncertain_candidates
from gds.policy import decide, parse_policy_yaml

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def detector():
    return Detector()


def _types(found):
    return sorted((d.entity_type, d.value) for d in found if d.source == "uncertain")


def test_luhn_failing_card_length_run_is_a_candidate():
    found = uncertain_candidates("Card 4111 1111 1111 1112 today", "en")
    assert (UNVALIDATED_NUMBER, 5, 24) in found


def test_luhn_valid_card_is_not_an_uncertain_candidate():
    # 4111 1111 1111 1111 passes Luhn, so it is a validated card, not an uncertain one.
    assert not [c for c in uncertain_candidates("Card 4111 1111 1111 1111 today", "en") if c[0] == UNVALIDATED_NUMBER]


def test_invalid_international_phone_is_a_candidate():
    # 7700 900123 is in the UK drama range and does not validate (T-73).
    found = uncertain_candidates("call +44 7700 900123 now", "en")
    assert any(kind == UNVALIDATED_PHONE for kind, _, _ in found)


def test_iso_date_is_never_a_phone_candidate():
    assert not uncertain_candidates("Stand 2024-01-05 bitte", "de")


def test_default_detector_does_not_add_uncertain_spans(detector):
    text = "Card 4111 1111 1111 1112 today"
    assert not [d for d in detector.analyze(text, "en") if d.source == "uncertain"]


def test_uncertain_flag_adds_masks_not_blocks(detector):
    text = "Card 4111 1111 1111 1112 today"
    found = detector.analyze(text, "en", uncertain=True)
    spans = [d for d in found if d.source == "uncertain"]
    assert spans and all(d.score == 0.5 for d in spans)


def test_validated_detection_keeps_its_type(detector):
    text = "Email jane.roe@example.test and card 4111 1111 1111 1111."
    found = detector.analyze(text, "en", uncertain=True)
    assert [d.entity_type for d in found if "@" in d.value] == ["EMAIL_ADDRESS"]
    assert not [d for d in found if d.source == "uncertain" and "1111 1111 1111 1111" in d.value]


def test_allow_list_suppresses_an_uncertain_candidate(detector):
    text = "Card 4111 1111 1111 1112 today"
    found = detector.analyze(text, "en", allow_list=frozenset({"4111 1111 1111 1112"}), uncertain=True)
    assert not [d for d in found if d.source == "uncertain"]


def test_strict_policy_masks_uncertain_types_and_never_blocks_them():
    policy, _ = parse_policy_yaml((ROOT / "policy" / "policy-strict.yaml").read_text(encoding="utf-8"))
    assert policy.uncertain_detections is True
    assert policy.action_for(UNVALIDATED_NUMBER) == "mask"
    assert policy.action_for(UNVALIDATED_PHONE) == "mask"


def test_uncertain_candidates_block_nothing_under_strict_policy(detector):
    policy, _ = parse_policy_yaml((ROOT / "policy" / "policy-strict.yaml").read_text(encoding="utf-8"))
    text = "Order 4111 1111 1111 1112 and call +44 7700 900123."
    found = detector.analyze(text, "en", min_score=policy.min_score, uncertain=True)
    decision = decide([d for d in found if d.source == "uncertain"], policy)
    assert not decision.blocked

"""A card number split by dashes or invisible characters is still found, masked in the original text and restored.

Synthetic test numbers only. This covers the listed separators; it is not a claim of general evasion resistance.
"""

from __future__ import annotations

import pytest

from gds.config import REPO_ROOT
from gds.masking import RequestMap
from gds.normalise import normalise_with_map, to_original_span
from gds.policy import decide, parse_policy_yaml

GROUPS = ("4111", "1111", "1111", "1111")
SEPARATORS = ["", " ", "-", "\u00a0", "\u2009", "\u202f", "\u2010", "\u2011", "\u2012", "\u2013", "\u2014", "\u2015",
              "\u2212", "\uff0d", "\u00ad", "\u200b", "\u200e", "\u200f", "\u202e", "\u2062", "\u2066", "\u034f",
              "\ufe0f", " - ", " \u2013 ", " \u2014 "]
VALUES = [sep.join(GROUPS) for sep in SEPARATORS] + [
    "41\u00ad11 11\u00ad11 11\u00ad11 11\u00ad11", "3782 - 822463 - 10005", "3782\u2013822463\u201310005"]
BENIGN = [
    "The budget ran 2019\u20132024 and again 2025\u20132030.",
    "See pages 100\u2013200, 300\u2013400 and 500\u2013600.",
    "Order 1234 \u2013 5678 \u2013 9012 \u2013 3456 shipped.",   # the card layout, but the checksum fails
    "Versions 4111 - 1111 were replaced by 1111 - 1111.",       # two pairs, not one number
    "Total 1\u202f234\u202f567,89 EUR for 12 \u2013 14 items.",
]


@pytest.fixture(scope="module")
def strict():
    return parse_policy_yaml((REPO_ROOT / "policy" / "policy-strict.yaml").read_text(encoding="utf-8"))[0]


def analyse(detector, policy, text, language):
    found = detector.analyze(text, language, min_score=policy.min_score, thresholds=policy.entity_min_scores,
                             strict_credentials=True, uncertain=True)
    return decide(found, policy).actions


@pytest.mark.parametrize("language", ["en", "de", "fr"])
@pytest.mark.parametrize("value", VALUES, ids=[ascii(v) for v in VALUES])
def test_card_is_found_at_its_original_offsets(detector, strict, value, language):
    text = f"Card {value} thanks"
    cards = [(d, a) for d, a in analyse(detector, strict, text, language) if d.entity_type == "CREDIT_CARD"]
    assert [(d.start, d.end, a) for d, a in cards] == [(5, 5 + len(value), "block")]
    request_map = RequestMap()
    masked = request_map.mask(text, [cards[0][0]])
    assert masked.startswith("Card <CREDIT_CARD_1_") and masked.endswith("> thanks") and "1111" not in masked
    restored, _, unresolved = request_map.restore(masked)
    assert restored == text and unresolved == 0
    request_map.clear()


@pytest.mark.parametrize("language", ["en", "de", "fr"])
@pytest.mark.parametrize("text", BENIGN)
def test_ordinary_numbers_are_not_cards(detector, strict, text, language):
    assert not [d for d, _ in analyse(detector, strict, text, language) if d.entity_type == "CREDIT_CARD"]


def test_dropping_invisible_characters_keeps_offsets():
    text = "a\u00adb\u200ec\u2066d"
    normalised, origin = normalise_with_map(text)
    assert normalised == "abcd"
    start, end = to_original_span(origin, 1, 4)
    assert text[start:end] == "b\u200ec\u2066d"


def test_invisible_characters_no_longer_hide_an_email(detector, strict):
    text = "Mail jane.doe@ex\u00adample.com now"
    found = [(d.entity_type, text[d.start:d.end]) for d, _ in analyse(detector, strict, text, "en")]
    assert ("EMAIL_ADDRESS", "jane.doe@ex\u00adample.com") in found

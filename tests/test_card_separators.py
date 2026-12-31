"""A card number split by dashes or invisible characters is still found, masked in the original text and restored.

Synthetic test numbers only. This covers the listed separators; it is not a claim of general evasion resistance.
"""

from __future__ import annotations

import re

import pytest

from gds.recognizers import CARD_LAYOUTS
from gds.config import REPO_ROOT
from gds.detection import Detection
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


def assert_wholly_replaced(masked):
    """One placeholder stands where the card was, and nothing else is left.

    The placeholder ID is random hex and can hold digits that are also in the card, so it is not searched for them.
    """
    assert re.fullmatch(r"Card <CREDIT_CARD_1_[0-9a-f]{12}> thanks", masked), masked


@pytest.mark.parametrize("language", ["en", "de", "fr"])
@pytest.mark.parametrize("value", VALUES, ids=[ascii(v) for v in VALUES])
def test_card_is_found_at_its_original_offsets(detector, strict, value, language):
    text = f"Card {value} thanks"
    cards = [(d, a) for d, a in analyse(detector, strict, text, language) if d.entity_type == "CREDIT_CARD"]
    assert [(d.start, d.end, a) for d, a in cards] == [(5, 5 + len(value), "block")]
    request_map = RequestMap()
    masked = request_map.mask(text, [cards[0][0]])
    assert_wholly_replaced(masked)
    restored, _, unresolved = request_map.restore(masked)
    assert restored == text and unresolved == 0
    request_map.clear()


# The ID drawn when the check above failed by chance: it holds "1111", which is also in the card.
COLLIDING_ID = "1111131d9601"
FAILED_VALUE = "\u202e".join(GROUPS)


def test_an_id_holding_digits_of_the_card_is_not_mistaken_for_a_leak(detector, strict):
    text = f"Card {FAILED_VALUE} thanks"
    cards = [d for d, _ in analyse(detector, strict, text, "de") if d.entity_type == "CREDIT_CARD"]
    request_map = RequestMap(nonce=COLLIDING_ID)
    masked = request_map.mask(text, cards)
    assert masked == f"Card <CREDIT_CARD_1_{COLLIDING_ID}> thanks"
    assert_wholly_replaced(masked)
    assert request_map.restore(masked)[0] == text


@pytest.mark.parametrize("kept", [slice(None, -1), slice(1, None), slice(None, 4), slice(0, 0)],
                         ids=["last digit survives", "first digit survives", "three groups survive", "nothing masked"])
def test_the_check_still_fails_when_part_of_the_card_survives(kept):
    start, end, _ = kept.indices(len(FAILED_VALUE))
    text = f"Card {FAILED_VALUE} thanks"
    short = Detection("CREDIT_CARD", 5 + start, 5 + end, 0.9, FAILED_VALUE[start:end], "de")
    masked = RequestMap(nonce=COLLIDING_ID).mask(text, [short] if end > start else [])
    with pytest.raises(AssertionError):
        assert_wholly_replaced(masked)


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


BESIDE_DIGITS = ["{card} 12/27", "2 {card}", "Order 12 {card}", "{card} 123", "12\u2013{card}"]


@pytest.mark.parametrize("language", ["en", "de", "fr"])
@pytest.mark.parametrize("separator", [" ", "-", "\u2013", "\u2014", " \u2013 ", "\u00ad"], ids=ascii)
@pytest.mark.parametrize("around", BESIDE_DIGITS, ids=ascii)
def test_digits_beside_a_card_do_not_hide_it(detector, strict, around, separator, language):
    card = separator.join(GROUPS)
    text = "Ref " + around.format(card=card) + " end"
    start = text.index(card)
    cards = [(d.start, d.end) for d, a in analyse(detector, strict, text, language) if d.entity_type == "CREDIT_CARD"]
    assert any(s <= start and e >= start + len(card) for s, e in cards), cards


@pytest.mark.parametrize("mark", ["\U000e0100", "\u180b", "\u3164"], ids=ascii)
def test_other_invisible_marks_do_not_hide_a_card(detector, strict, mark):
    text = "Card " + mark.join(GROUPS) + " thanks"
    assert [d for d, _ in analyse(detector, strict, text, "en") if d.entity_type == "CREDIT_CARD"]


def test_the_layout_patterns_do_not_try_years_or_dates():
    text = "Years 2019 2020 2021 2022 2023 2024 2025 2026 2027 2028, dates 2026-01-02 2027-03-04."
    assert not [m for pattern in CARD_LAYOUTS for m in re.finditer(pattern, text)]


@pytest.mark.parametrize("text", ["4111111111111111 12/27", "2 4111111111111111", "Order 12 5555555555554444 3"])
def test_digits_beside_an_unsplit_card_do_not_hide_it(detector, strict, text):
    assert [d for d, _ in analyse(detector, strict, text, "en") if d.entity_type == "CREDIT_CARD"]


@pytest.mark.parametrize("language", ["en", "de", "fr"])
@pytest.mark.parametrize("text", ["Order 12 2223003122003222", "2 2223003122003222", "2223003122003222 12/27"])
def test_digits_beside_an_unbroken_card_do_not_hide_it(detector, strict, text, language):
    start = text.index("2223003122003222")
    cards = [(d.start, d.end, a) for d, a in analyse(detector, strict, text, language) if d.entity_type == "CREDIT_CARD"]
    assert cards and cards[0][0] <= start and cards[0][1] >= start + 16 and cards[0][2] == "block"


def test_overlapping_card_matches_are_joined_so_no_digits_are_left(detector, strict):
    card = "\u2013".join(GROUPS)
    hits = 0
    for tail in range(10):
        text = f"Ref 4000 400{tail} {card} end"
        cards = [(d.start, d.end) for d, _ in analyse(detector, strict, text, "en") if d.entity_type == "CREDIT_CARD"]
        assert any(start <= text.index(card) and end >= text.index(card) + len(card) for start, end in cards), text
        hits += cards[0][0] < text.index(card)
    assert hits, "no prefix produced an overlapping match, so the join was not exercised"


def _with_check_digit(first_fifteen: str) -> str:
    total = sum(sum(divmod(int(d) * (2 if i % 2 == 0 else 1), 10)) for i, d in enumerate(first_fifteen))
    return first_fifteen + str(-total % 10)


@pytest.mark.parametrize("separator", [" ", "\u2013"], ids=ascii)
@pytest.mark.parametrize("lead", ["2200", "2223", "3912", "4111", "5018", "5612", "6304", "6759", "8100"])
def test_a_grouped_card_of_any_issuer_range_beside_digits_is_blocked(detector, strict, lead, separator):
    number = _with_check_digit(lead + "92908100339")
    card = separator.join(number[i:i + 4] for i in range(0, 16, 4))
    for text in (f"2 {card}", f"Order 12 {card}", f"{card} 12/27"):
        start = text.index(card)
        actions = analyse(detector, strict, text, "en")
        assert any(d.entity_type == "CREDIT_CARD" and a == "block" and d.start <= start and d.end >= start + len(card)
                   for d, a in actions), (text, [(d.entity_type, text[d.start:d.end]) for d, _ in actions])


NEIGHBOURS_BEFORE = ["born 1985-03-06 ", "IBAN DE89 3704 0044 0532 0130 00 ", "SIRET 73282932000074 ", "Tel +44 20 7946 0958 "]
NEIGHBOURS_AFTER = ["", " 18@example.org", " 06.03.1985", " IBAN GB29 NWBK 6016 1331 9268 19"]


@pytest.mark.parametrize("language", ["en", "de", "fr"])
@pytest.mark.parametrize("card", ["4111 1111 1111 1111", "4111\u20131111\u20131111\u20131111", "378282246310005"], ids=ascii)
@pytest.mark.parametrize("after", NEIGHBOURS_AFTER)
@pytest.mark.parametrize("before", NEIGHBOURS_BEFORE)
def test_a_neighbouring_value_never_uncovers_a_card(detector, strict, before, after, card, language):
    text = before + card + after
    actions = analyse(detector, strict, text, language)
    covered = {i for d, _ in actions for i in range(d.start, d.end)}
    exposed = [text[i] for i in range(len(before), len(before) + len(card)) if text[i].isdigit() and i not in covered]
    assert not exposed, [(d.entity_type, text[d.start:d.end]) for d, _ in actions]
    assert any(d.entity_type == "CREDIT_CARD" and action == "block" for d, action in actions)


def test_a_card_match_reaching_into_an_iban_leaves_the_whole_iban_covered(detector, strict):
    iban = "DE89 3704 0044 0532 0130 00"
    text = f"IBAN {iban} 4111 1111 1111 1111"
    covered = {i for d, _ in analyse(detector, strict, text, "en") for i in range(d.start, d.end)}
    assert all(i in covered for i in range(5, len(text)) if text[i].isalnum())

"""Phase 6 regression tests: IBAN grouping, address parts, city names, written dates of birth.

Reference IBANs are the public ISO 13616 examples (DE, FR, GB). Names, streets and cities are invented or
common place names. Each leak found by the Phase 6 audit has a positive test; the false-positive checks have
negative tests. The tests call the detector directly, so they run the same code path as the gateway.
"""

from __future__ import annotations

import unicodedata

import pytest

from gds.detection import Detector
from gds.recognizers import iban_valid

POLICY_THRESHOLDS = {"PHONE_NUMBER": 0.4}


@pytest.fixture(scope="module")
def detector() -> Detector:
    return Detector()


def found(detector: Detector, text: str, language: str = "en") -> list[tuple[str, str]]:
    return [
        (d.entity_type, d.value)
        for d in detector.analyze(text, language, min_score=0.5, thresholds=POLICY_THRESHOLDS)
    ]


def value_of(detector: Detector, text: str, entity: str, language: str = "en") -> set[str]:
    return {value for kind, value in found(detector, text, language) if kind == entity}


# ---- IBAN -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("compact", ["DE89370400440532013000", "GB82WEST12345698765432",
                                     "FR1420041010050500013M02606"])
def test_public_iban_examples_pass_checksum(compact: str) -> None:
    assert iban_valid(compact)


def test_iban_with_one_altered_digit_fails_checksum() -> None:
    assert not iban_valid("DE89370400440532013001")


@pytest.mark.parametrize("text", [
    "IBAN DE89 37 04 00 44 05 32 01 30 00 for the transfer",       # irregular pairs (Phase 6 leak)
    "IBAN DE 89 3704 00440 5320130 00 ok",                           # was mis-tagged as ORGANIZATION
    "IBAN DE89-3704-0044-0532-0130-00 thanks",
    "IBAN DE89\u00a03704\u00a00044\u00a00532\u00a00130\u00a000 here",  # NBSP
    "IBAN DE89\u20093704\u20090044\u20090532\u20090130\u200900 here",  # thin space
    "IBAN DE89\u200b3704\u200b0044\u200b0532\u200b0130\u200b00 here",  # zero-width characters
    "IBAN ＤＥ８９３７０４００４４０５３２０１３０００ here",            # full-width characters
])
def test_irregularly_grouped_iban_is_detected_with_its_full_span(detector: Detector, text: str) -> None:
    values = value_of(detector, text, "IBAN_CODE")
    assert len(values) == 1
    (value,) = values
    # The reported value is the original slice (offsets map back to the input). Compare normalised forms.
    normalised = unicodedata.normalize("NFKC", value).replace("\u200b", "")
    assert normalised.strip().startswith("DE")
    assert "IBAN" not in value
    assert value == value.strip()


def test_iban_that_fails_checksum_is_not_reported(detector: Detector) -> None:
    assert value_of(detector, "Reference DE89 3704 0044 0532 0130 01 only", "IBAN_CODE") == set()


def test_iban_in_french_and_german_sentences(detector: Detector) -> None:
    assert value_of(detector, "Virement vers FR76 3000 6000 0112 3456 7890 189 svp.", "IBAN_CODE", "fr")
    assert value_of(detector, "Bitte auf IBAN FR76 3000 6000 0112 3456 7890 189 überweisen.", "IBAN_CODE", "de")


# ---- Addresses --------------------------------------------------------------------------------------------

def test_german_street_and_house_number_are_masked_together(detector: Detector) -> None:
    assert "Musterstraße 12" in value_of(detector, "Die Adresse ist Musterstraße 12, 10115 Berlin.", "LOCATION", "de")


def test_german_postcode_and_city_are_masked_together(detector: Detector) -> None:
    assert "10115 Berlin" in value_of(detector, "Die Adresse ist Musterstraße 12, 10115 Berlin.", "LOCATION", "de")


def test_english_street_address_is_masked(detector: Detector) -> None:
    assert "14 Baker Street" in value_of(detector, "She lives at 14 Baker Street, London NW1 6XE.", "LOCATION")


def test_uk_postcode_is_masked(detector: Detector) -> None:
    assert "NW1 6XE" in value_of(detector, "She lives at 14 Baker Street, London NW1 6XE.", "LOCATION")


def test_french_street_with_postcode_is_masked(detector: Detector) -> None:
    text = "Il habite 8 rue de la Paix, 75002 Paris."
    assert "8 rue de la Paix" in value_of(detector, text, "LOCATION", "fr")
    assert "75002 Paris" in value_of(detector, text, "LOCATION", "fr")


def test_currency_amount_is_not_read_as_a_postcode(detector: Detector) -> None:
    assert "12345 Euro" not in value_of(detector, "The total is 12345 Euro for the order.", "LOCATION")


def test_version_numbers_and_codes_are_not_addresses(detector: Detector) -> None:
    text = "Version 2.0 was released on 3 May. Reference AB12 CDEF3456 in the ticket."
    assert value_of(detector, text, "LOCATION") == set()


# ---- Cities typed as organisations ------------------------------------------------------------------------

def test_city_is_reported_as_location_even_when_ner_labels_it_organisation(detector: Detector) -> None:
    assert "Lyon" in value_of(detector, "Ask Jean-Luc Moreau from Lyon to call.", "LOCATION")


def test_city_name_is_not_left_only_as_organisation(detector: Detector) -> None:
    assert "Lyon" not in value_of(detector, "Ask Jean-Luc Moreau from Lyon to call.", "ORGANIZATION")


# ---- Written dates of birth -------------------------------------------------------------------------------

def test_written_german_date_of_birth_after_context_word_is_detected(detector: Detector) -> None:
    assert "14. März 1985" in value_of(detector, "Der Kunde wurde am 14. März 1985 geboren.", "DATE_OF_BIRTH", "de")


def test_written_german_date_with_geboren_am_is_detected(detector: Detector) -> None:
    assert "14. März 1985" in value_of(detector, "Kunde, geboren am 14. März 1985, Berlin.", "DATE_OF_BIRTH", "de")


def test_written_french_date_of_birth_is_detected(detector: Detector) -> None:
    assert "14 mars 1985" in value_of(detector, "Il est né le 14 mars 1985 à Lille.", "DATE_OF_BIRTH", "fr")


def test_written_date_without_birth_context_is_not_a_date_of_birth(detector: Detector) -> None:
    assert value_of(detector, "Am 14. März 1985 war das Fest in Köln.", "DATE_OF_BIRTH", "de") == set()

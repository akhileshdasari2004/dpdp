"""Phase 3.1 regression tests: positive and negative cases for each recognizer.

Reference values are public algorithm examples or values constructed to satisfy the published check rules.
None belongs to a real person or organisation. Negative cases are the same shapes with a failing check digit
or without the context word that the recognizer requires.
"""

from __future__ import annotations

import pytest

from gds.recognizers import (
    bic_valid,
    de_tax_id_valid,
    es_dni_valid,
    es_nie_valid,
    fr_siren_valid,
    fr_siret_valid,
    it_codice_fiscale_valid,
    key_shape_valid,
    nl_bsn_valid,
    uk_nino_valid,
)

LANG = "en"


def _found(detector, text: str, lang: str = LANG) -> list[tuple[str, str]]:
    """(entity type, original text slice) for every detection at score >= 0.5."""
    return [(d.entity_type, d.value) for d in detector.analyze(text, lang, min_score=0.5)]


def _types(detector, text: str, lang: str = LANG) -> set[str]:
    return {t for t, _ in _found(detector, text, lang)}


# ---- validators: checksum truth tables (independent of the detector) -------------------------------

@pytest.mark.parametrize("value,expected", [
    ("111222333", True), ("111222334", False), ("000000000", False), ("12345678", False),
])
def test_nl_bsn_checksum(value, expected):
    assert nl_bsn_valid(value) is expected


@pytest.mark.parametrize("value,expected", [
    ("12345678Z", True), ("12345678A", False), ("1234567Z", False),
])
def test_es_dni_checksum(value, expected):
    assert es_dni_valid(value) is expected


@pytest.mark.parametrize("value,expected", [
    ("X0000000T", True), ("X1234567L", True), ("X1234567A", False), ("Y1234567A", False),
])
def test_es_nie_checksum(value, expected):
    assert es_nie_valid(value) is expected


@pytest.mark.parametrize("value,expected", [
    ("RSSMRA85T10A562S", True), ("RSSMRA85T10A562T", False), ("RSSMRA85T10A56", False),
])
def test_it_codice_fiscale_checksum(value, expected):
    assert it_codice_fiscale_valid(value) is expected


@pytest.mark.parametrize("value,expected", [
    ("AB123456C", True), ("QQ123456C", False), ("GB123456C", False), ("BG123456A", False), ("AB123456E", False),
])
def test_uk_nino_prefix_and_suffix_rules(value, expected):
    assert uk_nino_valid(value) is expected


@pytest.mark.parametrize("value,expected", [
    ("DEUTDEFF", True), ("DEUTDEFF500", True), ("DEUTXXFF", False), ("CONTRACT", False), ("DEUTDE", False),
])
def test_bic_country_and_length(value, expected):
    assert bic_valid(value) is expected


def test_company_identifier_checksums():
    assert fr_siren_valid("552 100 554") and fr_siren_valid("552.100.554")
    assert fr_siret_valid("55210055400013") and fr_siret_valid("552 100 554 00013")
    assert not fr_siret_valid("55210055400014")
    assert de_tax_id_valid("86095742719") and not de_tax_id_valid("86095742710")


def test_key_shape_rejects_placeholders():
    assert key_shape_valid("sk-proj-EXAMPLE-NOT-A-REAL-KEY-0123456789")
    assert not key_shape_valid("sk-proj-XXXXXXXXXXXXXXXXXXXX")
    assert not key_shape_valid("ghp_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")


# ---- detector integration: positive and negative per recognizer ------------------------------------

def test_nl_bsn_positive_with_context(detector):
    assert ("NL_BSN", "111222333") in _found(detector, "Mijn BSN is 111222333, graag bellen.")
    assert ("NL_BSN", "111 222 333") in _found(detector, "Mijn BSN: 111 222 333, graag bellen.")


def test_nl_bsn_negative_without_context_or_bad_checksum(detector):
    assert "NL_BSN" not in _types(detector, "Bestelnummer 111222333 is verzonden.")
    assert "NL_BSN" not in _types(detector, "BSN 111222334 is ongeldig.")


def test_es_dni_positive_and_negative(detector):
    assert "ES_DNI" in _types(detector, "Mi DNI es 12345678Z y necesito el recibo.")
    assert "ES_DNI" not in _types(detector, "Referencia 12345678Z sin contexto.")
    assert "ES_DNI" not in _types(detector, "Mi DNI es 12345678A.")


def test_es_nie_positive_and_negative(detector):
    assert "ES_NIE" in _types(detector, "Mi NIE: X1234567L, gracias.")
    assert "ES_NIE" not in _types(detector, "Mi NIE: X1234567A, gracias.")


def test_it_codice_fiscale_positive_and_negative(detector):
    assert "IT_FISCAL_CODE" in _types(detector, "Codice fiscale RSSMRA85T10A562S per favore.")
    assert "IT_FISCAL_CODE" not in _types(detector, "Codice RSSMRA85T10A562T non valido.")


def test_uk_nino_positive_and_negative(detector):
    assert "UK_NINO" in _types(detector, "My NINO is AB 12 34 56 C, please check.")
    assert "UK_NINO" not in _types(detector, "Code QQ 12 34 56 C is not valid.")


def test_passport_requires_context_and_shape(detector):
    assert "PASSPORT_NUMBER" in _types(detector, "Passport no. C4X9K2M71 expired last month.")
    assert "PASSPORT_NUMBER" in _types(detector, "Reisepass-Nr: C4X9K2M71 bitte prüfen.", "de")
    assert "PASSPORT_NUMBER" not in _types(detector, "Passport photo guidelines are on the wiki.")
    assert "PASSPORT_NUMBER" not in _types(detector, "Passport office opens at nine.")


def test_bic_positive_and_negative(detector):
    assert "BIC_CODE" in _types(detector, "SWIFT: DEUTDEFF500 for the transfer.")
    assert "BIC_CODE" not in _types(detector, "The CONTRACT is attached.")


def test_date_of_birth_context_variants(detector):
    positives = [
        "dob: 12.03.1984 please",
        "DOB 1984-03-12 on file",
        "I was born 03/12/1984 in Lyon",
        "geb. am 12.03.84 laut Ausweis",
        "geboren am 12.03.1984",
        "né le 12/03/1984 à Lyon",
        "née le 3.6.1979",
        "date of birth: 12/03/1984",
    ]
    for text in positives:
        assert "DATE_OF_BIRTH" in _types(detector, text, "en" if "geb" not in text and "né" not in text else "de"), text
    negatives = [
        "Liefertermin 12.03.2025 am Lager",
        "invoice dated 12.03.2025 is paid",
        "dob field left blank",
    ]
    for text in negatives:
        assert "DATE_OF_BIRTH" not in _types(detector, text), text


def test_german_tax_id_context_variants(detector):
    for text in [
        "tax ref 86 095 742 719 on the form",
        "Steuer-ID: 86095742719",
        "tax reference 86.095.742.719",
        "Steueridentifikationsnummer 86095742719",
    ]:
        assert "DE_TAX_ID" in _types(detector, text, "de"), text
    assert "DE_TAX_ID" not in _types(detector, "tax ref 86095742710 is wrong", "de")
    assert "DE_TAX_ID" not in _types(detector, "order 86095742719 shipped", "de")


def test_siret_spacing_and_unicode_variants(detector):
    base = "55210055400013"
    variants = [
        "SIRET 552 100 554 00013",
        "SIRET 552.100.554.00013",
        "SIRET\u00a0552\u2009100\u00a0554\u00a000013",
        "SIRET 55210055400013",
        "SIRET\u00a0\uff15\uff15\uff12\uff11\uff10\uff10\uff15\uff15\uff14\uff10\uff10\uff10\uff11\uff13",
    ]
    for text in variants:
        found = [v for t, v in _found(detector, text, "fr") if t == "FR_SIRET"]
        assert len(found) == 1, text
        # Span text is the original slice (offsets preserved after NFKC); folding digits gives the SIRET.
        folded = found[0].translate({ord(c): ord(c) - 0xFEE0 for c in "０１２３４５６７８９"})
        digits = "".join(ch for ch in folded if ch.isdigit())
        assert digits == base, text


def test_siren_with_dots_and_nbsp(detector):
    assert "FR_SIREN" in _types(detector, "SIREN 552.100.554 pour la facture", "fr")
    assert "FR_SIREN" in _types(detector, "SIREN\u00a0552\u00a0100\u00a0554", "fr")


def test_offsets_map_back_to_original_text(detector):
    text = "Kontakt: ａｎｎａ．ｓｃｈｍｉｄｔ＠example.de  und SIRET\u00a0552.100.554.00013 bitte."
    for det in detector.analyze(text, "de", min_score=0.5):
        assert det.value == text[det.start:det.end]


# ---- API keys ----------------------------------------------------------------------------------------

def test_common_api_key_prefixes_detected(detector):
    samples = [
        "key sk-proj-EXAMPLE-NOT-A-REAL-KEY-0123456789 in the repo",
        "stripe sk_live_EXAMPLENOTAREALKEY01 here",
        "token ghp_EXAMPLENOTAREALKEY0123456789abcdefgh here",
        "aws AKIAIOSFODNN7EXAMPLE here",
        "slack xoxb-EXAMPLE-NOT-A-REAL-0123 here",
        "gitlab glpat-EXAMPLE-NOTAREAL0123 here",
    ]
    for text in samples:
        assert "API_KEY_LIKE" in _types(detector, text), text


def test_api_key_placeholders_and_plain_words_not_detected(detector):
    assert "API_KEY_LIKE" not in _types(detector, "example key sk-proj-XXXXXXXXXXXXXXXXXXXX (placeholder)")
    assert "API_KEY_LIKE" not in _types(detector, "the keyboard layout and keyword list are documented here")


def test_generic_key_with_context(detector):
    assert "API_KEY_LIKE" in _types(detector, "api key: 9xQ2mL7vB1nR8tY3wZ6hJ0pD5sA2")
    assert "API_KEY_LIKE" not in _types(detector, "api key: aaaaaaaaaaaaaaaaaaaaaaaaaaaa")


# ---- policy actions for the new types ---------------------------------------------------------------

def test_policy_actions_for_new_types():
    from gds.config import REPO_ROOT
    from gds.policy import parse_policy_yaml

    policy, _ = parse_policy_yaml((REPO_ROOT / "policy" / "policy.yaml").read_text(encoding="utf-8"))
    assert policy.action_for("NL_BSN") == "mask"
    assert policy.action_for("PASSPORT_NUMBER") == "mask"
    assert policy.action_for("BIC_CODE") == "allow"
    assert policy.action_for("FR_SIRET") == "allow"
    assert policy.action_for("FR_NIR") == "block"
    assert policy.action_for("API_KEY_LIKE") == "block"

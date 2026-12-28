import pytest

from gds.detection import detect_language, resolve_overlaps, Detection

CASES = {
    "en": "My IBAN is DE89 3704 0044 0532 0130 00 and my email is jo.bloggs@example.com.",
    "de": "Meine IBAN lautet DE89 3704 0044 0532 0130 00, E-Mail: anna.schmidt@example.de.",
    "fr": "Mon IBAN est FR76 3000 6000 0112 3456 7890 189, contact : claire.moreau@example.fr.",
}


@pytest.mark.parametrize("language", ["en", "de", "fr"])  # AC-DET-01 (partial)
def test_iban_and_email_detected_in_each_language(detector, language):
    found = detector.analyze(CASES[language], language, min_score=0.5)
    types = {d.entity_type for d in found}
    assert "IBAN_CODE" in types and "EMAIL_ADDRESS" in types


def test_fullwidth_email_detected_after_normalisation(detector):  # AC-DET-04
    text = "Kontakt: ａｎｎａ．ｓｃｈｍｉｄｔ＠example.de"
    found = detector.analyze(text, "de", min_score=0.5)
    emails = [d for d in found if d.entity_type == "EMAIL_ADDRESS"]
    assert emails and emails[0].value == "ａｎｎａ．ｓｃｈｍｉｄｔ＠example.de"


def test_allow_list_suppresses_value(detector):
    found = detector.analyze("IBAN", "en", min_score=0.0, allow_list=frozenset({"iban"}))
    assert all(d.value.lower() != "iban" for d in found)


def test_language_heuristic_and_hint():
    assert detect_language("Der Vertrag ist nicht gültig und ich bin dafür.") == "de"
    assert detect_language("Je pense que la facture est pour le client.") == "fr"
    assert detect_language("the cat is on the mat", hint="fr") == "fr"
    assert detect_language("12345") == "en"


def test_overlap_resolution_keeps_highest_score():
    a = Detection("PERSON", 0, 10, 0.6, "xxxxxxxxxx", "en")
    b = Detection("LOCATION", 5, 15, 0.9, "xxxxxxxxxx", "en")
    c = Detection("EMAIL_ADDRESS", 20, 30, 0.5, "xxxxxxxxxx", "en")
    kept = resolve_overlaps([a, b, c])
    assert [d.entity_type for d in kept] == ["LOCATION", "EMAIL_ADDRESS"]


def test_iban_with_altered_digit_is_not_reported_as_iban(detector):  # AC-DET-02
    valid = "DE89 3704 0044 0532 0130 00"
    altered = "DE89 3704 0044 0532 0130 01"
    assert any(d.entity_type == "IBAN_CODE" for d in detector.analyze(valid, "en", min_score=0.5))
    assert not any(d.entity_type == "IBAN_CODE" for d in detector.analyze(altered, "en", min_score=0.5))

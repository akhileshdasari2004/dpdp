"""Regression tests for the v2 recognizers: reserved-domain e-mail, + phone candidates, anchored person names.

All values are synthetic: reserved .test/.example addresses, fictional names, the Ofcom drama-range number.
Negative cases are ordinary order, date and reference text.
"""

from __future__ import annotations

import pytest

from gds.detection import detect_language


def found(detector, text):
    lang = detect_language(text, None)
    return [(d.entity_type, d.value) for d in detector.analyze(text, lang, min_score=0.5, thresholds={"PHONE_NUMBER": 0.4})]


@pytest.mark.parametrize("text", [
    "Contact jane.roe@example.test today.",
    "Schreiben Sie an hans.beispiel@example.test bitte.",
    "Courriel : marie.exemple@example.test merci.",
    "Write to ops@service.invalid please.",
])
def test_reserved_domain_emails_are_detected(detector, text):
    emails = [v for t, v in found(detector, text) if t == "EMAIL_ADDRESS"]
    assert emails, "a reserved-domain address must be detected"
    assert emails[0] == emails[0].rstrip(".,;"), "the span must not include trailing punctuation"
    assert "@" in emails[0]


def test_reserved_domain_email_span_excludes_trailing_text(detector):
    values = [v for t, v in found(detector, "Mail jane.roe@example.test, thanks.") if t == "EMAIL_ADDRESS"]
    assert values == ["jane.roe@example.test"]


def test_unlabelled_drama_range_number_is_detected(detector):
    phones = [v for t, v in found(detector, "Call me on +44 7700 900123 after lunch.") if t == "PHONE_NUMBER"]
    assert phones == ["+44 7700 900123"]


def test_labelled_international_number_is_detected(detector):
    phones = [v for t, v in found(detector, "Telefon: +44 7700 900123") if t == "PHONE_NUMBER"]
    assert phones and "7700 900123" in phones[0]


@pytest.mark.parametrize("text, name", [
    ("Kunde Hans Beispiel, bitte um Rückruf.", "Hans Beispiel"),
    ("Candidate Marie Exemple, asks for an interview.", "Marie Exemple"),
    ("Customer Jane Roe (jane) asks about an invoice.", "Jane Roe"),
])
def test_context_anchored_names_are_detected(detector, text, name):
    persons = [v for t, v in found(detector, text) if t == "PERSON"]
    assert name in persons


@pytest.mark.parametrize("text", [
    "Order 4821 shipped on 12 March 2026 under invoice INV-20260312. Reference 90210.",
    "Zip 75001 and postcode SW1A 1AA are examples.",
    "The Customer Success team will call back.",
])
def test_ordinary_reference_text_has_no_new_phone_or_person(detector, text):
    types = {t for t, _ in found(detector, text)}
    assert "PHONE_NUMBER" not in types
    assert not [v for t, v in found(detector, text) if t == "PERSON"]

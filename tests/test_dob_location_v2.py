"""Regression tests for date-of-birth and location detection (v2).

Project-authored synthetic examples. Positive cases have an explicit date-of-birth context word, in English,
German, French and mixed-language text. Negative cases are meeting, invoice, deadline and order dates, which
must not be classed as date of birth. Location cases check street names and four-digit postcodes.
"""

from __future__ import annotations

import pytest

from gds.detection import detect_language


def dets(detector, text, language):
    return detector.analyze(text, language, min_score=0.5, allow_list=frozenset(), thresholds={"PHONE_NUMBER": 0.4})


@pytest.mark.parametrize("text, language, gold", [
    ("Applicant date of birth: 7 September 1992", "en", "7 September 1992"),
    ("Applicant's date of birth is 07/09/1992.", "en", "07/09/1992"),
    ("DOB: 1992-09-07 on the form", "en", "1992-09-07"),
    ("Born on March 3, 1979 in Leeds.", "en", "March 3, 1979"),
    ("Geburtsdatum: 17. Februar 1988", "de", "17. Februar 1988"),
    ("geboren am 3. Mai 1975 in Wien", "de", "3. Mai 1975"),
    ("Geb.-Datum: 17.02.1988", "de", "17.02.1988"),
    ("Date de naissance : le 8 mars 1991", "fr", "8 mars 1991"),
    ("né le 14 juin 1983 à Lyon", "fr", "14 juin 1983"),
    ("Date de naissance : 08/03/1991", "fr", "08/03/1991"),
    ("Candidate date of birth: 8 March 1991 (Geburtsdatum im Formular)", "en", "8 March 1991"),
])
def test_date_of_birth_positive_spans(detector, text, language, gold):
    values = [d.value for d in dets(detector, text, language) if d.entity_type == "DATE_OF_BIRTH"]
    assert gold in values


@pytest.mark.parametrize("text, language", [
    ("Meeting moved to 7 September 1992 at noon.", "en"),
    ("Invoice dated 8 März 1991 is attached.", "de"),
    ("Deadline: le 8 mars 1991 pour la remise.", "fr"),
    ("Order 4821 shipped on 12 March 2026.", "en"),
    ("Sitzung am 17. Februar 1988 verschoben.", "de"),
    ("The release date is 07/09/1992 for version 2.", "en"),
])
def test_ordinary_dates_are_not_date_of_birth(detector, text, language):
    assert not [d for d in dets(detector, text, language) if d.entity_type == "DATE_OF_BIRTH"]


def test_numeric_dob_with_impossible_date_is_rejected(detector):
    text = "Date of birth: 31/02/1992"
    assert not [d for d in dets(detector, text, "en") if d.entity_type == "DATE_OF_BIRTH"]


@pytest.mark.parametrize("text, language, street", [
    ("Wohnhaft in der Scheidgasse 128, Wien.", "de", "Scheidgasse 128"),
    ("Adresse: Riedbodenstrasse 4A, 3600 Thun", "de", "Riedbodenstrasse 4A"),
])
def test_german_street_addresses_are_location(detector, text, language, street):
    values = [d.value for d in dets(detector, text, language) if d.entity_type == "LOCATION"]
    assert any(street in v or v in street for v in values), values


def test_four_digit_postcode_and_locality_is_location(detector):
    values = [d.value for d in dets(detector, "Sie wohnt in 8610 Uster bei Zürich.", "de") if d.entity_type == "LOCATION"]
    assert "Uster" in values


def test_hyphenated_words_with_non_breaking_hyphen_are_one_token(detector):
    text = "Der Event\u2011Buch Ordner ist fertig."
    assert not [d for d in dets(detector, text, "de") if d.entity_type in ("PERSON", "LOCATION")]


def test_identifier_is_never_labelled_as_a_person(detector):
    text = "Referenz CHE-136.301.027 wurde bestätigt."
    persons = [d.value for d in dets(detector, text, "de") if d.entity_type == "PERSON"]
    assert not [v for v in persons if any(ch.isdigit() for ch in v)]

"""Optional alternative NER model: union rule, priority of structured spans, and fail-closed startup.

A fake model stands in for the real one, so these tests need neither torch nor transformers.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gds.app import create_app
from gds.config import REPO_ROOT, Settings
from gds.detection import Detector
from gds.ner_model import NerModel, NerUnavailable
from tests.conftest import ADMIN_KEY, CLIENT_KEY


class FakeNer:
    def __init__(self, spans):
        self._spans = spans

    def spans(self, text):
        return list(self._spans)


@pytest.fixture(scope="module")
def plain_detector():
    return Detector()


def test_model_adds_a_span_that_production_does_not_cover(plain_detector):
    text = "Das Wetter ist heute gut."
    start = text.index("heute")
    end = start + len("heute")
    assert not [d for d in plain_detector.analyze(text, "de") if d.start <= start < d.end]
    with_model = Detector(ner_model=FakeNer([("LOCATION", start, end)]))
    added = [d for d in with_model.analyze(text, "de") if d.source == "model"]
    assert len(added) == 1 and added[0].value == "heute" and added[0].entity_type == "LOCATION"


def test_model_span_over_a_production_span_of_another_type_is_not_added(plain_detector):
    text = "Zuständig ist Ravindra Oyelaran-Mbeki bei der Stadt."  # production labels this as LOCATION
    start = text.index("Ravindra")
    end = start + len("Ravindra Oyelaran-Mbeki")
    with_model = Detector(ner_model=FakeNer([("PERSON", start, end)]))
    found = with_model.analyze(text, "de")
    assert not [d for d in found if d.source == "model"]
    assert [d.value for d in found if d.entity_type == "LOCATION"][0] == "Ravindra Oyelaran-Mbeki"


def test_model_span_never_overrides_a_structured_span(plain_detector):
    text = "Mail jane.roe@example.org bitte."
    start = text.index("jane")
    end = text.index("@")
    with_model = Detector(ner_model=FakeNer([("PERSON", start, end)]))
    found = with_model.analyze(text, "en")
    email = [d for d in found if d.entity_type == "EMAIL_ADDRESS"]
    assert email and email[0].value == "jane.roe@example.org"
    assert not [d for d in found if d.entity_type == "PERSON" and d.source == "model"]


def test_model_span_respects_the_allow_list(plain_detector):
    text = "Hallo zusammen."
    with_model = Detector(ner_model=FakeNer([("PERSON", 0, 5)]))
    found = with_model.analyze(text, "de", allow_list=frozenset({"hallo"}))
    assert not [d for d in found if d.source == "model"]


def test_model_never_adds_an_identifier_type(plain_detector):
    text = "Referenz 4821 gesendet."
    with_model = Detector(ner_model=FakeNer([("ORGANIZATION", 9, 13), ("PERSON", 9, 13)]))
    found = with_model.analyze(text, "de")
    assert not [d for d in found if d.entity_type == "ORGANIZATION"]  # ORGANIZATION is not added
    assert not [d for d in found if d.entity_type == "PERSON" and any(ch.isdigit() for ch in d.value)]


def test_no_model_means_no_change(plain_detector):
    text = "Mail anna.schmidt@example.de, IBAN DE89 3704 0044 0532 0130 00."
    assert [(d.entity_type, d.start, d.end) for d in plain_detector.analyze(text, "de")] == \
           [(d.entity_type, d.start, d.end) for d in Detector().analyze(text, "de")]


def test_configured_model_that_cannot_load_stops_startup(tmp_path):
    settings = Settings(client_api_key=CLIENT_KEY, admin_api_key=ADMIN_KEY, db_path=tmp_path / "g.sqlite3",
                        policy_path=REPO_ROOT / "policy" / "policy.yaml", export_dir=tmp_path / "e",
                        ner_model_dir=str(tmp_path / "missing-model"))
    with pytest.raises(NerUnavailable):
        create_app(settings)


def test_ner_model_error_text_never_includes_the_path(tmp_path):
    with pytest.raises(NerUnavailable) as info:
        NerModel(str(tmp_path / "secret-location"))
    assert "secret-location" not in str(info.value)


def test_default_settings_leave_the_model_off():
    assert Settings.from_env({"GDS_CLIENT_API_KEY": "c" * 32, "GDS_ADMIN_API_KEY": "a" * 32}).ner_model_dir is None

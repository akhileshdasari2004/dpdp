"""Detection profiles. The strict profile is the default, standard is an explicit compatibility option, and the ML
profile never runs without its model. Model failures stop startup or refuse the request; they never silently skip
the model. The non-weakening rule for the shipped files is in tests/test_policy_strict.py.
"""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

import gds.providers as providers_module
from gds.app import create_app
from gds.config import ConfigError, REPO_ROOT, Settings
from gds.detection import Detector
from gds.ner_model import NerUnavailable
from gds.policy import parse_policy_yaml
from tests.conftest import ADMIN_KEY, CLIENT_KEY

ENV = {"GDS_CLIENT_API_KEY": CLIENT_KEY, "GDS_ADMIN_API_KEY": ADMIN_KEY}
HEADERS = {"Authorization": f"Bearer {CLIENT_KEY}"}
ADMIN_HEADERS = {"Authorization": f"Bearer {ADMIN_KEY}"}
STRICT = REPO_ROOT / "policy" / "policy-strict.yaml"
STANDARD = REPO_ROOT / "policy" / "policy.yaml"
CARD_TEXT = "Kartennummer 4111 1111 1111 1111."
EMAIL_TEXT = "Mail anna@example.test please."
LOW_ENTROPY_KEY = "sk_test_0000000000000000000000000000"


def _settings(tmp_path, **overrides) -> Settings:
    values = dict(client_api_key=CLIENT_KEY, admin_api_key=ADMIN_KEY, db_path=tmp_path / "gds.sqlite3",
                  export_dir=tmp_path / "exports")
    values.update(overrides)
    return Settings(**values)


def _chat(client, text):
    body = {"model": "gds-mock", "messages": [{"role": "user", "content": text}]}
    return client.post("/v1/chat/completions", json=body, headers=HEADERS)


# configuration ---------------------------------------------------------------------------------------------

def test_default_profile_is_strict_with_no_model():
    settings = Settings.from_env(dict(ENV))
    assert settings.profile == "strict"
    assert settings.policy_path == STRICT
    assert settings.ner_model_dir is None


def test_standard_is_an_explicit_compatibility_option():
    settings = Settings.from_env({**ENV, "GDS_PROFILE": "standard"})
    assert settings.profile == "standard"
    assert settings.policy_path == STANDARD


def test_unknown_profile_is_refused():
    with pytest.raises(ConfigError):
        Settings.from_env({**ENV, "GDS_PROFILE": "lenient"})


def test_ml_profile_requires_the_model_directory():
    with pytest.raises(ConfigError):
        Settings.from_env({**ENV, "GDS_PROFILE": "ml"})


def test_model_directory_is_refused_without_the_ml_profile(tmp_path):
    with pytest.raises(ConfigError):
        Settings.from_env({**ENV, "GDS_NER_MODEL_DIR": str(tmp_path)})
    with pytest.raises(ConfigError):
        Settings.from_env({**ENV, "GDS_PROFILE": "standard", "GDS_NER_MODEL_DIR": str(tmp_path)})


def test_ml_profile_uses_the_strict_policy_with_the_model(tmp_path):
    settings = Settings.from_env({**ENV, "GDS_PROFILE": "ml", "GDS_NER_MODEL_DIR": str(tmp_path)})
    assert settings.policy_path == STRICT
    assert settings.ner_model_dir == str(tmp_path)


# unavailable model never downgrades silently ---------------------------------------------------------------

def test_ml_profile_refuses_to_start_when_no_model_is_attached(tmp_path):
    settings = _settings(tmp_path, profile="ml", policy_path=STRICT, ner_model_dir=str(tmp_path))
    with pytest.raises(ConfigError):
        create_app(settings, detector=Detector())


def test_ml_profile_with_a_model_that_cannot_load_stops_startup(tmp_path):
    settings = _settings(tmp_path, profile="ml", policy_path=STRICT, ner_model_dir=str(tmp_path / "missing"))
    with pytest.raises(NerUnavailable):
        create_app(settings)


class FailingNer:
    """Stands in for a model that is attached but crashes while analysing text. It never returns a span."""

    def spans(self, text):
        raise RuntimeError("model crashed")


def test_model_failure_during_a_request_refuses_it_and_never_forwards(tmp_path, monkeypatch):
    calls = [0]
    original = providers_module.MockProvider.chat

    async def counting(self, messages, model):  # noqa: ANN001
        calls[0] += 1
        return await original(self, messages, model)

    monkeypatch.setattr(providers_module.MockProvider, "chat", counting)
    settings = _settings(tmp_path, profile="ml", policy_path=STRICT, ner_model_dir="unused")
    client = TestClient(create_app(settings, detector=Detector(ner_model=FailingNer())))
    response = _chat(client, EMAIL_TEXT)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "detection_unavailable"
    assert "anna@example.test" not in response.text
    assert calls[0] == 0, "nothing may reach the provider when the model fails"


# the strict default on high-risk material ------------------------------------------------------------------

def test_default_profile_blocks_card_and_low_entropy_key_and_masks_email(tmp_path, detector):
    client = TestClient(create_app(_settings(tmp_path), detector=detector))  # no policy_path: the default
    card = _chat(client, CARD_TEXT)
    assert card.status_code == 422 and card.json()["error"]["code"] == "blocked_by_policy"
    key = _chat(client, f'config api_key = "{LOW_ENTROPY_KEY}"')
    assert key.status_code == 422 and key.json()["error"]["code"] == "blocked_by_policy"
    assert LOW_ENTROPY_KEY not in key.text
    assert _chat(client, EMAIL_TEXT).status_code == 200


def test_standard_compatibility_profile_still_blocks_cards(tmp_path, detector):
    client = TestClient(create_app(_settings(tmp_path, policy_path=STANDARD), detector=detector))
    assert _chat(client, CARD_TEXT).status_code == 422


def test_standard_compatibility_profile_forwards_low_entropy_key_as_before(tmp_path, detector):
    # Documented behaviour of the standard profile: the entropy filter does not treat this value as a credential.
    client = TestClient(create_app(_settings(tmp_path, policy_path=STANDARD), detector=detector))
    assert _chat(client, f'config api_key = "{LOW_ENTROPY_KEY}"').status_code == 200


# stored policy --------------------------------------------------------------------------------------------

def test_stored_policy_that_differs_from_the_profile_is_warned_about_and_kept(tmp_path, detector, caplog):
    create_app(_settings(tmp_path, policy_path=STANDARD), detector=detector)  # the store keeps the standard policy
    caplog.set_level(logging.WARNING, logger="gds.app")
    app = create_app(_settings(tmp_path), detector=detector)  # now the default is strict
    assert any("differs from profile" in record.getMessage() for record in caplog.records)
    stored = TestClient(app).get("/admin/policy", headers=ADMIN_HEADERS).json()
    _, standard_sha = parse_policy_yaml(STANDARD.read_text(encoding="utf-8"))
    _, strict_sha = parse_policy_yaml(STRICT.read_text(encoding="utf-8"))
    assert stored["sha256"] == standard_sha != strict_sha


def test_fresh_store_takes_the_default_profile_policy(tmp_path, detector):
    app = create_app(_settings(tmp_path), detector=detector)
    stored = TestClient(app).get("/admin/policy", headers=ADMIN_HEADERS).json()
    _, strict_sha = parse_policy_yaml(STRICT.read_text(encoding="utf-8"))
    assert stored["sha256"] == strict_sha

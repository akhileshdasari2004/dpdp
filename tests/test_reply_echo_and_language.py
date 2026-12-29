"""The mock provider's echo is not redacted as new names, and short German and French text gets its own model.

All names and addresses here are synthetic. The existing demo tests run the standard profile, which does not scan
replies for names; these run the strict profile, the gateway default.
"""

from __future__ import annotations

import dataclasses

import pytest
from fastapi.testclient import TestClient

import gds.providers as providers_module
from gds.app import create_app
from gds.demo import SCENARIOS
from gds.detection import STOPWORDS, Detection, detect_language
from gds.providers import MockProvider, ProviderReply
from tests.conftest import CLIENT_KEY, ROOT

STRICT_POLICY = ROOT / "policy" / "policy-strict.yaml"


@pytest.mark.parametrize("scenario", [s for s in SCENARIOS if s.expected != "blocked"], ids=lambda s: s.scenario_id)
def test_demo_reply_under_the_strict_profile_is_the_label_and_the_original_text(settings, detector, scenario) -> None:
    demo = dataclasses.replace(settings, policy_path=STRICT_POLICY, demo_mode=True)
    body = TestClient(create_app(demo, detector=detector)).post(f"/demo/scenarios/{scenario.scenario_id}/run").json()
    assert body["restored_reply"] == MockProvider.LABEL + scenario.text


class LabelAndAddressDetector:
    """Stub: reports the mock label as an organisation, and an address only once it is in a provider reply."""

    ADDRESS = "lena@example.test"

    def analyze(self, text, language, **kwargs):  # noqa: ANN001
        found = []
        for entity, value in (("ORGANIZATION", "MOCK PROVIDER"), ("EMAIL_ADDRESS", self.ADDRESS)):
            start = text.find(value)
            if start >= 0 and text.startswith("["):
                found.append(Detection(entity, start, start + len(value), 0.9, value, language))
        return found


def chat(settings, monkeypatch, content: str, reply: str | None = None, system: str | None = None,
         model: str = "gds-mock") -> str:
    if reply is not None:
        async def scripted(self, messages, model):  # noqa: ANN001
            return ProviderReply(text=reply, model=model)

        monkeypatch.setattr(providers_module.MockProvider, "chat", scripted)
    strict = dataclasses.replace(settings, policy_path=STRICT_POLICY)
    messages = [{"role": "system", "content": system}] if system else []
    response = TestClient(create_app(strict, detector=LabelAndAddressDetector())).post(
        "/v1/chat/completions",
        json={"model": model, "messages": messages + [{"role": "user", "content": content}]},
        headers={"Authorization": f"Bearer {CLIENT_KEY}"},
    )
    assert response.status_code == 200
    return response.json()["choices"][0]["message"]["content"]


def test_an_exact_echo_is_not_redacted_for_names_but_still_is_for_identifiers(settings, monkeypatch) -> None:
    content = f"Write to {LabelAndAddressDetector.ADDRESS}."
    assert chat(settings, monkeypatch, content) == MockProvider.LABEL + "Write to [REDACTED:EMAIL_ADDRESS]."


@pytest.mark.parametrize("reply,system", [
    (MockProvider.LABEL + "hello, and more", None),  # adds text to the echo
    (MockProvider.LABEL + "hello ", None),  # differs by one space
    (MockProvider.LABEL + "be brief", "be brief"),  # echoes a message that is not the last user message
])
def test_any_other_mock_reply_is_scanned_for_organisations(settings, monkeypatch, reply, system) -> None:
    assert "[REDACTED:ORGANIZATION]" in chat(settings, monkeypatch, "hello", reply, system)


def test_a_real_provider_cannot_trigger_the_mock_exception(settings, monkeypatch) -> None:
    """A local model that returns the mock's label and the exact message is still scanned in full."""
    async def impersonate(self, messages, model):  # noqa: ANN001
        return ProviderReply(text=MockProvider.expected_reply(messages), model=model)

    monkeypatch.setattr(providers_module.OllamaProvider, "chat", impersonate)
    reply = chat(settings, monkeypatch, "hello", model="gds-ollama")
    assert "[REDACTED:ORGANIZATION]" in reply


@pytest.mark.parametrize("text,language", [
    ("Kannst du mir das kurz erklären?", "de"),
    ("Schreib eine freundliche Absage.", "de"),
    ("Wie lautet die Regel für Kommas?", "de"),
    ("Peux-tu m'expliquer cela rapidement ?", "fr"),
    ("Traduis cette phrase en anglais.", "fr"),
    ("Pouvez-vous raccourcir ce texte ?", "fr"),
    ("Can you explain this quickly?", "en"),
    # German and French names in an English sentence must not change the model.
    ("Can you call Jürgen about the invoice?", "en"),
    ("Ask Zoë and René.", "en"),
])
def test_language_of_short_text_without_a_hint(text, language) -> None:
    assert detect_language(text) == language


def test_no_stop_word_counts_for_two_languages() -> None:
    assert not STOPWORDS["en"] & STOPWORDS["de"]
    assert not STOPWORDS["en"] & STOPWORDS["fr"]
    assert not STOPWORDS["de"] & STOPWORDS["fr"]

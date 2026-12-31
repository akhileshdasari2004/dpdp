"""Phase 3 privacy hardening: deterministic lifecycle, isolation, reply scanning and fail-closed behaviour.

Every test uses synthetic values only. Providers are in-process stubs, so these tests need no network and no model.
"""

from __future__ import annotations

import asyncio
import random
import re
import sqlite3
from pathlib import Path

import pytest

import gds.gateway as gateway_module
from gds.gateway import GatewayError
from gds.masking import UNRESOLVED_MARKER, MapClosedError, RequestMap
from gds.policy import parse_policy_yaml
from gds.providers import ChatMessageIn, ProviderReply
from gds.config import REPO_ROOT
from tests.conftest import without_server_numbers

ROUTE = "/v1/chat/completions"
IBAN = "DE89 3704 0044 0532 0130 00"
EMAIL = "anna.schmidt@example.de"


PH_RE = re.compile(r"<([A-Z][A-Z_]*)_(\d+)_([0-9a-f]{12})>")


def _ph(text: str, entity: str, n: int = 1) -> str:
    """The placeholder this request issued for `entity` number `n`, read from the text the provider received."""
    for m in PH_RE.finditer(text):
        if m.group(1) == entity and int(m.group(2)) == n:
            return m.group(0)
    raise AssertionError(f"no {entity}_{n} placeholder in provider text")


def _nonce(text: str) -> str:
    match = PH_RE.search(text)
    assert match, "no placeholder in provider text"
    return match.group(3)


class StubProvider:
    """Records what it receives. Replies with a fixed text, a function of the received text, or an echo."""

    name = "mock"

    def __init__(self, reply: str | None = None, error: Exception | None = None, delay: float = 0.0) -> None:
        self.reply = reply
        self.error = error
        self.delay = delay
        self.received: list[list[str]] = []

    async def chat(self, messages: list[ChatMessageIn], model: str) -> ProviderReply:
        self.received.append([m.content for m in messages])
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error is not None:
            raise self.error
        last_user = [m.content for m in messages if m.role == "user"][-1]
        if callable(self.reply):
            return ProviderReply(text=self.reply(last_user), model=model)
        if self.reply is not None:
            return ProviderReply(text=self.reply, model=model)
        return ProviderReply(text=f"echo: {last_user}", model=model)


def _run(gateway, request_id: str, text: str, language: str | None = None):
    return gateway.chat(
        request_id=request_id,
        route=ROUTE,
        model="gds-mock",
        messages=[ChatMessageIn(role="user", content=text)],
        language_hint=language,
    )


def _content(result) -> str:
    return result.body["choices"][0]["message"]["content"]


def _db_bytes(settings) -> bytes:
    return Path(settings.db_path).read_bytes()


# ---- deterministic placeholder lifecycle (replaces the garbage-collector test) ------------------------

def test_request_map_is_closed_and_empty_after_success(app, monkeypatch):
    created: list[RequestMap] = []

    class Recording(RequestMap):
        def __init__(self) -> None:
            super().__init__()
            created.append(self)

    monkeypatch.setattr(gateway_module, "RequestMap", Recording)
    gateway = app.state.gateway
    gateway.providers["mock"] = StubProvider()
    asyncio.run(_run(gateway, "lc-ok", f"IBAN {IBAN}"))
    assert len(created) == 1
    request_map = created[0]
    assert request_map.is_closed and len(request_map) == 0
    with pytest.raises(MapClosedError):
        request_map.restore("<IBAN_CODE_1>")


def test_request_map_is_closed_after_provider_failure(app, monkeypatch):
    created: list[RequestMap] = []

    class Recording(RequestMap):
        def __init__(self) -> None:
            super().__init__()
            created.append(self)

    monkeypatch.setattr(gateway_module, "RequestMap", Recording)
    gateway = app.state.gateway
    gateway.providers["mock"] = StubProvider(error=RuntimeError("upstream exploded"))
    with pytest.raises(GatewayError):
        asyncio.run(_run(gateway, "lc-fail", f"IBAN {IBAN}"))
    assert created and created[0].is_closed and len(created[0]) == 0


def test_closed_map_refuses_every_operation():
    request_map = RequestMap()
    request_map.clear()
    with pytest.raises(MapClosedError):
        request_map.mask("x", [])
    with pytest.raises(MapClosedError):
        request_map.neutralise_unknown("<A_1>")
    with pytest.raises(MapClosedError):
        request_map.issued_spans("<A_1>")


def test_placeholder_text_is_not_expanded_twice():
    from gds.detection import Detection

    request_map = RequestMap()
    value = "<EMAIL_ADDRESS_1>"  # a value that itself looks like a placeholder
    det = Detection("IBAN_CODE", 0, len(value), 0.9, value, "en")
    masked = request_map.mask(value, [det])
    restored, count, unresolved = request_map.restore(masked)
    assert restored == value and count == 1 and unresolved == 0
    request_map.clear()


# ---- isolation ---------------------------------------------------------------------------------------

def test_concurrent_requests_never_see_each_others_values(app):  # AC-AUD-03 / isolation
    gateway = app.state.gateway
    stub = StubProvider(delay=0.0)
    gateway.providers["mock"] = stub
    rng = random.Random(7)

    async def one(i: int):
        await asyncio.sleep(rng.uniform(0, 0.01))
        email = f"person{i}.synthetic@example.org"
        result = await _run(gateway, f"cc{i:03d}", f"Hallo, meine Adresse ist {email}.", "de")
        return email, _content(result)

    async def many():
        return await asyncio.gather(*[one(i) for i in range(20)])

    results = asyncio.run(many())
    all_emails = [email for email, _ in results]
    for email, content in results:
        assert email in content
        assert sum(other in content for other in all_emails) == 1  # only its own value
    for forwarded in stub.received:
        joined = " ".join(forwarded)
        assert "@" not in joined and "synthetic" not in joined  # the provider saw placeholders only


def test_placeholder_from_another_request_is_not_restored(app):
    """Request B is handed request A's real placeholder. It must not be restored, because B's map did not issue it."""
    gateway = app.state.gateway
    captured: dict[str, str] = {}

    def reply_a(received: str) -> str:
        captured["token"] = _ph(received, "EMAIL_ADDRESS")
        return f"Antwort mit {captured['token']} hier."

    gateway.providers["mock"] = StubProvider(reply=reply_a)
    first = asyncio.run(_run(gateway, "iso-a", f"Mail {EMAIL}", "de"))
    assert EMAIL in _content(first)  # request A's own value restored for request A

    gateway.providers["mock"] = StubProvider(reply=f"Antwort mit {captured['token']} hier.")
    second = asyncio.run(_run(gateway, "iso-b", "Kein Personenbezug hier.", "de"))
    assert EMAIL not in _content(second)
    assert captured["token"] not in _content(second)
    assert UNRESOLVED_MARKER in _content(second)


def test_placeholder_nonce_differs_between_requests(app):  # opaque per-request namespace
    gateway = app.state.gateway
    nonces: list[str] = []
    gateway.providers["mock"] = StubProvider(reply=lambda received: (nonces.append(_nonce(received)) or "ok"))
    for i in range(5):
        asyncio.run(_run(gateway, f"ns-{i}", f"Mail {EMAIL}", "de"))
    assert len(nonces) == 5 and len(set(nonces)) == 5


# ---- restoration only for explicitly authorised placeholders -----------------------------------------

def test_only_issued_placeholders_are_restored(app):
    gateway = app.state.gateway

    def reply(received: str) -> str:
        nonce = _nonce(received)
        return (
            f"IBAN {_ph(received, 'IBAN_CODE')}, mail {_ph(received, 'EMAIL_ADDRESS')}, "
            f"other <EMAIL_ADDRESS_9_{nonce}>, phone <PHONE_NUMBER_1_000000000000>."
        )

    gateway.providers["mock"] = StubProvider(reply=reply)
    result = asyncio.run(_run(gateway, "auth-1", f"IBAN {IBAN} und {EMAIL}", "de"))
    content = _content(result)
    assert IBAN in content and EMAIL in content
    assert "<EMAIL_ADDRESS_9_" not in content and "<PHONE_NUMBER_1_" not in content
    assert content.count(UNRESOLVED_MARKER) == 2


def test_allowed_entity_placeholder_is_not_restorable(app):
    gateway = app.state.gateway
    # "Hallo" is on the allow list, so it is never masked and never gets a placeholder.
    gateway.providers["mock"] = StubProvider(reply=lambda received: f"<PERSON_1_{_nonce(received)}> sagt hallo.")
    result = asyncio.run(_run(gateway, "auth-2", "Hallo, mein IBAN ist " + IBAN, "de"))
    assert UNRESOLVED_MARKER in _content(result)


# ---- provider reply scanning -----------------------------------------------------------------------

def test_new_sensitive_value_in_reply_is_redacted(app):
    gateway = app.state.gateway
    gateway.providers["mock"] = StubProvider(reply="Bitte schreiben Sie an other.person@example.net.")
    result = asyncio.run(_run(gateway, "rs-1", "Hallo, wie geht es Ihnen?", "de"))
    content = _content(result)
    assert "other.person@example.net" not in content
    assert "[REDACTED:EMAIL_ADDRESS]" in content


def test_blocked_value_in_reply_stops_the_response(client, client_headers, app):
    gateway = app.state.gateway
    gateway.providers["mock"] = StubProvider(reply="Die Karte lautet 4111 1111 1111 1111.")
    response = client.post(
        "/v1/chat/completions",
        json={"model": "gds-mock", "messages": [{"role": "user", "content": "Hallo"}]},
        headers=client_headers,
    )
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "provider_reply_blocked"
    assert "4111" not in without_server_numbers(response.text)


def test_reply_scan_result_is_not_returned_when_scan_fails(app, monkeypatch):
    gateway = app.state.gateway
    gateway.providers["mock"] = StubProvider(reply=f"Antwort {EMAIL} ist bekannt.")
    real = gateway.detector.analyze
    calls = {"n": 0}

    def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:  # first call is request detection; second is the reply scan
            raise RuntimeError("engine crashed")
        return real(*args, **kwargs)

    monkeypatch.setattr(gateway.detector, "analyze", flaky)
    with pytest.raises(GatewayError) as info:
        asyncio.run(_run(gateway, "rs-fail", "Hallo", "de"))
    assert info.value.code == "reply_scan_unavailable" and info.value.status == 503


# ---- fail closed -----------------------------------------------------------------------------------

def test_detection_failure_sends_nothing(app, monkeypatch):
    gateway = app.state.gateway
    stub = StubProvider()
    gateway.providers["mock"] = stub

    def broken(*args, **kwargs):
        raise RuntimeError("model missing")

    monkeypatch.setattr(gateway.detector, "analyze", broken)
    with pytest.raises(GatewayError) as info:
        asyncio.run(_run(gateway, "fc-1", f"Mail {EMAIL}"))
    assert info.value.code == "detection_unavailable"
    assert stub.received == []


def test_masking_failure_sends_nothing_and_closes_map(app, monkeypatch):
    created: list[RequestMap] = []

    class Recording(RequestMap):
        def __init__(self) -> None:
            super().__init__()
            created.append(self)

        def mask(self, text, detections):
            raise RuntimeError("masking bug")

    monkeypatch.setattr(gateway_module, "RequestMap", Recording)
    gateway = app.state.gateway
    stub = StubProvider()
    gateway.providers["mock"] = stub
    with pytest.raises(GatewayError) as info:
        asyncio.run(_run(gateway, "mf-1", f"Mail {EMAIL}"))
    assert info.value.code == "masking_failed"
    assert stub.received == []
    assert created[0].is_closed


def test_provider_exception_cannot_leak_values(client, client_headers, settings):
    """A careless adapter puts the original value into its exception message. Nothing may echo it."""
    secret = "leak-canary-anna.schmidt@example.de"
    from gds.app import create_app  # noqa: F401  (ensures the same app wiring)

    app_gateway = client.app.state.gateway
    app_gateway.providers["mock"] = StubProvider(error=RuntimeError(f"upstream said {secret}"))
    response = client.post(
        "/v1/chat/completions",
        json={"model": "gds-mock", "messages": [{"role": "user", "content": f"Mail {EMAIL}"}]},
        headers=client_headers,
    )
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "provider_error"
    assert secret not in response.text and EMAIL not in response.text
    assert EMAIL.encode() not in _db_bytes(settings)


def test_invalid_stored_policy_fails_closed(app, settings):
    gateway = app.state.gateway
    stub = StubProvider()
    gateway.providers["mock"] = stub
    gateway.store.save_policy("mode: anything-goes\nunknown_key: 1\n", "0" * 64, "2026-12-22T00:00:00+00:00")
    with pytest.raises(GatewayError) as info:
        asyncio.run(_run(gateway, "pol-1", "Hallo"))
    assert info.value.code == "policy_invalid_stored"
    assert stub.received == []


def test_timeout_and_provider_codes_are_fixed_strings(app):
    from gds.providers import ProviderError

    gateway = app.state.gateway
    gateway.providers["mock"] = StubProvider(error=ProviderError("provider_timeout"))
    with pytest.raises(GatewayError) as info:
        asyncio.run(_run(gateway, "to-1", f"Mail {EMAIL}"))
    assert info.value.status == 504 and info.value.code == "provider_timeout"
    rows = gateway.store.query_audit(None, None)
    row = next(r for r in rows if r["request_id"] == "to-1")
    assert row["error_code"] == "provider_timeout" and row["status"] == 504


def test_name_in_reply_is_not_redacted_but_structured_value_is(app):  # P3-2 residual-risk rule
    gateway = app.state.gateway
    gateway.providers["mock"] = StubProvider(reply="Sehr geehrte Frau Brandt, schreiben Sie an x.person@example.net.")
    result = asyncio.run(_run(gateway, "unscanned-1", "Hallo", "de"))
    content = _content(result)
    assert "x.person@example.net" not in content and "[REDACTED:EMAIL_ADDRESS]" in content
    assert "Brandt" in content  # NER-only type: documented as not redacted in replies

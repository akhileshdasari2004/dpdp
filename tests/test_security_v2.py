"""Version 2 security tests: input framing, rate limiting, fault injection, and no-leak checks.

All values are synthetic. Test cards and keys are public examples or obviously fake. Providers and detectors are
in-process stubs, so no network is used.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from gds.app import create_app
from gds.config import REPO_ROOT, Settings
from gds.providers import ProviderError, ProviderReply
from gds.ratelimit import TokenBucketLimiter
from tests.conftest import ADMIN_KEY, CLIENT_KEY

ROUTE = "/v1/chat/completions"
EMAIL = "fiona.rossi.test@example.org"
IBAN = "DE89 3704 0044 0532 0130 00"
CARD = "4111 1111 1111 1111"  # a published public test number
PHONE = "+44 20 7946 0958"
SEEDED = [EMAIL, IBAN, CARD, PHONE]
AUTH = {"Authorization": f"Bearer {CLIENT_KEY}", "Content-Type": "application/json"}


def _settings(tmp_path: Path, **overrides) -> Settings:
    values = dict(
        client_api_key=CLIENT_KEY,
        admin_api_key=ADMIN_KEY,
        db_path=tmp_path / "gds.sqlite3",
        policy_path=REPO_ROOT / "policy" / "policy.yaml",
        export_dir=tmp_path / "exports",
    )
    values.update(overrides)
    return Settings(**values)


def _body(text: str) -> bytes:
    return json.dumps({"model": "gds-mock", "messages": [{"role": "user", "content": text}]}).encode()


def _text(text: str) -> str:
    """Allowed-path text: email, IBAN and phone (all masked). The card is kept out, because it is blocked."""
    return f"Mail {EMAIL}, IBAN {IBAN}, phone {PHONE}. {text}"


class Recording:
    """Wraps a provider and records every payload it receives, plus the exception message it raises."""

    def __init__(self, inner=None, error: Exception | None = None) -> None:
        self.inner = inner
        self.error = error
        self.payloads: list[str] = []

    async def chat(self, messages, model):
        self.payloads.extend(m.content for m in messages)
        if self.error is not None:
            raise self.error
        return await self.inner.chat(messages, model)


def _with_provider(app, provider):
    app.state.gateway.providers["mock"] = provider
    return provider


# ---- input framing ----------------------------------------------------------------------------------

def test_duplicate_content_length_is_refused(app, client):
    body = _body("hallo")
    headers = httpx.Headers([("authorization", AUTH["Authorization"]), ("content-type", "application/json"),
                             ("content-length", str(len(body))), ("content-length", str(len(body)))])
    response = client.post(ROUTE, content=body, headers=headers)
    assert response.status_code == 400 and response.json()["error"]["code"] == "bad_framing"


def test_non_digit_content_length_is_refused_not_bypassed(app, client):
    body = _body("x" * 400)
    headers = httpx.Headers([("authorization", AUTH["Authorization"]), ("content-type", "application/json"),
                             ("content-length", "+%d" % len(body))])
    response = client.post(ROUTE, content=body, headers=headers)
    assert response.status_code == 400 and response.json()["error"]["code"] == "bad_framing"


def test_non_json_content_type_is_refused_before_detection(app, client, monkeypatch):
    called = []
    monkeypatch.setattr(app.state.gateway.detector, "analyze", lambda *a, **k: called.append(1) or [])
    response = client.post(ROUTE, content=_body(_text("x")), headers={
        "Authorization": AUTH["Authorization"], "Content-Type": "text/plain"})
    assert response.status_code == 415 and response.json()["error"]["code"] == "unsupported_media_type"
    assert called == []


def test_oversized_body_is_refused_before_detection(tmp_path, detector, monkeypatch):
    app = create_app(_settings(tmp_path, max_body_bytes=200), detector=detector)
    client = TestClient(app)
    called = []
    monkeypatch.setattr(app.state.gateway.detector, "analyze", lambda *a, **k: called.append(1) or [])
    response = client.post(ROUTE, content=_body(_text("y" * 400)), headers=AUTH)
    assert response.status_code == 413 and response.json()["error"]["code"] == "request_too_large"
    assert called == []


def test_chunked_body_is_refused(app, client):
    def gen():
        yield _body("hallo")
    response = client.post(ROUTE, content=gen(), headers={"Authorization": AUTH["Authorization"],
                                                          "Content-Type": "application/json"})
    assert response.status_code == 411


# ---- rate limiting ---------------------------------------------------------------------------------

def test_rate_limit_refuses_after_budget_without_provider_call(tmp_path, detector):
    app = create_app(_settings(tmp_path, rate_limit_per_minute=3), detector=detector)
    client = TestClient(app)
    provider = _with_provider(app, Recording(inner=app.state.gateway.providers["mock"]))
    statuses = [client.post(ROUTE, content=_body("hallo"), headers=AUTH).status_code for _ in range(4)]
    assert statuses == [200, 200, 200, 429]
    assert len(provider.payloads) == 3  # the refused request never reached the provider
    refused = client.post(ROUTE, content=_body("hallo"), headers=AUTH)
    assert refused.json()["error"]["code"] == "rate_limited" and refused.json()["error"]["retry_after_s"] >= 1
    rows = sqlite3.connect(tmp_path / "gds.sqlite3").execute(
        "select status, error_code from audit_events where error_code = 'rate_limited'").fetchall()
    assert len(rows) >= 1 and rows[0][0] == 429


def test_token_bucket_refills_and_is_bounded():
    now = [0.0]
    limiter = TokenBucketLimiter(per_minute=60, max_identities=2, clock=lambda: now[0])
    assert [limiter.allow("k-one")[0] for _ in range(60)] == [True] * 60
    allowed, retry = limiter.allow("k-one")
    assert not allowed and 0 < retry <= 1.0
    now[0] += 1.0  # one token per second at 60 per minute
    assert limiter.allow("k-one")[0] is True
    limiter.allow("k-two")
    limiter.allow("k-three")
    assert len(limiter) == 2  # bounded: the least recently used identity was dropped


def test_limiter_never_keeps_the_raw_key():
    limiter = TokenBucketLimiter(per_minute=5)
    secret = "super-secret-client-key-value-0123456789"
    limiter.allow(secret)
    stored = " ".join(limiter._buckets.keys())
    assert secret not in stored and len(next(iter(limiter._buckets))) == 64


def test_limiter_cannot_be_disabled():
    with pytest.raises(ValueError):
        TokenBucketLimiter(per_minute=0)


# ---- fault injection -------------------------------------------------------------------------------

class BrokenDetector:
    def __init__(self, inner, message: str) -> None:
        self.inner = inner
        self.message = message

    def analyze(self, *args, **kwargs):
        raise RuntimeError(self.message)


def test_detector_failure_fails_closed_without_echo(app, client):
    gateway = app.state.gateway
    gateway.detector = BrokenDetector(gateway.detector, f"boom {EMAIL}")
    provider = _with_provider(app, Recording(inner=gateway.providers["mock"]))
    response = client.post(ROUTE, content=_body(_text("z")), headers=AUTH)
    assert response.status_code == 503 and response.json()["error"]["code"] == "detection_unavailable"
    assert provider.payloads == []
    for value in SEEDED:
        assert value not in response.text and "boom" not in response.text


def test_provider_exception_message_is_not_echoed(app, client):
    provider = _with_provider(app, Recording(error=RuntimeError(f"upstream said {EMAIL} {IBAN}")))
    response = client.post(ROUTE, content=_body(_text("z")), headers=AUTH)
    assert response.status_code == 502 and response.json()["error"]["code"] == "provider_error"
    assert EMAIL not in response.text and IBAN not in response.text and "upstream" not in response.text


def test_provider_timeout_maps_to_504_and_no_value_is_echoed(app, client):
    _with_provider(app, Recording(error=ProviderError("provider_timeout")))
    response = client.post(ROUTE, content=_body(_text("z")), headers=AUTH)
    assert response.status_code == 504
    for value in SEEDED:
        assert value not in response.text


def test_invalid_stored_policy_stops_all_traffic(app, client):
    store = app.state.store
    store.save_policy("mode: banana\n", "0" * 64, "2026-12-28T00:00:00+00:00")
    provider = _with_provider(app, Recording(inner=app.state.gateway.providers["mock"]))
    response = client.post(ROUTE, content=_body(_text("z")), headers=AUTH)
    assert response.status_code == 503 and response.json()["error"]["code"] == "policy_invalid_stored"
    assert provider.payloads == []


def test_provider_reply_with_new_card_blocks_response(app, client):
    class Reply:
        async def chat(self, messages, model):
            return ProviderReply(text=f"Your card is {CARD}.", model=model)

    _with_provider(app, Reply())
    response = client.post(ROUTE, content=_body("hallo"), headers=AUTH)
    assert response.status_code == 502 and response.json()["error"]["code"] == "provider_reply_blocked"
    assert CARD not in response.text


# ---- no-leak across provider payloads, audit rows, logs and error bodies ---------------------------

def test_protected_values_never_leave_the_gateway_except_to_the_caller(tmp_path, detector, caplog, capsys):
    app = create_app(_settings(tmp_path, rate_limit_per_minute=8), detector=detector)
    client = TestClient(app)
    provider = _with_provider(app, Recording(inner=app.state.gateway.providers["mock"]))
    error_bodies: list[str] = []

    ok = client.post(ROUTE, content=_body(_text("ok")), headers=AUTH)  # allowed path, values restored for caller
    assert ok.status_code == 200 and EMAIL in ok.text
    blocked = client.post(ROUTE, content=_body(f"card {CARD}"), headers=AUTH)  # blocked by policy
    assert blocked.status_code == 422
    error_bodies.append(blocked.text)
    bad = httpx.Headers([("authorization", AUTH["Authorization"]), ("content-type", "application/json"),
                         ("content-length", "1"), ("content-length", "2")])
    error_bodies.append(client.post(ROUTE, content=_body(_text("framing")), headers=bad).text)
    error_bodies.append(client.post(ROUTE, content=_body(_text("type")),
                                    headers={"Authorization": AUTH["Authorization"], "Content-Type": "text/plain"}).text)
    for _ in range(8):  # exhaust the budget (8 counted requests) to reach the 429 path
        response = client.post(ROUTE, content=_body(_text("spam")), headers=AUTH)
        if response.status_code == 429:
            error_bodies.append(response.text)
    assert any("rate_limited" in body for body in error_bodies)

    # 1. provider-side payloads hold placeholders only
    joined_provider = " ".join(provider.payloads)
    for value in SEEDED:
        assert value not in joined_provider
    # 2. refused responses carry no protected value
    for body in error_bodies:
        for value in SEEDED:
            assert value not in body
    # 3. every table in the audit database holds no protected value
    conn = sqlite3.connect(tmp_path / "gds.sqlite3")
    for (table,) in conn.execute("select name from sqlite_master where type='table'").fetchall():
        for row in conn.execute(f"select * from {table}").fetchall():
            for cell in row:
                for value in SEEDED:
                    assert value not in str(cell), (table, value)
    conn.close()
    # 4. logs and console output hold no protected value
    captured = caplog.text + capsys.readouterr().out + capsys.readouterr().err
    for value in SEEDED:
        assert value not in captured


# ---- adversarial placeholder cases ------------------------------------------------------------------

from gds.detection import Detection  # noqa: E402
from gds.masking import UNRESOLVED_MARKER, RequestMap  # noqa: E402


def _issued_map(value: str = EMAIL):
    rmap = RequestMap()
    text = f"x {value} y"
    rmap.mask(text, [Detection("EMAIL_ADDRESS", 2, 2 + len(value), 1.0, value, "en")])
    return rmap


def test_fullwidth_brackets_are_not_restored():
    rmap = _issued_map()
    token = f"<EMAIL_ADDRESS_1_{rmap.nonce}>"
    fake = "\uff1c" + token[1:-1] + "\uff1e"  # full-width < and >
    restored, count, _ = rmap.restore(fake)
    assert count == 0 and EMAIL not in restored


def test_zero_width_inside_placeholder_is_not_restored():
    rmap = _issued_map()
    token = f"<EMAIL_ADDRESS_1_{rmap.nonce}>"
    broken = token.replace("_1_", "_1\u200b_")
    restored, count, _ = rmap.restore(broken)
    assert count == 0 and EMAIL not in restored


def test_uppercase_nonce_is_not_treated_as_placeholder():
    rmap = _issued_map()
    upper = f"<EMAIL_ADDRESS_1_{rmap.nonce.upper()}>"
    restored, count, unresolved = rmap.restore(upper)
    assert count == 0 and restored == upper and unresolved == 0


def test_overlong_number_is_not_restored():
    rmap = _issued_map()
    restored, count, _ = rmap.restore(f"<EMAIL_ADDRESS_9999999999999999999_{rmap.nonce}>")
    assert count == 0 and EMAIL not in restored


def test_user_typed_placeholder_is_not_restored_through_the_gateway(app, client):
    """The caller types a placeholder that looks valid. It is not this request's, so it is never restored."""
    fake = "<EMAIL_ADDRESS_1_0123456789ab>"
    provider = _with_provider(app, Recording(inner=app.state.gateway.providers["mock"]))
    response = client.post(ROUTE, content=_body(f"Mail {EMAIL} und {fake}"), headers=AUTH)
    assert response.status_code == 200
    content = response.json()["choices"][0]["message"]["content"]
    assert EMAIL in content  # the real value, masked and restored for this request
    assert fake not in content or UNRESOLVED_MARKER in content
    assert EMAIL not in " ".join(provider.payloads)


def test_provider_reply_with_guessed_nonce_is_not_restored(app, client):
    class Guess:
        async def chat(self, messages, model):
            return ProviderReply(text="<EMAIL_ADDRESS_1_aaaaaaaaaaaa> and <PERSON_1_bbbbbbbbbbbb>", model=model)

    _with_provider(app, Guess())
    response = client.post(ROUTE, content=_body(f"Mail {EMAIL}"), headers=AUTH)
    assert response.status_code == 200
    content = response.json()["choices"][0]["message"]["content"]
    assert EMAIL not in content and content.count(UNRESOLVED_MARKER) == 2

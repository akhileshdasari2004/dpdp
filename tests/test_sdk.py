"""Python SDK (sdk/python) against the application in process, and against stub transports for failure cases."""

from __future__ import annotations

import sys
import traceback
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from gds.app import create_app
from gds.config import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT / "sdk" / "python"))

from gdpr_shield import (  # noqa: E402
    APIError,
    AuthenticationError,
    BatchItem,
    BlockedByPolicyError,
    ConfigurationError,
    GDPRShield,
    RateLimitError,
    RequestTimeoutError,
    ResponseError,
    ServiceUnavailableError,
    TransportError,
    ValidationError,
)

EMAIL = "anna.schmidt@example.org"
CARD = "4111 1111 1111 1111"  # public test card number
CANARY = "canary-text-7391"
STUB_KEY = "stub-key"


@pytest.fixture
def shield(client, settings) -> GDPRShield:
    return GDPRShield(settings.client_api_key, http_client=client)


def stub(handler, **options) -> GDPRShield:
    return GDPRShield(STUB_KEY, http_client=httpx.Client(transport=httpx.MockTransport(handler)), **options)


def rendered(exc: BaseException) -> str:
    """Everything a log or error report would normally show for an exception."""
    return "".join(traceback.format_exception(exc)) + repr(exc) + repr(vars(exc))


def assert_clean(exc: BaseException, *secrets: str) -> None:
    shown = rendered(exc)
    for secret in secrets:
        assert secret not in shown
    assert exc.__context__ is None and exc.__cause__ is None


# against the application ---------------------------------------------------------------------------------------
def test_health_ready_capabilities(shield):
    assert shield.health() is True
    assert shield.ready() is True
    caps = shield.capabilities()
    assert caps.offsets == "unicode_code_points" and caps.reversible is False
    assert "active" in caps.policies
    assert caps.limits.max_batch_items == 50


def test_detect_offsets_are_code_points(shield):
    text = f"\U0001F600\U0001F600 Contact: {EMAIL} today"
    result = shield.detect(text, language="en")
    emails = [e for e in result.entities if e.type == "EMAIL_ADDRESS"]
    assert [text[e.start : e.end] for e in emails] == [EMAIL]
    assert result.language == "en" and result.language_source == "request"
    assert result.request_id and result.policy.sha256


def test_redact_and_styles(shield):
    numbered = shield.redact(f"Write to {EMAIL}.", language="en")
    assert EMAIL not in numbered.redacted_text and "[EMAIL_ADDRESS_1]" in numbered.redacted_text
    label = shield.redact(f"Write to {EMAIL}.", language="en", style="label")
    assert "[EMAIL_ADDRESS]" in label.redacted_text
    assert EMAIL not in repr(numbered) and "redacted_text" not in repr(numbered)


def test_check_fails_closed_on_block(shield):
    allowed = shield.check("The meeting room is free.", language="en")
    assert allowed.raise_if_blocked() is allowed
    result = shield.check(f"My card is {CARD}.", language="en")
    assert result.decision == "block" and "CREDIT_CARD" in result.blocking_types
    with pytest.raises(BlockedByPolicyError) as caught:
        result.raise_if_blocked()
    assert caught.value.entity_counts["CREDIT_CARD"] == 1
    assert caught.value.request_id == result.request_id
    assert CARD not in rendered(caught.value)


def test_batch_all_operations_and_item_forms(shield):
    items = [f"Mail {EMAIL}", BatchItem("card", f"Card {CARD}", "en"), {"id": "plain", "text": "Nothing here."}]
    redacted = shield.batch("redact", items)
    assert [r.id for r in redacted.results] == ["0", "card", "plain"]
    assert redacted.decision == "block" and redacted.blocked
    assert all(CARD not in (r.redacted_text or "") and EMAIL not in (r.redacted_text or "") for r in redacted.results)
    with pytest.raises(BlockedByPolicyError):
        redacted.raise_if_blocked()
    checked = shield.batch("check", items)
    assert checked.results[1].blocking_types == ("CREDIT_CARD",) and checked.results[1].entities is None
    detected = shield.batch("detect", items)
    assert detected.results[0].entities and detected.results[0].redacted_text is None
    # a built-in profile has no stored version, and batch responses omit the field
    assert shield.batch("check", ["hello"], policy="standard").policy.version is None


def test_chat_through_the_mock_gateway(shield):
    result = shield.chat([{"role": "user", "content": f"Reply to {EMAIL} please."}], language="en")
    assert result.provider == "mock" and result.model == "gds-mock" and result.finish_reason == "stop"
    assert EMAIL in result.content  # restored for the caller
    assert result.entity_counts["EMAIL_ADDRESS"] == 1
    assert result.request_id and result.policy_version and result.mode == "enforce"
    assert EMAIL not in repr(result)


def test_chat_blocked_request(shield):
    with pytest.raises(BlockedByPolicyError) as caught:
        shield.chat([{"role": "user", "content": f"Charge {CARD} now."}], language="en")
    exc = caught.value
    assert exc.status == 422 and exc.code == "blocked_by_policy" and exc.request_id
    assert exc.entity_counts["CREDIT_CARD"] == 1
    assert_clean(exc, CARD, shield._api_key)


@pytest.mark.parametrize("which,status", [("wrong", 401), ("admin", 403)])
def test_authentication_errors(client, settings, which, status):
    key = settings.admin_api_key if which == "admin" else "wrong-key-value"
    with pytest.raises(AuthenticationError) as caught:
        GDPRShield(key, http_client=client).detect(CANARY)
    assert caught.value.status == status
    assert_clean(caught.value, CANARY, key)


def test_validation_errors_never_quote_input(shield):
    with pytest.raises(ValidationError) as caught:
        shield.detect(CANARY * 2000)
    assert caught.value.status == 400 and caught.value.code == "invalid_request"
    assert "body.text" in caught.value.fields
    assert_clean(caught.value, CANARY)
    with pytest.raises(ValidationError) as caught:
        shield.chat([{"role": "user", "content": CANARY}], model="no-such-model")
    assert caught.value.code == "model_not_found"


def test_text_that_cannot_be_encoded_is_not_quoted(shield):
    with pytest.raises(ValidationError) as caught:
        shield.detect(CANARY + "\ud800")
    assert caught.value.code == "request_not_encodable"
    assert_clean(caught.value, CANARY)


def test_policy_not_allowed(settings, detector):
    app = create_app(replace(settings, api_policies=("active",)), detector=detector)
    with pytest.raises(AuthenticationError) as caught:
        GDPRShield(settings.client_api_key, http_client=TestClient(app)).check("hello", policy="strict")
    assert caught.value.code == "policy_not_allowed"


def test_rate_limit(settings, detector):
    app = create_app(replace(settings, rate_limit_per_minute=1), detector=detector)
    shield = GDPRShield(settings.client_api_key, http_client=TestClient(app))
    shield.check("hello")
    with pytest.raises(RateLimitError) as caught:
        shield.check(CANARY)
    assert caught.value.status == 429 and caught.value.retry_after > 0
    assert_clean(caught.value, CANARY, settings.client_api_key)


def test_detector_failure_is_unavailable(settings, detector):
    class Broken:
        def analyze(self, *_, **__):
            raise RuntimeError(CANARY)

    app = create_app(settings, detector=Broken())
    with pytest.raises(ServiceUnavailableError) as caught:
        GDPRShield(settings.client_api_key, http_client=TestClient(app)).check("hello")
    assert caught.value.code == "detection_unavailable" and caught.value.request_id


# configuration --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("url", ["http://gateway.example.org", "http://10.0.0.5:8080", "http://localhost.example.org",
                                 "ftp://127.0.0.1", "http://user:pw@127.0.0.1", "http://127.0.0.1/?a=1", "nonsense"])  # pragma: allowlist secret
def test_unsafe_base_urls_are_refused(url):
    with pytest.raises(ConfigurationError):
        GDPRShield(STUB_KEY, url)


@pytest.mark.parametrize("url", ["http://127.0.0.1:8080", "http://localhost:8080/", "http://[::1]:8080",
                                 "https://gateway.example.org"])
def test_safe_base_urls(url):
    with GDPRShield(STUB_KEY, url) as shield:
        assert not shield.base_url.endswith("/")


def test_insecure_url_needs_an_explicit_choice():
    with GDPRShield(STUB_KEY, "http://gateway.example.org", allow_insecure=True) as shield:
        assert shield.base_url == "http://gateway.example.org"


def test_key_from_environment_and_key_checks(monkeypatch):
    monkeypatch.delenv("GDS_CLIENT_API_KEY", raising=False)
    with pytest.raises(ConfigurationError):
        GDPRShield()
    monkeypatch.setenv("GDS_CLIENT_API_KEY", STUB_KEY)
    with GDPRShield() as shield:
        assert STUB_KEY not in repr(shield)
    bad = "bad-key-value"
    with pytest.raises(ConfigurationError) as caught:
        GDPRShield(bad + "\n")
    assert_clean(caught.value, bad)


# failures from the network or a misbehaving server --------------------------------------------------------------
@pytest.mark.parametrize("raised,expected", [(httpx.ReadTimeout, RequestTimeoutError),
                                             (httpx.ConnectError, TransportError)])
def test_transport_errors_do_not_keep_the_request(raised, expected):
    def handler(request):
        raise raised(f"failed {request.headers['authorization']} {request.content!r}", request=request)

    with pytest.raises(expected) as caught:
        stub(handler).detect(CANARY)
    assert_clean(caught.value, CANARY, STUB_KEY)


@pytest.mark.parametrize("response,expected", [
    (httpx.Response(500, text=f"oops {CANARY}"), APIError),
    (httpx.Response(404, json={"error": {"code": f"Echo of {CANARY}"}}), APIError),
    (httpx.Response(200, json={"request_id": "x", "decision": "allow"}), ResponseError),
    (httpx.Response(200, text=CANARY), ResponseError),
    (httpx.Response(307, headers={"location": "http://elsewhere.example.org/"}), APIError),
])
def test_unexpected_responses(response, expected):
    seen = []

    def handler(request):
        seen.append(request.url.host)
        return response

    with pytest.raises(expected) as caught:
        stub(handler).check(CANARY)
    assert seen == ["127.0.0.1"]  # one request, redirect not followed
    assert_clean(caught.value, CANARY)


def test_unknown_decision_is_not_read_as_allow():
    body = {"request_id": "x", "policy": {"name": "active", "sha256": "s", "mode": "enforce"}, "processing_ms": 1,
            "language": "en", "language_source": "auto", "decision": "maybe", "entity_counts": {},
            "action_counts": {}, "blocking_types": [], "masking_types": []}
    with pytest.raises(ResponseError):
        stub(lambda _: httpx.Response(200, json=body)).check("hello")


def test_batch_redaction_without_redacted_text_is_refused():
    body = {"request_id": "x", "policy": {"name": "active", "sha256": "s", "mode": "enforce"}, "processing_ms": 1,
            "operation": "redact", "decision": "mask", "results": [
                {"id": "0", "language": "en", "language_source": "auto", "decision": "mask", "entity_counts": {},
                 "action_counts": {}, "entities": []}]}
    with pytest.raises(ResponseError):
        stub(lambda _: httpx.Response(200, json=body)).batch("redact", ["hello"])


def test_blocked_provider_reply():
    response = httpx.Response(502, json={"error": {"code": "provider_reply_blocked", "entity_counts": {"CREDIT_CARD": 1}}})
    with pytest.raises(BlockedByPolicyError) as caught:
        stub(lambda _: response).chat([{"role": "user", "content": "hi"}])
    assert caught.value.entity_counts == {"CREDIT_CARD": 1}


@pytest.mark.parametrize("retries,expected_calls", [(0, 1), (2, 3)])
def test_text_is_only_resent_when_the_caller_opts_in(monkeypatch, retries, expected_calls):
    waits: list[float] = []
    monkeypatch.setattr("gdpr_shield.client.time.sleep", waits.append)
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, json={"error": {"code": "rate_limited", "retry_after_s": 3}})

    with pytest.raises(RateLimitError):
        stub(handler, max_retries=retries).check("hello")
    assert len(calls) == expected_calls and waits == [3.0] * retries


def test_validation_errors_are_never_retried():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(400, json={"error": {"code": "invalid_request"}})

    with pytest.raises(ValidationError):
        stub(handler, max_retries=3).check("hello")
    assert len(calls) == 1


def test_ready_is_false_on_503():
    assert stub(lambda _: httpx.Response(503, json={"status": "not_ready"})).ready() is False


def test_timeouts_are_applied():
    seen = []

    def handler(request):
        seen.append(request.extensions["timeout"]["read"])
        return httpx.Response(200, json={"status": "ok"})

    shield = stub(handler)
    shield.health(timeout=2.5)
    assert seen == [2.5]
    with GDPRShield(STUB_KEY, timeout=4.0, chat_timeout=90.0) as owned:
        assert owned._http.timeout.read == 4.0 and owned._chat_timeout == 90.0

"""Standalone privacy API: behaviour, boundaries and privacy rules."""

from __future__ import annotations

import json
import logging
from dataclasses import replace

from fastapi.testclient import TestClient

from conftest import ADMIN_KEY, CLIENT_KEY
from gds.app import create_app
from gds.evidence import build_evidence, render_markdown
from gds.privacy_api import MAX_BATCH_ITEMS, MAX_TEXT_CHARS

EMAIL = "anna.keller@example.org"
CARD = "4111 1111 1111 1111"
ROUTES = ("/v1/privacy/detect", "/v1/privacy/redact", "/v1/privacy/check")


def test_detect_returns_offsets_and_types_but_no_values(client, client_headers):
    text = f"Please write to {EMAIL} today."
    body = client.post("/v1/privacy/detect", json={"text": text}, headers=client_headers).json()
    entity = next(e for e in body["entities"] if e["type"] == "EMAIL_ADDRESS")
    assert text[entity["start"] : entity["end"]] == EMAIL
    assert body["decision"] == "mask" and body["language_source"] == "auto"
    assert body["policy"]["name"] == "active" and body["policy"]["version"] == 1
    assert EMAIL not in json.dumps(body)


def test_redact_removes_masked_and_blocked_values_and_numbers_repeats(client, client_headers):
    text = f"{EMAIL}, again {EMAIL}, card {CARD}."
    body = client.post("/v1/privacy/redact", json={"text": text}, headers=client_headers).json()
    assert body["decision"] == "block"
    assert EMAIL not in body["redacted_text"] and CARD not in body["redacted_text"]
    assert body["redacted_text"].count("[EMAIL_ADDRESS_1]") == 2
    labelled = client.post("/v1/privacy/redact", json={"text": text, "style": "label"}, headers=client_headers)
    assert "[EMAIL_ADDRESS]" in labelled.json()["redacted_text"]


def test_check_decides_allow_mask_or_block_without_text(client, client_headers):
    def check(text):
        return client.post("/v1/privacy/check", json={"text": text, "language": "en"}, headers=client_headers).json()

    assert check("The build finished without errors.")["decision"] == "allow"
    assert check(f"Write to {EMAIL}.")["decision"] == "mask"
    blocked = check(f"Card {CARD}.")
    assert blocked["decision"] == "block" and blocked["blocking_types"] == ["CREDIT_CARD"]
    assert "redacted_text" not in blocked and "entities" not in blocked
    assert blocked["language_source"] == "request"


def test_policy_selection_and_restriction(client, client_headers, settings, detector):
    strict = client.post("/v1/privacy/check", json={"text": "x", "policy": "strict"}, headers=client_headers).json()
    assert strict["policy"] == {**strict["policy"], "name": "strict", "version": None}
    limited = TestClient(create_app(replace(settings, api_policies=("active",)), detector=detector))
    refused = limited.post("/v1/privacy/check", json={"text": "x", "policy": "strict"}, headers=client_headers)
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "policy_not_allowed"
    assert limited.get("/v1/privacy/capabilities", headers=client_headers).json()["policies"] == ["active"]


def test_batch_returns_one_result_per_item_and_the_strictest_decision(client, client_headers):
    items = [{"id": "a", "text": "Nothing here."}, {"id": "b", "text": f"Card {CARD}."}]
    body = client.post("/v1/privacy/batch", json={"operation": "redact", "items": items}, headers=client_headers).json()
    assert [r["id"] for r in body["results"]] == ["a", "b"]
    assert body["decision"] == "block" and CARD not in body["results"][1]["redacted_text"]
    checked = client.post("/v1/privacy/batch", json={"operation": "check", "items": items}, headers=client_headers)
    assert "redacted_text" not in checked.json()["results"][0]


def test_batch_and_text_limits(client, client_headers):
    def batch(items):
        return client.post("/v1/privacy/batch", json={"operation": "check", "items": items}, headers=client_headers)

    too_many = [{"id": str(i), "text": "x"} for i in range(MAX_BATCH_ITEMS + 1)]
    assert batch(too_many).status_code == 400
    too_large = [{"id": str(i), "text": "x" * MAX_TEXT_CHARS} for i in range(6)]
    response = batch(too_large)
    assert response.status_code == 413 and response.json()["error"]["code"] == "batch_too_large"
    long = client.post("/v1/privacy/detect", json={"text": "x" * (MAX_TEXT_CHARS + 1)}, headers=client_headers)
    assert long.status_code == 400 and "x" * 50 not in long.text


def test_privacy_routes_require_the_client_key(client, admin_headers):
    for route in ROUTES:
        assert client.post(route, json={"text": "x"}).status_code == 401
        assert client.post(route, json={"text": "x"}, headers=admin_headers).status_code == 403
    assert client.get("/v1/privacy/capabilities").status_code == 401


def test_validation_errors_do_not_echo_input(client, client_headers):
    for payload in ({"text": EMAIL, "language": "es"}, {"text": EMAIL, "extra": EMAIL}, {"text": [EMAIL]}):
        response = client.post("/v1/privacy/redact", json=payload, headers=client_headers)
        assert response.status_code == 400 and EMAIL not in response.text


def test_audit_and_logs_hold_no_values(client, client_headers, app, caplog):
    caplog.set_level(logging.DEBUG)
    client.post("/v1/privacy/redact", json={"text": f"{EMAIL} {CARD}"}, headers=client_headers)
    client.post("/v1/chat/completions", json={"model": "gds-mock", "messages": [{"role": "user", "content": EMAIL}]},
                headers=client_headers)
    rows = [r for r in app.state.store.query_audit(None, None) if r["route"] == "/v1/privacy/redact"]
    assert rows[0]["route"] == "/v1/privacy/redact" and rows[0]["entity_counts"]["EMAIL_ADDRESS"] == 1
    for blob in (json.dumps(app.state.store.query_audit(None, None)), caplog.text):
        assert EMAIL not in blob and CARD not in blob


def test_no_provider_call_and_no_result_when_detection_or_audit_fails(client, client_headers, app, monkeypatch):
    async def forbidden(*args, **kwargs):
        raise AssertionError("the privacy API must not call a provider")

    for provider in app.state.gateway.providers.values():
        monkeypatch.setattr(provider, "chat", forbidden)
    assert client.post("/v1/privacy/redact", json={"text": EMAIL}, headers=client_headers).status_code == 200

    def broken(*args, **kwargs):
        raise RuntimeError(EMAIL)

    monkeypatch.setattr(app.state.gateway.detector, "analyze", broken)
    failed = client.post("/v1/privacy/redact", json={"text": EMAIL}, headers=client_headers)
    assert failed.status_code == 503 and failed.json()["error"]["code"] == "detection_unavailable"
    assert EMAIL not in failed.text
    monkeypatch.undo()
    monkeypatch.setattr(app.state.store, "insert_audit", broken)
    unaudited = client.post("/v1/privacy/redact", json={"text": EMAIL}, headers=client_headers)
    assert unaudited.status_code == 503 and "redacted_text" not in unaudited.text


def test_rate_limit_covers_privacy_routes(settings, detector, client_headers):
    limited = TestClient(create_app(replace(settings, rate_limit_per_minute=2), detector=detector))
    codes = [limited.post("/v1/privacy/check", json={"text": "x"}, headers=client_headers).status_code
             for _ in range(4)]
    assert codes[:2] == [200, 200] and 429 in codes


def test_there_is_no_restore_route(client, client_headers):
    for route in ("/v1/privacy/restore", "/v1/privacy/unredact", "/v1/privacy/vault"):
        assert client.post(route, json={"text": "x"}, headers=client_headers).status_code == 404


def test_demo_mode_exposes_none_of_the_new_routes(settings, detector):
    demo = TestClient(create_app(replace(settings, demo_mode=True), detector=detector))
    for headers in ({"Authorization": f"Bearer {CLIENT_KEY}"}, {"Authorization": f"Bearer {ADMIN_KEY}"}):
        for route in (*ROUTES, "/v1/privacy/batch", "/admin/playground/privacy/redact", "/admin/policy/gate",
                      "/admin/evaluation/compare", "/admin/policy/validate"):
            assert demo.post(route, json={"text": "x"}, headers=headers).status_code == 404
        for route in ("/v1/privacy/capabilities", "/ready", "/admin/metrics", "/admin/evaluation/reports"):
            assert demo.get(route, headers=headers).status_code == 404


def test_metrics_are_admin_only_and_hold_no_values(client, client_headers, admin_headers):
    client.post("/v1/privacy/redact", json={"text": f"{EMAIL} {CARD}"}, headers=client_headers)
    assert client.get("/admin/metrics").status_code == 401
    assert client.get("/admin/metrics", headers=client_headers).status_code == 403
    text = client.get("/admin/metrics", headers=admin_headers).text
    assert 'gds_entities_detected_total{entity_type="EMAIL_ADDRESS"} 1' in text
    assert 'gds_decisions_total{decision="block"} 1' in text
    for secret in (EMAIL, CARD, CLIENT_KEY, ADMIN_KEY):
        assert secret not in text
    summary = client.get("/admin/metrics/summary", headers=admin_headers).json()
    assert summary["requests_total"] >= 1 and summary["latency"]["p95_ms"] is not None


def test_ready_reports_policy_and_store(client, app, monkeypatch):
    assert client.get("/ready").json() == {"status": "ready"}
    monkeypatch.setattr(app.state.store, "current_policy", lambda: None)
    assert client.get("/ready").status_code == 503


def test_committed_openapi_matches_the_application():
    from gds.config import REPO_ROOT
    from gds.openapi import build_spec

    committed = json.loads((REPO_ROOT / "docs" / "openapi.json").read_text(encoding="utf-8"))
    assert committed == build_spec(), "run: python -m gds.cli openapi --out docs/openapi.json"


def test_console_routes_mirror_the_public_responses(client, admin_headers, client_headers):
    payload = {"text": f"Write to {EMAIL}."}
    for operation in ("detect", "redact", "check"):
        console = client.post(f"/admin/playground/privacy/{operation}", json=payload, headers=admin_headers)
        public = client.post(f"/v1/privacy/{operation}", json=payload, headers=client_headers)
        assert console.status_code == 200 and set(console.json()) == set(public.json())
        assert client.post(f"/admin/playground/privacy/{operation}", json=payload,
                           headers=client_headers).status_code == 403


def test_field_labels_are_not_masked_as_organisations(client, client_headers):
    text = "IBAN DE89 3704 0044 0532 0130 00. Card 4111 1111 1111 1111."
    body = client.post("/v1/privacy/redact", json={"text": text, "policy": "strict", "language": "en"},
                       headers=client_headers).json()
    assert body["redacted_text"] == "IBAN [IBAN_CODE_1]. Card [CREDIT_CARD_1]."


def test_unknown_keys_and_rate_limit_details(client, client_headers, settings, detector):
    response = client.post("/v1/privacy/check", json={"text": "x", EMAIL: 1}, headers=client_headers)
    assert response.status_code == 400 and EMAIL not in response.text
    batch = client.post("/v1/privacy/batch", json={"operation": "check", "policy": "strict",
                                                   "items": [{"id": "a", "text": "x"}]}, headers=client_headers)
    assert batch.json()["policy"]["version"] is None and "redacted_text" not in batch.json()["results"][0]
    limited = TestClient(create_app(replace(settings, rate_limit_per_minute=1), detector=detector))
    limited.post("/v1/privacy/check", json={"text": "x"}, headers=client_headers)
    refused = limited.post("/v1/privacy/check", json={"text": "x"}, headers=client_headers)
    assert refused.status_code == 429 and int(refused.headers["Retry-After"]) >= 1


def test_evidence_export_separates_privacy_api_calls(client, client_headers, app, settings):
    client.post("/v1/privacy/check", json={"text": f"Write to {EMAIL}."}, headers=client_headers)
    evidence = build_evidence(app.state.gateway.store, settings, "2000-01-01", "2100-01-01")
    markdown = render_markdown(evidence)
    assert "/v1/privacy/check" in evidence["control_activity"]["route_counts"]
    assert "Route counts" in markdown and "forward nothing" in markdown and EMAIL not in markdown

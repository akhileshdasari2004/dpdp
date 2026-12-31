import json
import re

from tests.conftest import ADMIN_KEY, CLIENT_KEY, without_server_numbers

IBAN = "DE89 3704 0044 0532 0130 00"
EMAIL = "anna.schmidt@example.de"


def _chat(client, headers, text, model="gds-mock", **extra):
    body = {"model": model, "messages": [{"role": "user", "content": text}], **extra}
    return client.post("/v1/chat/completions", json=body, headers=headers)


def test_health_is_public_and_minimal(client):
    response = client.get("/health")
    assert response.status_code == 200 and response.json() == {"status": "ok"}


def test_missing_or_wrong_key_is_401_on_every_route(client):  # AC-API-04
    assert client.get("/v1/models").status_code == 401
    assert client.get("/v1/models", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/admin/policy").status_code == 401


def test_client_key_on_admin_route_is_403_and_admin_key_on_v1_is_403(client, client_headers, admin_headers):
    assert client.get("/admin/policy", headers=client_headers).status_code == 403
    assert client.get("/v1/models", headers=admin_headers).status_code == 403


def test_models_listed_with_client_key(client, client_headers):
    data = client.get("/v1/models", headers=client_headers).json()
    assert {m["id"] for m in data["data"]} == {"gds-mock", "gds-ollama"}


def test_streaming_refused(client, client_headers):  # AC-API-02
    response = _chat(client, client_headers, "hello", stream=True)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "streaming_not_supported"


def test_unsupported_v1_routes_are_404_and_not_forwarded(client, client_headers):  # AC-API-03
    for method, path in [("POST", "/v1/embeddings"), ("POST", "/v1/responses"), ("GET", "/v1/files")]:
        response = client.request(method, path, json={"input": "x"}, headers=client_headers)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "unsupported_route"


def test_unknown_fields_rejected_without_echoing_input(client, client_headers):
    secret = "SECRET-VALUE-ZZ-12345"
    response = _chat(client, client_headers, "hi", hidden_field=secret)
    assert response.status_code == 400
    assert secret not in response.text


def test_mask_then_restore_round_trip(client, client_headers, app):
    seen = []
    provider = app.state.gateway.providers["mock"]
    original_chat = provider.chat

    async def recording_chat(messages, model):
        seen.extend(m.content for m in messages)
        return await original_chat(messages, model)

    provider.chat = recording_chat
    text = f"Hallo, ich bin Anna Schmidt, E-Mail {EMAIL}, IBAN {IBAN}."
    response = _chat(client, client_headers, text)
    assert response.status_code == 200
    body = response.json()
    restored = body["choices"][0]["message"]["content"]
    assert EMAIL in restored and IBAN in restored  # caller gets the original back
    provider_view = seen[-1]
    assert EMAIL not in provider_view and IBAN not in provider_view  # provider never saw them
    assert re.search(r"<EMAIL_ADDRESS_1_[0-9a-f]{12}>", provider_view)
    assert re.search(r"<IBAN_CODE_1_[0-9a-f]{12}>", provider_view)
    assert response.headers["X-GDS-Provider"] == "mock"
    assert "X-GDS-Request-Id" in response.headers


def test_block_policy_returns_422_with_counts_only(client, client_headers, app):  # AC-POL-01
    provider = app.state.gateway.providers["mock"]
    called = []

    async def never(messages, model):  # must not be reached
        called.append(messages)
        raise AssertionError("provider must not be called when blocked")

    provider.chat = never
    response = _chat(client, client_headers, "card 4111 1111 1111 1111 please")
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "blocked_by_policy"
    assert body["error"]["entity_counts"] == {"CREDIT_CARD": 1}
    assert "4111" not in without_server_numbers(response.text)
    assert called == []


def test_unknown_model_rejected(client, client_headers):
    response = _chat(client, client_headers, "hello", model="gpt-unknown")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "model_not_found"


def test_policy_read_write_requires_admin_and_versions(client, admin_headers, client_headers):  # AC-POL-03/04
    current = client.get("/admin/policy", headers=admin_headers).json()
    assert current["version"] == 1
    denied = client.put("/admin/policy", json={"yaml": "mode: monitor\n"}, headers=client_headers)
    assert denied.status_code == 403
    ok = client.put("/admin/policy", json={"yaml": "mode: monitor\n"}, headers=admin_headers)
    assert ok.status_code == 200 and ok.json()["version"] == 2
    audit_rows = client.get("/admin/audit", headers=admin_headers).json()["rows"]
    assert any(r["route"] == "/admin/policy" and r["policy_version"] == 2 for r in audit_rows)
    bad = client.put("/admin/policy", json={"yaml": "mode: enforce\nbogus: 1\n"}, headers=admin_headers)
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "policy_invalid"
    assert "bogus" not in bad.text


def test_playground_analyze_shows_values_but_does_not_call_provider(client, admin_headers, app):
    provider = app.state.gateway.providers["mock"]

    async def never(messages, model):
        raise AssertionError("analyze must not call a provider")

    provider.chat = never
    data = client.post(
        "/admin/playground/analyze", json={"text": f"mail {EMAIL}"}, headers=admin_headers
    ).json()
    assert data["entities"][0]["value"] == EMAIL
    assert re.fullmatch(r"mail <EMAIL_ADDRESS_1_[0-9a-f]{12}>", data["masked_text"])


def test_playground_run_returns_provider_view(client, admin_headers):
    data = client.post(
        "/admin/playground/run",
        json={"text": f"IBAN {IBAN}", "model": "gds-mock"},
        headers=admin_headers,
    ).json()
    assert IBAN not in data["provider_input"]
    assert IBAN in data["restored_reply"]


def test_ui_served_without_external_resources(client):
    response = client.get("/ui/")
    assert response.status_code == 200
    assert "https://" not in response.text and "http://" not in response.text
    scripts = re.findall(r'<script[^>]*\ssrc="([^"]+)"', response.text)
    assert scripts
    for src in scripts:
        assert client.get(src if src.startswith("/") else "/ui/" + src).status_code == 200, src


def test_audit_endpoint_returns_metadata_only(client, client_headers, admin_headers):
    _chat(client, client_headers, f"mail {EMAIL}")
    rows = client.get("/admin/audit", headers=admin_headers).json()["rows"]
    assert rows
    assert EMAIL not in json.dumps(rows)

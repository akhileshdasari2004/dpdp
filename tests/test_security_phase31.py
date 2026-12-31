"""Phase 3.1 security verification: safe failure, request-id correlation, no values in errors or audit,
provider-generated identifiers handled by policy. Synthetic values only; provider is an in-process stub."""

from __future__ import annotations

import asyncio
import re
import sqlite3
from pathlib import Path

from gds.providers import ChatMessageIn, ProviderReply
from tests.conftest import CLIENT_KEY, SERVER_REQUEST_ID, without_server_numbers

CARD = "4111 1111 1111 1111"
NL_BSN = "111222333"
IBAN = "DE89 3704 0044 0532 0130 00"


class StubProvider:
    name = "mock"

    def __init__(self, reply: str) -> None:
        self.reply = reply

    async def chat(self, messages: list[ChatMessageIn], model: str) -> ProviderReply:
        return ProviderReply(text=self.reply, model=model)


def _post(client, headers, content, model="gds-mock"):
    return client.post(
        "/v1/chat/completions",
        json={"model": model, "messages": [{"role": "user", "content": content}]},
        headers=headers,
    )


def _audit_rows(settings) -> list[dict]:
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute("SELECT * FROM audit_events")]
    conn.close()
    return rows


def _db_bytes(settings) -> bytes:
    """The database file, with the request ids the server drew blanked (see `without_server_numbers`)."""
    raw = Path(settings.db_path).read_bytes()
    for row in _audit_rows(settings):
        if re.fullmatch(SERVER_REQUEST_ID, row["request_id"]):
            raw = raw.replace(row["request_id"].encode(), b"#" * 32)
    return raw


# ---- blocked requests: safe request id for correlation ----------------------------------------------

def test_blocked_request_returns_request_id_that_matches_audit_row(client, client_headers, settings):
    response = _post(client, client_headers, f"Karte {CARD}")
    assert response.status_code == 422
    request_id = response.headers["x-gds-request-id"]
    assert response.json()["error"]["request_id"] == request_id
    rows = [r for r in _audit_rows(settings) if r["request_id"] == request_id]
    assert len(rows) == 1 and rows[0]["status"] == 422 and rows[0]["error_code"] == "blocked_by_policy"


def test_blocked_response_and_audit_never_contain_the_card_value(client, client_headers, settings):
    response = _post(client, client_headers, f"Karte {CARD} bitte")
    assert "4111" not in without_server_numbers(response.text)
    raw = _db_bytes(settings)
    assert b"4111" not in raw and b"1111 1111" not in raw


def test_provider_error_response_carries_request_id(client, client_headers, app):
    gateway = app.state.gateway
    gateway.providers["mock"] = _Boom()
    response = _post(client, client_headers, f"IBAN {IBAN}")
    assert response.status_code == 502
    assert response.headers["x-gds-request-id"] == response.json()["error"]["request_id"]


class _Boom:
    name = "mock"

    async def chat(self, messages, model):
        raise RuntimeError("upstream text " + IBAN)


# ---- malformed or unsupported requests fail safely ---------------------------------------------------

def test_malformed_json_is_refused_without_echo(client, client_headers):
    response = client.post(
        "/v1/chat/completions", content=b'{"model": "gds-mock", "messages": [{"content": "IBAN DE89 3704 ',
        headers={**client_headers, "content-type": "application/json"},
    )
    assert response.status_code in (400, 422)
    assert "DE89" not in response.text


def test_non_string_content_is_refused_without_echo(client, client_headers):
    response = client.post(
        "/v1/chat/completions",
        json={"model": "gds-mock", "messages": [{"role": "user", "content": {"secret": IBAN}}]},
        headers=client_headers,
    )
    assert response.status_code == 400 and response.json()["error"]["code"] == "invalid_request"
    assert IBAN not in response.text


def test_empty_messages_and_unknown_model_are_refused(client, client_headers):
    empty = client.post("/v1/chat/completions", json={"model": "gds-mock", "messages": []}, headers=client_headers)
    assert empty.status_code == 400
    unknown = _post(client, client_headers, "hello", model="not-a-model")
    assert unknown.status_code == 400 and unknown.json()["error"]["code"] == "model_not_found"


def test_oversized_body_is_refused_without_echo(client, client_headers, settings):
    big = "A" * (settings.max_body_bytes + 10)
    response = client.post(
        "/v1/chat/completions",
        json={"model": "gds-mock", "messages": [{"role": "user", "content": big}]},
        headers=client_headers,
    )
    assert response.status_code == 413
    assert "AAAA" not in response.text


def test_wrong_key_and_missing_key_never_reach_handler(client, app):
    response = client.post("/v1/chat/completions", json={"model": "gds-mock", "messages": [
        {"role": "user", "content": f"IBAN {IBAN}"}]}, headers={"Authorization": "Bearer wrong"})
    assert response.status_code == 401
    assert IBAN not in response.text


# ---- audit and errors never hold sensitive values ----------------------------------------------------

def test_audit_export_holds_no_values_after_mixed_traffic(client, client_headers, admin_headers, settings, app):
    _post(client, client_headers, f"IBAN {IBAN} und {NL_BSN}")
    _post(client, client_headers, f"Karte {CARD}")
    client.post("/v1/chat/completions", json={"model": "gds-mock", "messages": [{"role": "user", "content": "x"}],
                                              "stream": True}, headers=client_headers)
    exported = without_server_numbers(client.get("/admin/audit", headers=admin_headers).text)
    for value in ("DE89", "4111", "111222333"):
        assert value not in exported
        assert value.encode() not in _db_bytes(settings)


# ---- provider-generated structured identifiers: handled according to policy -------------------------

def test_provider_invented_bsn_in_reply_is_redacted_by_policy(app, client, client_headers):
    gateway = app.state.gateway
    gateway.providers["mock"] = StubProvider(f"Ihre BSN {NL_BSN} wurde notiert.")
    response = _post(client, client_headers, "Hallo, bitte um Hilfe")
    assert response.status_code == 200
    content = response.json()["choices"][0]["message"]["content"]
    assert NL_BSN not in content and "[REDACTED:NL_BSN]" in content


def test_provider_invented_iban_in_reply_is_redacted(app, client, client_headers):
    gateway = app.state.gateway
    gateway.providers["mock"] = StubProvider(f"Überweisen Sie auf {IBAN}.")
    response = _post(client, client_headers, "Hallo")
    content = response.json()["choices"][0]["message"]["content"]
    assert IBAN not in content and "[REDACTED:IBAN_CODE]" in content


def test_provider_invented_bic_in_reply_is_kept_because_policy_allows_it(app, client, client_headers):
    gateway = app.state.gateway
    gateway.providers["mock"] = StubProvider("Die BIC lautet SWIFT: DEUTDEFF500 laut Vorlage.")
    response = _post(client, client_headers, "Hallo")
    content = response.json()["choices"][0]["message"]["content"]
    assert "DEUTDEFF500" in content  # business identifier, allow action


def test_provider_invented_card_in_reply_blocks_the_response(app, client, client_headers):
    gateway = app.state.gateway
    gateway.providers["mock"] = StubProvider(f"Karte {CARD} nutzen.")
    response = _post(client, client_headers, "Hallo")
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "provider_reply_blocked"
    assert CARD not in response.text
    assert response.headers["x-gds-request-id"] == response.json()["error"]["request_id"]

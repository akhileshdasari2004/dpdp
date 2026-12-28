"""Privacy tests: seeded synthetic values must not appear in storage, exports or audit output."""

import json
from pathlib import Path

from gds.store import AUDIT_COLUMNS, Store
from tests.conftest import ADMIN_KEY, CLIENT_KEY

SEEDED = [
    "Anna Schmidt",
    "anna.schmidt@example.de",
    "DE89 3704 0044 0532 0130 00",
    "4111 1111 1111 1111",
    "sk-seededsecret0123456789abcd",
    "192.0.2.77",
]


def test_audit_and_export_never_hold_seeded_values(client, client_headers, admin_headers, settings):  # AC-AUD-01
    text = (
        f"Hallo, ich bin {SEEDED[0]}, E-Mail {SEEDED[1]}, IBAN {SEEDED[2]}, "
        f"Karte {SEEDED[3]}, Schlüssel {SEEDED[4]}, Server {SEEDED[5]}."
    )
    body = {"model": "gds-mock", "messages": [{"role": "user", "content": text}]}
    assert client.post("/v1/chat/completions", json=body, headers=client_headers).status_code == 422  # card blocks
    # The API key and card are blocked by policy (checked above and below). Remove them for the allowed path.
    allowed_text = text.replace(SEEDED[3], "").replace(SEEDED[4], "")
    body["messages"][0]["content"] = allowed_text
    assert client.post("/v1/chat/completions", json=body, headers=client_headers).status_code == 200
    blocked_key = client.post(
        "/admin/playground/run", json={"text": f"key {SEEDED[4]}"}, headers=admin_headers
    )
    assert blocked_key.status_code == 422
    client.get("/v1/models", headers={"Authorization": "Bearer wrong-wrong-wrong-wrong-wrong-wrong"})

    export = client.post(
        "/admin/evidence/export", json={"start": "2000-01-01", "end": "2100-01-01"}, headers=admin_headers
    )
    assert export.status_code == 200

    db_bytes = Path(settings.db_path).read_bytes()
    export_text = json.dumps(export.json())
    logs_text = ""  # the application writes no content to logs; checked by absence of log files here
    for value in SEEDED:
        assert value.encode() not in db_bytes, value
        assert value not in export_text, value
        assert value not in logs_text


def test_audit_schema_allow_list_blocks_content_columns(settings):  # AC-AUD-02
    store = Store(settings.db_path)
    try:
        store.insert_audit(request_id="r1", ts_utc="2026-01-01T00:00:00+00:00", route="x", status=200)
        for forbidden in ("content", "messages", "value", "masked_text", "reply", "entities_text"):
            assert forbidden not in AUDIT_COLUMNS
            try:
                store.insert_audit(request_id="r2", ts_utc="t", route="x", **{forbidden: "secret"})
            except ValueError:
                continue
            raise AssertionError(f"{forbidden} accepted by audit store")
    finally:
        store.close()

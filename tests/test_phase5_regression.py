"""Phase 5 regression tests.

Added after the Phase 5 privacy regression found two defects:
1. Luhn-valid card numbers of 17 to 19 digits, and split forms, were not detected, so a block rule could be bypassed.
2. A blocked playground request returned no request ID, so the operator could not match it to its audit row.

All card numbers are constructed here to satisfy the Luhn check. None is a real account number.
"""

from __future__ import annotations

import pytest

from gds.detection import resolve_overlaps
from gds.recognizers import card_number_valid, luhn_valid
from tests.conftest import ADMIN_KEY


def _luhn_number(prefix: str, length: int) -> str:
    """Complete `prefix` to a Luhn-valid number of `length` digits (test construction only)."""
    digits = [int(c) for c in prefix]
    while len(digits) < length - 1:
        digits.append(0)
    for check in range(10):
        candidate = digits + [check]
        if luhn_valid("".join(map(str, candidate))):
            return "".join(map(str, candidate))
    raise AssertionError("unreachable")


def _grouped(number: str, size: int = 4) -> str:
    return " ".join(number[i:i + size] for i in range(0, len(number), size))


def _card_types(detector, text: str, language: str = "en") -> set[str]:
    return {d.entity_type for d in resolve_overlaps(detector.analyze(text, language))}


@pytest.mark.parametrize("length", [13, 14, 15, 16, 17, 18, 19])
def test_luhn_valid_card_numbers_of_13_to_19_digits_are_detected(detector, length):
    number = _luhn_number("4111", length)
    assert card_number_valid(number)
    assert "CREDIT_CARD" in _card_types(detector, f"Karte {number} bitte.", "de")
    assert "CREDIT_CARD" in _card_types(detector, f"Card {_grouped(number)} please.", "en")


def test_card_number_split_across_a_line_break_is_detected(detector):
    number = _luhn_number("4111", 16)
    text = f"Karte {number[:8]}\n{number[8:]} bitte."
    assert "CREDIT_CARD" in _card_types(detector, text, "de")


def test_non_luhn_digits_are_not_treated_as_cards(detector):
    assert "CREDIT_CARD" not in _card_types(detector, "Nummer 4111 1111 1111 1112 bitte.")
    assert not card_number_valid("4111111111111112")


def test_card_next_to_business_identifiers_still_blocks(detector):
    """A SIRET or BIC in the same text must not hide a card number (overlap policy)."""
    number = _luhn_number("4111", 16)
    text = f"SIRET 732 829 320 00074, BIC DEUTDEFF, Karte {_grouped(number)} bitte."
    types = _card_types(detector, text, "de")
    assert "CREDIT_CARD" in types
    assert "FR_SIRET" in types  # anchored identifier still recognised; it does not override the card span


def test_playground_blocked_response_carries_request_id_and_audit_row(client, admin_headers):
    number = _luhn_number("4111", 19)
    response = client.post(
        "/admin/playground/run", json={"text": f"Karte {_grouped(number)}", "model": "gds-mock"},
        headers=admin_headers,
    )
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "blocked_by_policy"
    request_id = body["request_id"]
    assert len(request_id) == 32
    rows = client.get("/admin/audit?limit=50", headers=admin_headers).json()["rows"]
    matching = [row for row in rows if row["request_id"] == request_id]
    assert matching and matching[0]["status"] == 422 and matching[0]["error_code"] == "blocked_by_policy"
    assert number not in response.text and number not in str(rows)


def test_html_and_script_input_is_returned_as_data_only(client, admin_headers):
    """Markup in the input is treated as text: the API answers with JSON and the markup comes back verbatim."""
    markup = "<script>alert('x')</script><img src=x onerror=alert(1)>"
    response = client.post("/admin/playground/analyze", json={"text": markup + " Hallo"}, headers=admin_headers)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert markup in response.json()["masked_text"]


def test_admin_key_is_not_accepted_on_v1_and_client_key_not_on_admin(client, admin_headers, client_headers):
    assert client.get("/v1/models", headers=admin_headers).status_code == 403
    assert client.get("/admin/audit", headers=client_headers).status_code == 403
    assert ADMIN_KEY not in client_headers["Authorization"]


def test_evidence_exports_are_owner_only(client, admin_headers):
    """Exports hold control metadata; they must not be readable by other local users (Phase 5 hygiene)."""
    import os
    import stat

    response = client.post(
        "/admin/evidence/export", json={"start": "2000-01-01", "end": "2100-01-01"}, headers=admin_headers
    )
    assert response.status_code == 200
    paths = response.json()["files"]
    assert set(paths) == {"json", "markdown"}
    for path in paths.values():
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600, path
    export_dir = os.path.dirname(paths["json"])
    assert stat.S_IMODE(os.stat(export_dir).st_mode) == 0o700


def test_overwriting_a_world_readable_export_restricts_it(client, admin_headers):
    """An existing file with a looser mode is tightened to 0600 when the same export is written again."""
    import os
    import stat

    first = client.post(
        "/admin/evidence/export", json={"start": "2001-01-01", "end": "2001-01-02"}, headers=admin_headers
    ).json()["files"]
    os.chmod(first["json"], 0o644)
    again = client.post(
        "/admin/evidence/export", json={"start": "2001-01-01", "end": "2001-01-02"}, headers=admin_headers
    ).json()["files"]
    assert stat.S_IMODE(os.stat(again["json"]).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(again["markdown"]).st_mode) == 0o600

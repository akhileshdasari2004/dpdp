"""The leak checks ignore request ids and latencies, which can hold a test card's digits by chance, and nothing else."""

from __future__ import annotations

import uuid

import pytest

from tests.conftest import without_server_numbers

# A well-formed request id that holds "4111".
COLLIDING_ID = "41111111111141118111000000000016"


def test_server_drawn_numbers_are_not_mistaken_for_a_card():
    body = '{"request_id":"' + COLLIDING_ID + '","latency_ms":12.41111234,"status":422}'
    assert "4111" not in without_server_numbers(body)


@pytest.mark.parametrize("body", [
    '{"message":"card 4111 1111 1111 1111"}',
    '{"error_code":"4111"}',
    '{"request_id":"4111111111111111"}',
    '{"request_id":"' + COLLIDING_ID + '","model":"4111"}',
    '{"latency_ms":4111111111111111}',
    '{"latency_ms":4111111111111111.0}',
    '{"latency_ms":"4111"}',
], ids=["in a message", "in another field", "card as request id", "beside an id", "card as latency",
        "card as a decimal latency", "text as latency"])
def test_a_card_anywhere_else_is_still_found(body):
    assert "4111" in without_server_numbers(body)


def test_a_blocked_request_whose_id_holds_the_digits_is_not_a_leak(client, client_headers, monkeypatch):
    monkeypatch.setattr(uuid, "uuid4", lambda: uuid.UUID(hex=COLLIDING_ID))
    response = client.post("/v1/chat/completions", headers=client_headers,
                           json={"model": "gds-mock", "messages": [{"role": "user", "content": "card 4111 1111 1111 1111"}]})
    assert response.status_code == 422
    assert COLLIDING_ID in response.text
    assert "4111" not in without_server_numbers(response.text)

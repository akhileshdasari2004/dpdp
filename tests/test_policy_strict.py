"""Strict profile: it must never be weaker than the standard profile, and strict credential blocking must work.

The non-weakening rule is checked on the shipped files, so a future edit that relaxes a strict entry fails here.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gds.app import create_app
from gds.config import REPO_ROOT, Settings
from gds.policy import parse_policy_yaml
from tests.conftest import ADMIN_KEY, CLIENT_KEY

RANK = {"allow": 0, "mask": 1, "block": 2}


def _load(name: str):
    policy, _ = parse_policy_yaml((REPO_ROOT / "policy" / name).read_text(encoding="utf-8"))
    return policy


@pytest.fixture(scope="module")
def standard():
    return _load("policy.yaml")


@pytest.fixture(scope="module")
def strict():
    return _load("policy-strict.yaml")


def test_strict_action_is_never_weaker_for_any_entity(standard, strict):
    entities = set(standard.entities) | set(strict.entities)
    for entity in sorted(entities):
        assert RANK[strict.action_for(entity)] >= RANK[standard.action_for(entity)], entity


def test_strict_default_action_is_never_weaker(standard, strict):
    assert RANK[strict.default_action] >= RANK[standard.default_action]


def test_strict_thresholds_are_not_higher(standard, strict):
    assert strict.min_score <= standard.min_score
    for entity, threshold in standard.entity_min_scores.items():
        assert strict.entity_min_scores.get(entity, strict.min_score) <= threshold, entity


def test_strict_allow_list_is_a_subset(standard, strict):
    assert set(strict.normalised_allow_list()) <= set(standard.normalised_allow_list())


def test_strict_turns_on_reply_scanning_and_credential_blocking(standard, strict):
    assert strict.reply_scan_ner_types is True
    assert strict.strict_credentials is True
    assert standard.strict_credentials is False


def test_card_and_key_blocks_are_present_in_strict(strict):
    assert strict.action_for("CREDIT_CARD") == "block"
    assert strict.action_for("API_KEY_LIKE") == "block"
    assert strict.action_for("DE_TAX_ID") == "block"
    assert strict.action_for("FR_NIR") == "block"


def _strict_app(tmp_path: Path, policy_file: str, detector):
    settings = Settings(
        client_api_key=CLIENT_KEY,
        admin_api_key=ADMIN_KEY,
        db_path=tmp_path / "gds.sqlite3",
        policy_path=REPO_ROOT / "policy" / policy_file,
        export_dir=tmp_path / "exports",
    )
    return create_app(settings, detector=detector)


LOW_ENTROPY_KEY = "sk_test_0000000000000000000000000000"


def test_strict_profile_blocks_low_entropy_key_standard_does_not(tmp_path, detector):
    strict_client = TestClient(_strict_app(tmp_path / "s", "policy-strict.yaml", detector))
    standard_client = TestClient(_strict_app(tmp_path / "d", "policy.yaml", detector))
    body = {"model": "gds-mock", "messages": [{"role": "user", "content": f"config api_key = \"{LOW_ENTROPY_KEY}\""}]}
    headers = {"Authorization": f"Bearer {CLIENT_KEY}"}
    blocked = strict_client.post("/v1/chat/completions", json=body, headers=headers)
    assert blocked.status_code == 422
    assert blocked.json()["error"]["code"] == "blocked_by_policy"
    assert LOW_ENTROPY_KEY not in blocked.text  # the value is never echoed in an error
    # The standard profile does not block it (entropy filter), so it is forwarded, masked or not.
    assert standard_client.post("/v1/chat/completions", json=body, headers=headers).status_code == 200


def test_strict_profile_blocks_card_standard_blocks_too(tmp_path, detector):
    body = {"model": "gds-mock", "messages": [{"role": "user", "content": "Kartennummer 4111 1111 1111 1111."}]}
    headers = {"Authorization": f"Bearer {CLIENT_KEY}"}
    for name in ("policy.yaml", "policy-strict.yaml"):
        client = TestClient(_strict_app(tmp_path / name.replace(".", "_"), name, detector))
        assert client.post("/v1/chat/completions", json=body, headers=headers).status_code == 422, name

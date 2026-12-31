"""A policy that would silently protect less than it says is rejected, the same way everywhere."""

from __future__ import annotations

import pytest

from gds.cli import main
from gds.config import REPO_ROOT
from gds.evalkit.gate import GateError, parse_criteria
from gds.policy import SUPPORTED_ENTITY_TYPES, parse_policy_yaml

BASE = "mode: enforce\ndefault_action: mask\n"
REJECTED = {
    "misspelt entity": BASE + "entities: {CREDIT_CRAD: block}\n",
    "wrong case": BASE + "entities: {email_address: mask}\n",
    "type the detector does not report": BASE + "entities: {URL: mask}\n",
    "misspelt threshold key": BASE + "entity_min_scores: {PHONE_NUMBR: 0.4}\n",
    "threshold above one": BASE + "entity_min_scores: {EMAIL_ADDRESS: 5}\n",
    "threshold below zero": BASE + "entity_min_scores: {EMAIL_ADDRESS: -1}\n",
    "threshold not a number": BASE + "entity_min_scores: {EMAIL_ADDRESS: .nan}\n",
    "min_score above one": BASE + "min_score: 5\n",
    "min_score not a number": BASE + "min_score: .nan\n",
    "min_score boolean": BASE + "min_score: yes\n",
    "threshold boolean": BASE + "entity_min_scores: {EMAIL_ADDRESS: true}\n",
    "unpaired surrogate": BASE + 'allow_list: ["\\ud800"]\n',
    "unsupported action": BASE + "entities: {CREDIT_CARD: redact}\n",
    "unsupported default": "default_action: deny\n",
    "unsupported mode": "mode: off\n",
    "misspelt setting": BASE + "strict_credential: true\n",
    "repeated entity": BASE + "entities: {CREDIT_CARD: block, CREDIT_CARD: allow}\n",
    "repeated section": BASE + "entities: {CREDIT_CARD: block}\nentities: {}\n",
}


@pytest.mark.parametrize("text", REJECTED.values(), ids=REJECTED.keys())
def test_parser_rejects(text):
    with pytest.raises(Exception):
        parse_policy_yaml(text)


@pytest.mark.parametrize("path", ["policy/policy.yaml", "policy/policy-strict.yaml",
                                  "eval/gates/examples/weakened-policy.yaml"])
def test_shipped_policies_still_load(path):
    parse_policy_yaml((REPO_ROOT / path).read_text(encoding="utf-8"))


def test_every_supported_type_may_be_named():
    rules = "".join(f"  {name}: mask\n" for name in sorted(SUPPORTED_ENTITY_TYPES))
    policy, _ = parse_policy_yaml(BASE + "entities:\n" + rules)
    assert set(policy.entities) == SUPPORTED_ENTITY_TYPES


@pytest.mark.parametrize("text", REJECTED.values(), ids=REJECTED.keys())
def test_admin_routes_reject_and_keep_the_active_policy(client, admin_headers, client_headers, text):
    before = client.get("/admin/policy", headers=admin_headers).json()
    saved = client.put("/admin/policy", headers=admin_headers, json={"yaml": text})
    assert saved.status_code == 422 and saved.json()["error"]["code"] == "policy_invalid"
    checked = client.post("/admin/policy/validate", headers=admin_headers, json={"yaml": text})
    assert checked.status_code == 422 and checked.json()["error"]["code"] == "policy_invalid"
    gated = client.post("/admin/policy/gate", headers=admin_headers, json={"policy_yaml": text})
    assert gated.status_code == 422 and gated.json()["error"]["code"] == "policy_invalid"
    after = client.get("/admin/policy", headers=admin_headers).json()
    assert (after["version"], after["sha256"]) == (before["version"], before["sha256"])
    blocked = client.post("/v1/chat/completions", headers=client_headers,
                          json={"model": "gds-mock",
                                "messages": [{"role": "user", "content": "Card 4111 1111 1111 1111"}]})
    assert blocked.status_code == 422 and blocked.json()["error"]["code"] == "blocked_by_policy"


@pytest.mark.parametrize("text", REJECTED.values(), ids=REJECTED.keys())
def test_cli_rejects(tmp_path, capsys, text):
    path = tmp_path / "policy.yaml"
    path.write_text(text, encoding="utf-8")
    assert main(["policy", "validate", str(path)]) == 2
    assert "invalid policy" in capsys.readouterr().err


def test_a_stored_policy_that_is_now_invalid_stops_traffic(client, app, admin_headers, client_headers):
    store = app.state.store
    store.save_policy(REJECTED["misspelt entity"], "stored-before-the-rule", "2026-01-01T00:00:00Z")
    body = {"model": "gds-mock", "messages": [{"role": "user", "content": "hello"}]}
    refused = client.post("/v1/chat/completions", headers=client_headers, json=body)
    assert refused.status_code == 503 and refused.json()["error"]["code"] == "policy_invalid_stored"
    shown = client.get("/admin/policy", headers=admin_headers)
    assert shown.status_code == 503 and shown.json()["error"]["code"] == "policy_invalid_stored"
    good = (REPO_ROOT / "policy" / "policy.yaml").read_text(encoding="utf-8")
    assert client.put("/admin/policy", headers=admin_headers, json={"yaml": good}).status_code == 200
    assert client.post("/v1/chat/completions", headers=client_headers, json=body).status_code == 200


def test_criteria_with_a_repeated_key_are_refused():
    with pytest.raises(GateError):
        parse_criteria("overall: {max_any_leakage: 0.1}\noverall: {min_recall: 0.5}\n")

"""Evaluation metrics, the quality gate, the command line and the admin evaluation routes."""

from __future__ import annotations

import json

import pytest

from gds.cli import main
from gds.config import REPO_ROOT
from gds.evalkit import fixture
from gds.evalkit.engines import Finding, build_engine
from gds.evalkit.gate import GateError, evaluate_gate, parse_criteria
from gds.evalkit.runner import load_dataset
from gds.evalkit.scoring import Scorer

TEXT = "Mail ab@example.org now"  # the address is characters 5 to 19
DOC = {"language": "en", "text": TEXT, "spans": [{"type": "EMAIL_ADDRESS", "start": 5, "end": 19}]}


def score(findings):
    scorer = Scorer()
    scorer.add(DOC, findings)
    return scorer.result()


def test_scoring_separates_whole_partial_and_over_redaction():
    exact = score([Finding("EMAIL_ADDRESS", 5, 19)])
    assert exact["exact"]["f1"] == 1.0 and exact["leakage"]["any_leakage"] == 0.0
    missed = score([])
    assert missed["leakage"]["whole_value_leakage"] == 1.0 and missed["exact"]["recall"] == 0.0
    part = score([Finding("EMAIL_ADDRESS", 5, 7)])
    assert part["leakage"]["partial_leakage"] == 1.0 and part["leakage"]["whole_value_leakage"] == 0.0
    over = score([Finding("EMAIL_ADDRESS", 5, 19), Finding("PERSON", 0, 4)])
    assert over["over_redaction"]["false_redactions"] == 1 and over["over_redaction"]["over_redaction"] > 0


def test_a_finding_the_policy_allows_counts_as_leaked():
    allowed = score([Finding("EMAIL_ADDRESS", 5, 19, redacted=False)])
    assert allowed["exact"]["recall"] == 1.0 and allowed["leakage"]["any_leakage"] == 1.0


def test_fixture_is_deterministic_and_matches_its_manifest():
    docs, info = load_dataset(fixture.NAME)
    manifest = json.loads((REPO_ROOT / "eval/datasets/synthetic_compare_v1_MANIFEST.json").read_text())
    assert info["sha256"] == manifest["sha256"] and len(docs) == manifest["documents"]
    for doc in docs:
        previous = 0
        for span in doc["spans"]:
            assert previous <= span["start"] < span["end"] <= len(doc["text"])
            previous = span["end"]


def report(leak, recall=1.0, sha="x", gold=1):
    slice_ = {"relaxed": {"recall": recall, "precision": 1.0, "gold": gold},
              "leakage": {"any_leakage": leak}, "over_redaction": {"over_redaction": 0.0}}
    metrics = {**slice_, "per_entity": {}, "per_language": {}}
    return {"dataset": {"name": "d", "sha256": sha},
            "engines": [{"id": "e", "label": "E", "status": "ok", "config": {}, "metrics": metrics}]}


def test_gate_passes_fails_and_refuses_to_guess(tmp_path):
    criteria = parse_criteria("overall: {max_any_leakage: 0.1}")
    assert evaluate_gate(criteria, report(0.05), tmp_path)["status"] == "pass"
    assert evaluate_gate(criteria, report(0.2), tmp_path)["status"] == "fail"
    for bad in ("overall: {}", "entities: {EMAIL_ADDRESS: {min_recall: 0.9}}", "languages: {de: {min_recall: 1}}",
                "baseline: {file: missing.json}", "overall: {min_recall: 0.5}"):
        with pytest.raises(GateError):
            evaluate_gate(parse_criteria(bad), report(0.0, recall=None), tmp_path)
    for text in ("[1]", "overall: {max_leak: 1}", "overall: {max_any_leakage: 2}", ": ["):
        with pytest.raises(GateError):
            parse_criteria(text)


def test_gate_detects_regression_and_a_changed_dataset(tmp_path):
    (tmp_path / "base.json").write_text(json.dumps(report(0.1)))
    criteria = parse_criteria("baseline: {file: base.json}")
    assert evaluate_gate(criteria, report(0.1), tmp_path)["status"] == "pass"
    assert evaluate_gate(criteria, report(0.11), tmp_path)["status"] == "fail"
    assert evaluate_gate(criteria, report(0.1, recall=0.9), tmp_path)["status"] == "fail"
    with pytest.raises(GateError):
        evaluate_gate(criteria, report(0.1, sha="other"), tmp_path)


def test_cli_exit_codes(tmp_path, capsys):
    assert main(["policy", "validate", str(REPO_ROOT / "policy/policy.yaml")]) == 0
    bad = tmp_path / "bad.yaml"
    bad.write_text("mode: nope")
    assert main(["policy", "validate", str(bad)]) == 2
    assert main(["redact", "--text", "ab@example.org"]) == 0
    assert "example.org" not in capsys.readouterr().out
    assert main(["redact", "--text", "card 4111 1111 1111 1111", "--fail-on", "block"]) == 1
    regression = str(REPO_ROOT / "eval/gates/regression.yaml")
    weakened = str(REPO_ROOT / "eval/gates/examples/weakened-policy.yaml")
    assert main(["check", "--criteria", regression]) == 0
    assert main(["check", "--criteria", regression, "--policy", weakened]) == 1
    assert main(["check", "--criteria", str(REPO_ROOT / "eval/gates/target.yaml")]) == 1
    assert main(["check", "--criteria", str(bad)]) == 2
    empty = tmp_path / "empty.yaml"
    empty.write_text("overall: {}")
    assert main(["check", "--criteria", str(empty)]) == 3
    missing = tmp_path / "missing.yaml"
    missing.write_text("dataset: nowhere.jsonl\noverall: {min_recall: 0.1}")
    assert main(["check", "--criteria", str(missing)]) == 3


def test_admin_evaluation_routes(client, admin_headers, client_headers):
    engines = client.get("/admin/evaluation/engines", headers=admin_headers).json()
    assert {e["id"] for e in engines["engines"] if e["available"]} >= {"gds-active", "gds-strict", "presidio-plain"}
    assert client.get("/admin/evaluation/engines", headers=client_headers).status_code == 403
    run = client.post("/admin/evaluation/compare",
                      json={"engines": ["gds-strict", "litellm-content-filter"]}, headers=admin_headers).json()
    statuses = {e["id"]: e["status"] for e in run["report"]["engines"]}
    assert statuses == {"gds-strict": "ok", "litellm-content-filter": "unavailable"}
    listed = client.get("/admin/evaluation/reports", headers=admin_headers).json()["reports"]
    assert listed[0]["id"] == run["id"] and listed[0]["status"] == "partial"
    markdown = client.get(f"/admin/evaluation/reports/{run['id']}/markdown", headers=admin_headers)
    assert markdown.status_code == 200 and "Not run" in markdown.text
    assert client.get("/admin/evaluation/reports/999999", headers=admin_headers).status_code == 404
    for payload in ({"engines": ["os:system"]}, {"engines": ["gds-strict"], "dataset": "/etc/hosts"}):
        assert client.post("/admin/evaluation/compare", json=payload, headers=admin_headers).status_code == 400


def test_admin_gate_tests_a_draft_policy_and_reads_no_arbitrary_file(client, admin_headers):
    stored = client.post("/admin/policy/gate", json={}, headers=admin_headers).json()
    assert stored["status"] in ("pass", "fail")
    draft = (REPO_ROOT / "eval/gates/examples/weakened-policy.yaml").read_text()
    assert client.post("/admin/policy/gate", json={"policy_yaml": draft}, headers=admin_headers).json()["status"] == "fail"
    for criteria in ("baseline: {file: ../../policy/policy.yaml}", "baseline: {file: /etc/hosts}",
                     "dataset: /etc/hosts\noverall: {min_recall: 0}"):
        response = client.post("/admin/policy/gate", json={"criteria_yaml": criteria}, headers=admin_headers)
        assert response.status_code == 422 and response.json()["error"]["code"] == "criteria_invalid"
    assert client.get("/admin/policy/gate", headers=admin_headers).json()["criteria_yaml"].startswith("#")


def test_gate_refuses_a_monitor_mode_policy(tmp_path, capsys):
    """Monitor mode forwards the original text, so detection quality must not turn into a pass."""
    policy = tmp_path / "monitor.yaml"
    policy.write_text((REPO_ROOT / "policy" / "policy-strict.yaml").read_text().replace("mode: enforce", "mode: monitor"))
    assert "mode: monitor" in policy.read_text()
    code = main(["check", "--criteria", str(REPO_ROOT / "eval" / "gates" / "regression.yaml"), "--policy", str(policy)])
    assert code == 3
    assert "monitor mode" in capsys.readouterr().err


@pytest.mark.parametrize("text", ["dataset: 2024-13-45", "dataset: !!bool abc"])
def test_criteria_the_yaml_loader_cannot_build_are_a_gate_error(text):
    with pytest.raises(GateError):
        parse_criteria(text)


def test_configured_presidio_detects_cards_in_every_language():
    engine = build_engine("presidio-configured")
    for language in ("en", "de", "fr"):
        found = {f.type for f in engine.analyze("4111 1111 1111 1111", language)}
        assert "CREDIT_CARD" in found, language


def test_gate_needs_a_limit_on_what_is_actually_removed(tmp_path, capsys):
    """A policy that detects everything and allows everything has good recall and leaks every value."""
    criteria = tmp_path / "recall-only.yaml"
    criteria.write_text("overall:\n  min_recall: 0.5\n")
    code = main(["check", "--criteria", str(criteria), "--policy", str(REPO_ROOT / "policy" / "policy-strict.yaml")])
    assert code == 3
    assert "leakage limit or a baseline" in capsys.readouterr().err

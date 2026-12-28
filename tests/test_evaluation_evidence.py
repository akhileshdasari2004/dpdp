import json
from pathlib import Path

import pytest

from gds.config import REPO_ROOT
from gds.evaluation import run_evaluation
from tests.conftest import ADMIN_KEY

DATASET = REPO_ROOT / "eval" / "datasets" / "synthetic_v1.jsonl"
MANIFEST = REPO_ROOT / "eval" / "datasets" / "MANIFEST.json"

pytestmark = pytest.mark.skipif(
    not DATASET.exists(),
    reason="synthetic_v1 is withheld from the release; see docs/benchmark-summary.md",
)


def test_dataset_hash_matches_manifest():  # AC-EVAL-02
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    import hashlib

    assert hashlib.sha256(DATASET.read_bytes()).hexdigest() == manifest["sha256"]
    assert manifest["data"] == "synthetic"


def test_evaluation_is_reproducible(detector):  # AC-EVAL-01
    first = run_evaluation(detector, DATASET, MANIFEST, 0.5, frozenset(), {"PHONE_NUMBER": 0.4})
    second = run_evaluation(detector, DATASET, MANIFEST, 0.5, frozenset(), {"PHONE_NUMBER": 0.4})
    assert first["metrics"]["exact"] == second["metrics"]["exact"]
    assert first["metrics"]["per_type"] == second["metrics"]["per_type"]


def test_evaluation_refuses_mismatched_manifest(detector, tmp_path):
    bad = tmp_path / "MANIFEST.json"
    bad.write_text(json.dumps({"name": "x", "seed": 1, "sha256": "0" * 64}), encoding="utf-8")
    import pytest

    with pytest.raises(ValueError):
        run_evaluation(detector, DATASET, bad, 0.5, frozenset())


def test_evaluation_run_is_stored_and_listed(client, admin_headers):
    response = client.post("/admin/evaluation/run", headers=admin_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["metrics"]["data"] == "synthetic"
    assert data["run_id"] >= 1
    runs = client.get("/admin/evaluation/runs", headers=admin_headers).json()["runs"]
    assert runs[0]["id"] == data["run_id"]
    assert "documents" in runs[0]["metrics"]


def test_evidence_has_sections_phrases_and_limitations(client, client_headers, admin_headers, settings):  # AC-EVID-01/02
    client.post("/admin/evaluation/run", headers=admin_headers)
    data = client.post(
        "/admin/evidence/export", json={"start": "2000-01-01", "end": "2100-01-01"}, headers=admin_headers
    ).json()
    markdown = data["markdown"]
    for heading in [
        "## 1. Scope and configuration",
        "## 2. Control activity",
        "## 3. Control mapping",
        "## 4. Evaluation reference",
        "## 5. Limitations",
        "## 6. Not a certification",
    ]:
        assert heading in markdown
    assert "not a GDPR certification" in markdown
    assert "does not prove" in markdown
    assert data["evidence"]["control_mapping"]["controls"]
    assert Path(data["files"]["json"]).exists() and Path(data["files"]["markdown"]).exists()


def test_evidence_rejects_reversed_range(client, admin_headers):
    response = client.post(
        "/admin/evidence/export", json={"start": "2030-01-01", "end": "2020-01-01"}, headers=admin_headers
    )
    assert response.status_code == 422

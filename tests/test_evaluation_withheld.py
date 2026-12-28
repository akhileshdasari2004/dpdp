"""With the development dataset withheld, the Evaluation Lab explains the state instead of failing unexplained."""

from dataclasses import replace

from fastapi.testclient import TestClient

from gds.app import create_app
from tests.conftest import ADMIN_KEY

HEADERS = {"Authorization": f"Bearer {ADMIN_KEY}"}


def _client_without_dataset(settings, detector, tmp_path):
    withheld = replace(
        settings,
        eval_dataset_path=tmp_path / "absent.jsonl",
        eval_manifest_path=tmp_path / "absent.json",
    )
    return TestClient(create_app(withheld, detector=detector))


def test_run_is_refused_with_a_stated_reason_when_dataset_is_withheld(settings, detector, tmp_path):
    client = _client_without_dataset(settings, detector, tmp_path)
    response = client.post("/admin/evaluation/run", headers=HEADERS)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "evaluation_dataset_withheld"


def test_runs_listing_reports_the_dataset_as_unavailable(settings, detector, tmp_path):
    client = _client_without_dataset(settings, detector, tmp_path)
    body = client.get("/admin/evaluation/runs", headers=HEADERS).json()
    assert body["dataset_available"] is False
    assert body["runs"] == []

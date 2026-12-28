"""Shared fixtures. Detection loads real spaCy models once per session (about 5 seconds)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gds.app import create_app  # noqa: E402
from gds.config import Settings  # noqa: E402
from gds.detection import Detector  # noqa: E402

CLIENT_KEY = "client-key-for-tests-0123456789abcdef"
ADMIN_KEY = "admin-key-for-tests-0123456789abcdef-x"


@pytest.fixture(scope="session")
def detector() -> Detector:
    return Detector()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        client_api_key=CLIENT_KEY,
        admin_api_key=ADMIN_KEY,
        db_path=tmp_path / "gds.sqlite3",
        policy_path=ROOT / "policy" / "policy.yaml",
        export_dir=tmp_path / "exports",
    )


@pytest.fixture
def app(settings: Settings, detector: Detector):
    return create_app(settings, detector=detector)


@pytest.fixture
def client(app) -> TestClient:
    return TestClient(app)


@pytest.fixture
def client_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {CLIENT_KEY}"}


@pytest.fixture
def admin_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {ADMIN_KEY}"}

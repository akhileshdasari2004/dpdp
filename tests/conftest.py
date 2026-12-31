"""Shared fixtures. Detection loads real spaCy models once per session (about 5 seconds)."""

from __future__ import annotations

import re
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


SERVER_REQUEST_ID = r"[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}"  # the shape of uuid4().hex


def without_server_numbers(text: str) -> str:
    """`text` with request ids blanked and latencies set to 0, for checks that look for pieces of a test value.

    The server draws one and measures the other, and their digits can match part of a card by chance. Only a
    well-formed value in its own field is removed, so a value that leaks into either field is still found.
    """
    text = re.sub(rf'("request_id":\s*"){SERVER_REQUEST_ID}(")', r"\1\2", text)
    return re.sub(r'("latency_ms":\s*)\d{1,6}\.\d+', r"\g<1>0", text)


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

"""OpenAPI description of the public API, generated from the application.

The server itself serves no schema or documentation routes. The description is committed as docs/openapi.json
(a test keeps it in step) and can be printed with `gdpr-shield openapi`.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from gds.app import create_app
from gds.config import Settings

PUBLIC_PREFIXES = ("/v1/", "/health", "/ready")


class _NoDetector:
    """The schema needs the routes, not the models."""

    ner_model = None
    entities: list[str] = []


def build_spec() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as directory:
        # Placeholder keys for a throwaway application that never serves a request.
        settings = Settings(client_api_key="c" * 32, admin_api_key="a" * 32,
                            db_path=Path(directory) / "schema.sqlite3", export_dir=Path(directory) / "exports")
        app = create_app(settings, detector=_NoDetector())
        spec = app.openapi()
        app.state.store.close()
    spec["info"] = {
        "title": "GDPR Shield API",
        "version": spec["info"]["version"],
        "description": (
            "Local privacy detection, redaction and policy checks, and an OpenAI-compatible gateway. "
            "Errors are {\"error\": {\"code\": ...}}. Offsets are Unicode code points. "
            "Detection is best effort and does not establish legal compliance."
        ),
    }
    spec["servers"] = [{"url": "http://127.0.0.1:8080", "description": "Local default"}]
    spec["paths"] = {path: item for path, item in spec["paths"].items() if path.startswith(PUBLIC_PREFIXES)}
    for path, item in spec["paths"].items():
        for operation in item.values():
            responses = operation["responses"]
            # The application answers a validation failure with 400, so FastAPI's default 422 entry is removed.
            if "HTTPValidationError" in str(responses.get("422", "")):
                del responses["422"]
            if path.startswith("/v1/"):
                operation["security"] = [{"bearer": []}, {"apiKey": []}]
    components = spec.setdefault("components", {})
    for name in ("HTTPValidationError", "ValidationError"):
        components.get("schemas", {}).pop(name, None)
    components["securitySchemes"] = {
        "bearer": {"type": "http", "scheme": "bearer", "description": "Client API key"},
        "apiKey": {"type": "apiKey", "in": "header", "name": "x-api-key", "description": "Client API key"},
    }
    return spec

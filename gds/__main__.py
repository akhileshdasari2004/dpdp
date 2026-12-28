"""Start the server: python -m gds  (binds 127.0.0.1 unless GDS_BIND is set explicitly)."""

from __future__ import annotations

import uvicorn

from gds.app import create_app
from gds.config import Settings


def main() -> None:
    settings = Settings.from_env()
    app = create_app(settings)
    uvicorn.run(app, host=settings.bind_host, port=settings.bind_port, workers=1, log_level="warning")


if __name__ == "__main__":
    main()

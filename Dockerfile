# GDPR Shield gateway image.
# STATUS: UNVERIFIED BUILD. No container runtime is installed on the build machine, so this image has not been built
# or run. Phase 6 corrected the start command: the previous `uvicorn gds.app:app` fails with
# 'Attribute "app" not found in module "gds.app"' because gds.app exposes the create_app factory, not an app object.
# The start command below is the package entry point, which was run locally. The Docker build is unverified: no container runtime was available in development.
#
# Model weights are NOT included. spaCy models have licences that must be reviewed before redistribution
# (see docs/license-inventory.md; fr_core_news_md is LGPL-LR). The image therefore has no NLP models and
# will refuse to start the detector until the operator supplies them. That is the intended fail-closed behaviour.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY pyproject.toml README.md ./
COPY gds ./gds
COPY policy ./policy
RUN pip install --no-cache-dir .

RUN useradd --create-home --uid 10001 gds && mkdir -p /app/data && chown gds /app/data
USER gds

# Operator must set GDS_CLIENT_API_KEY and GDS_ADMIN_API_KEY (each >= 32 chars, distinct) at run time. No defaults.
# SQLite database is written to /app/data (owned by the non-root user). Mount a volume there to keep it.
# Container binds 0.0.0.0 INSIDE the container only. Publish on host loopback, e.g.
#   docker run -p 127.0.0.1:8080:8080 ...
# so the host port is not exposed to the network.
# Container-internal bind only. The gateway otherwise binds 127.0.0.1 (default).
ENV GDS_BIND=0.0.0.0
EXPOSE 8080
CMD ["python", "-m", "gds"]

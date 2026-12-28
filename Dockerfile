# GDPR Shield gateway image.
# STATUS (2026-12-28): the image BUILDS on arm64 (Colima 0.10.3, Docker 29.5.2, legacy builder).
# It refuses to start the detector without spaCy models (fail closed). With the models mounted at run time,
# the route and profile checks pass against the final code mounted over this image. The image itself was not
# rebuilt from the final commit. See docs/release-notes-v4.md and docs/docker-verification.md.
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

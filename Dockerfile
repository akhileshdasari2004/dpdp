# GDPR Shield gateway image.
# Runtime dependencies come only from requirements.lock.txt (67 pins, no test
# tools, no spaCy models). Test and CI tools are in requirements-dev.lock.txt and are not installed here.
# The image contains no spaCy models: it refuses to start the detector without them (fail closed). Operators mount
# the models at run time (see docs/model-provisioning.md). Built and checked on arm64 under Colima only.
#
# Model weights are NOT included. spaCy models have licences that must be reviewed before redistribution
# (see docs/license-inventory.md; fr_core_news_md is LGPL-LR). The optional NER model is not in the image either.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY pyproject.toml README.md requirements.lock.txt ./
COPY gds ./gds
COPY policy ./policy
# Default acceptance criteria and baseline for the console's quality gate.
COPY eval/gates ./eval/gates
# Install exactly the pins in requirements.lock.txt with no dependency resolution, then the project itself without
# dependencies. pip check confirms that the installed set satisfies every declared dependency.
RUN pip install --no-cache-dir --no-deps -r requirements.lock.txt \
 && pip install --no-cache-dir --no-deps . \
 && pip check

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

# GDPR Shield gateway image.
# STATUS (release candidate v4.0.0-rc.1, 2026-12-28): built on arm64 (Colima 0.10.3, Docker 29.5.2, legacy builder).
# The dependency install uses requirements.lock.txt (70 pins, verified with pip check and by comparing the image's
# installed set with the lock). The image contains no spaCy models: it refuses to start the detector without them
# (fail closed). With the models mounted at run time, the route and profile checks pass on this image. Checks and
# records: docs/release-notes-v4.0.0-rc.1.md and docs/evidence/v6/container/. Not tested on amd64 or Linux.
#
# Model weights are NOT included. spaCy models have licences that must be reviewed before redistribution
# (see docs/license-inventory.md; fr_core_news_md is LGPL-LR). The image therefore has no NLP models and
# will refuse to start the detector until the operator supplies them. That is the intended fail-closed behaviour.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY pyproject.toml README.md requirements.lock.txt ./
COPY gds ./gds
COPY policy ./policy
# Install exactly the 70 pins in requirements.lock.txt, with no dependency resolution. The three spaCy model lines
# (name @ URL) are removed first: model wheels are operator-supplied and are never part of the image (see
# docs/license-inventory.md). pip check then confirms that the installed set satisfies every declared dependency.
RUN grep -v ' @ ' requirements.lock.txt > /tmp/requirements.image.txt \
 && pip install --no-cache-dir --no-deps -r /tmp/requirements.image.txt \
 && rm /tmp/requirements.image.txt \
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

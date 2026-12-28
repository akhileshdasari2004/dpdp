# Docker build and runtime verification

Date: 2026-12-28. Branch `detection-v4`, commit `d602a21`. Host: Apple Silicon Mac, 8 GB RAM.

## Environment

- Runtime: Colima 0.10.3, VM driver `vz`, 2 CPUs, 3 GiB memory, 15 GiB disk. Installed with Homebrew, which the owner approved. Docker Desktop was not used because it is not free for every user, and the project's zero-spend rule applies.
- Docker CLI 29.10.2. Docker server 29.5.2, arm64. No buildx plugin is installed, so `docker build` used the legacy builder.

## Results

| Check | Result |
|---|---|
| `docker build` from the Dockerfile in this checkout | **PASS**. Image `gds-shield:detection-v4`, 584 MB. |
| Container runs as a non-root user | **PASS**. uid 10001 (`gds`). |
| No spaCy model packages in the image | **PASS**. `pip list` shows none of the `core_news` or `core_web` packages. |
| Container start with test keys and no models | **PASS as fail-closed**. Exit status 1 after the detector fails to load: `OSError: [E050] Can't find model 'en_core_web_md'`. The gateway does not start and does not serve traffic. |
| Gateway routes (`/v1/chat/completions`, admin, health) | **NOT RUN**. The gateway never reached a listening state, because no models are supplied. |
| Egress and audit behaviour inside the container | **NOT RUN**, for the same reason. The local host tests cover them. |

The test keys were random values generated for this run. They were not stored and are not in the repository.

## What this does not establish

- It does not show that the container serves traffic. An operator must supply the spaCy models, and the licence review in `docs/license-inventory.md` applies before redistribution.
- The start-up failure is an unhandled traceback, not a clean refusal message. It is still a refusal to start, but the message could be clearer.
- The image installs dependencies with `pip install .` and no lock file, so its dependency versions are not pinned. `requirements.lock.txt` exists and is used for the test environment, but the Dockerfile does not use it.
- Only arm64 was tested.

## Next steps

1. Decide whether the Dockerfile should install from `requirements.lock.txt` so the image is reproducible.
2. Decide how operators supply the models: a volume at a fixed path, or a derived image built by the operator.
3. Make the start-up refusal a clean error message.

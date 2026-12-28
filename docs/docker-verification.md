# Docker build and runtime verification

## Release candidate v4.0.0-rc.2 (2026-12-28): current image

Image `gds-shield:v4.0.0-rc.2`, image ID `514eeb6314ab`, built with the legacy builder from the staged source tree of the release branch. Host: Apple Silicon Mac. Colima 0.10.3 (vz), 2 CPUs, 3 GiB memory, 15 GiB disk. Docker server 29.5.2. Records are in `docs/evidence/rc2/container/`.

| Check | Result |
|---|---|
| `docker build` from the release source tree | PASS |
| Installed packages in the image | PASS. The 67 pins of `requirements.lock.txt`, exactly, plus the project package. No test tools and no spaCy models |
| `pip check` in the image | PASS. No broken requirements |
| Start with no models | PASS as fail-closed. Exit status 1 (`OSError: [E050] Can't find model 'en_core_web_md'`) |
| Four start-up refusal cases | PASS. Each exits with status 1 (`startup-refusals-rc2.txt`) |
| Strict default: 34 route checks | PASS, 34 of 34, with models mounted read-only from outside the image |
| Strict default: profile checks | PASS, 4 of 4 |
| Demo mode: route checks | PASS, 6 of 6 |
| Standard profile: profile checks | PASS, 4 of 4. Run alone; the container was not killed for memory |
| Tracebacks in the strict, demo and standard logs | 0 |

What this does not establish: arm64 under Colima only (no amd64 or Linux host). An `ml` start-up with a model directory is refused, but the refusal is an unhandled traceback, not a clean message (see item 3 below). The containers were run one at a time because the 3 GiB VM ran out of memory with three of them in the previous round.

## Earlier record: detection-v4 image (2026-12-28)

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
- Superseded for v4.0.0-rc.2: the image installs its dependencies from `requirements.lock.txt`, and this bullet describes the earlier detection-v4 image.
- Only arm64 was tested.

## Next steps

1. Done for v4.0.0-rc.2: the Dockerfile installs from `requirements.lock.txt`.
2. Handled for v4.0.0-rc.2: operators mount a models directory read-only at a fixed path (see `docs/model-provisioning.md`). A derived image is not provided.
3. Still open: make the start-up refusal a clean error message.

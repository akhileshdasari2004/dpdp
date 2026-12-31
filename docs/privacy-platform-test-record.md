# Test record: privacy platform additions (2026-12-31)

Machine: MacBook Air, Apple M1 (8 cores), 8 GB, macOS 26.6, Python 3.12.13, Node 24.10. Synthetic data only.
Branch `feature/privacy-platform-enhancements`, from `main` at `28100d0`.

## Automated tests

| Run | Result |
|---|---|
| Baseline on `main` before any change | 396 passed, 6 skipped |
| This branch, full suite | 466 passed, 6 skipped |
| After the release acceptance fixes | 472 passed, 6 skipped |
| TypeScript client (`node --test`) | 11 passed |

The six skipped tests need the withheld development dataset. The suite was run in three parts that together cover
all test files.

## Run against a live server

| Check | Result |
|---|---|
| `curl.sh`, `python_app.py`, `node_app.ts`, `openai_client.py`, `support_workflow.py` | all exit 0 |
| Privacy routes without a key / with the admin key | 401 / 403 |
| 300,000-byte body; chunked body | 413; 411 |
| `/openapi.json`, `/docs` | 404 |
| Privacy route in demonstration mode | 404 |
| Console: comparison, gate, draft validation, draft gate, both downloads | worked |
| Server log after the probes | empty |

## Quality gate

| Policy and criteria | Exit |
|---|---|
| strict, `regression.yaml` | 0 |
| weakened example, `regression.yaml` | 1 |
| standard, `regression.yaml` | 1 |
| strict, `target.yaml` | 1 |
| criteria that define no check | 3 |

## Latency of the privacy API

One server process, client on the same machine, loopback. Raw record:
[results/perf_privacy_api_2026-12-31.json](results/perf_privacy_api_2026-12-31.json).

| Workload | Concurrency | Requests | p50 ms | p95 ms | Requests/s |
|---|---|---|---|---|---|
| redact, one short text | 1 | 300 | 9.5 | 12.6 | 103.5 |
| redact, one short text | 4 | 300 | 32.3 | 36.0 | 123.1 |
| redact, 5,000 characters | 1 | 60 | 110.3 | 110.9 | 9.1 |
| redact, 5,000 characters | 4 | 60 | 438.4 | 440.0 | 9.1 |
| batch check, 20 short texts | 1 | 60 | 109.8 | 112.6 | 9.2 |
| batch check, 20 short texts | 4 | 60 | 443.6 | 497.3 | 9.0 |

Throughput barely rises with concurrency: detection runs in one process. These figures say nothing about other
hardware or about scaling.

## Release acceptance load test

`eval/perf_load.py`, one run, same machine, with other applications open (load average about 4.8 at the start).
Raw record: [results/perf_release_acceptance_2026-12-31.json](results/perf_release_acceptance_2026-12-31.json).

| Workload | Concurrency | Requests | p50 ms | p95 ms | p99 ms | Requests/s | Errors |
|---|---|---|---|---|---|---|---|
| redact, one short text | 1 | 1000 | 9.4 | 11.6 | 14.4 | 102.9 | 0 |
| redact, one short text | 5 | 1000 | 44.7 | 55.6 | 99.0 | 106.6 | 0 |
| redact, one short text | 10 | 1000 | 81.6 | 93.0 | 111.6 | 120.4 | 0 |
| redact, one short text | 20 | 1000 | 161.5 | 184.3 | 213.7 | 121.8 | 0 |
| redact, 5,000 characters | 1 | 100 | 110.4 | 112.2 | | 9.0 | 0 |
| redact, 5,000 characters | 20 | 100 | 2228.2 | 2729.4 | | 8.6 | 0 |
| batch check, 20 short texts | 1 | 100 | 108.8 | 116.4 | | 9.0 | 0 |
| batch check, 20 short texts | 20 | 100 | 2132.1 | 2463.0 | | 9.2 | 0 |

- Start-up to ready: about 5 s. Resident memory at start: about 1.1 GB. Shutdown: under 1 s, exit 0.
- The server used one CPU core. Two processes gave 204 requests/s against 107 for one (short text, concurrency 10).
- `/health` took 2.2 s while a 100,000-character batch was running, against 6 ms idle: the privacy handlers run the
  synchronous detector on the event loop.

## Installation and container

- Fresh clone of the branch: locked install (42 s), editable install, SDK install, `pip check` clean, and the
  `gdpr-shield` command present.
- Container: built with Colima on arm64 and run with models mounted read-only (copied from the local environment,
  not fetched with `scripts/provision_models.sh`). `/health`, `/ready`, a redaction, the quality gate, the console,
  uid 10001 and `gdpr-shield policy validate` worked. Image size 589 MB.

## Secret scan

`detect-secrets` 1.5.0 against `.secrets.baseline`. New flagged lines were reviewed: dataset and policy hashes, a
checksum alphabet and URLs used to test rejection. None is a credential.

## Not run

- The new GitHub Actions workflow has not run on GitHub.
- No live model (Ollama) call was made for the new features.
- LiteLLM was not installed or compared.
- Screen readers, Safari, Firefox and touch devices.
- No load, soak or multi-user test, and no penetration test.

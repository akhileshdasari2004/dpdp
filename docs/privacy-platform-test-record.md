# Test record: privacy platform additions (2026-12-31)

Machine: MacBook Air, Apple M1 (8 cores), 8 GB, macOS 26.6, Python 3.12.13, Node 24.10. Synthetic data only.
Branch `feature/privacy-platform-enhancements`, from `main` at `28100d0`.

## Automated tests

| Run | Result |
|---|---|
| Baseline on `main` before any change | 396 passed, 6 skipped |
| This branch, full suite | 466 passed, 6 skipped |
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

# Release v2 task ledger

Status values: **DONE** (ran, evidence listed), **PARTIAL** (some of the requirement ran, the rest did not), **NOT DONE**, **NOT VERIFIED** (could not run in this environment), **BLOCKED** (needs an input the work cannot supply).

Baseline: public commit `4c3db7d` (release v1.0.0). Work is on branch `v2-hardening`. Nothing is pushed.

Environment: macOS 26.6.2, 8 CPU cores, 8 GB RAM, Python 3.12.13 in the development virtualenv, `pip check` clean, `compileall` clean. Ollama running locally with `qwen2.5:1.5b`, digest `65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b`.

| ID | Task | Status | Evidence | Result | Remaining risk |
|---|---|---|---|---|---|
| P0-1 | Baseline: tests, pip check, compileall, proxy reproduction | DONE | Commands below | Original suite 227 passed, 6 skipped. With `ALL_PROXY` set, 85 errors reproduced. | None for the baseline |
| P0-1 | Run `gds_reviewer_smoke.py` before changes | BLOCKED | None | Neither `gds_reviewer_smoke.py` nor `gds_reviewer_baseline.json` is on this machine (searched Downloads, Desktop and home). The harness was not run. | Harness regression evidence is missing. Needs the two files. |
| P0-1 | Ambient proxy fix (trust_env) | DONE | `tests/test_providers_egress.py` | `trust_env=False`, redirects off, reply read in bounded chunks. 2 of the 9 new tests fail on the published code (proxy import error, full buffering of oversized replies). | Operator-approved proxies are not supported yet. |
| P0-2 | Sanitised v2 dataset and generator | NOT DONE | None | n/a | Only the development set `synthetic_v1` was used for regression. |
| P0-3 | External corpus (ai4privacy/pii-masking-openpii-1m) | NOT DONE | None | Licence, revision and columns not verified; nothing downloaded. | No external measurement exists. |
| P0-4 | Metric correctness (F1 = 0 for missed types, one-to-one matching) | DONE | `tests/test_eval_metrics.py` (9 hand-computed tests) | A type with gold spans and no predictions now scores F1 = 0 and counts toward macro-F1. Micro-F1 is unchanged. | Lenient matching is greedy, not optimal. Unicode offset validation not added. |
| P0-5 | Wire-capture harness | PARTIAL | `eval/live_egress_check.py`, `docs/evidence/v2/live-ollama-*.json` | An independent relay recorded the bytes sent to Ollama for 5 synthetic cases. No statistical wire benchmark. | Five cases are not a benchmark. |
| P0-6 | Vanilla Presidio baseline | NOT DONE | None | n/a | No comparison exists. |
| P0-A | Phone detection | PARTIAL | `gds/recognizers.py`, `tests/test_recognizers_v2.py` | Labelled and unlabelled `+` candidates added. The drama-range number is now found (score 0.45, possible-number check). Domestic numbers are not covered. | Recall target (98%) not measured. Bare digit strings can still be phones (existing Presidio rule). |
| P0-B | Date of birth | NOT DONE | None | n/a | Brief cases not tested. |
| P0-C | Names and places | PARTIAL | `tests/test_recognizers_v2.py` | Context-anchored names (EN/DE/FR) added, score 0.8. Presidio NER still labels "Fasse" as a name in one German case. | Not measured. Organisation false positives ("Customer Success") remain. |
| P0-D | Reserved-domain e-mail | DONE for tests | `tests/test_recognizers_v2.py`, live case | `.test`, `.example`, `.invalid`, `.localhost` addresses are detected. Syntactic only, no DNS. | Not measured at scale. |
| P0-E | Obfuscation and normalisation limits | NOT DONE | None | n/a | n/a |
| P0-F | Freeze and single holdout run | NOT DONE | None | n/a | n/a |
| S1 | Reply screening for names, places, organisations | PARTIAL | `gds/policy.py`, `gds/gateway.py`, `policy/policy-strict.yaml`, `tests/test_reply_scan.py` | Opt-in `reply_scan_ner_types` flag. Standard policy unchanged. Strict policy scans and masks these types in replies. | Tests call the scan step directly, not through HTTP with a provider spy. Language fallback and unknown-language rules not done. |
| S2 | Placeholder namespace and literal-placeholder collisions | NOT DONE | None | n/a | Placeholders still use predictable counters. |
| S3 | Provider egress (trust_env, redirects, bounded reads) | DONE | `tests/test_providers_egress.py` | See P0-1. | `allow_private` allowlist semantics in `config.py` not changed. |
| S4 | Input framing and parameter handling | NOT DONE | None | n/a | Unchanged from v1.0.0. |
| S5 | Admin trace, audit preflight, fault injection | NOT DONE | None | n/a | Existing tests only. |
| S6 | Monitor mode labelling | NOT DONE | None | n/a | Existing behaviour. |
| S7 | Operations (rate limits, readiness and liveness split) | NOT DONE | None | n/a | n/a |
| S7 | SECURITY.md | DONE | `SECURITY.md` | Reporting route, scope, limitations. The private reporting option is unverified. | Confirm private vulnerability reporting is enabled on the repository. |
| P1-1 | Docker build and runtime smoke | NOT VERIFIED | None | No container runtime installed. | Unverified. |
| P1-2 | CI workflow, pip-audit, secret scanning | NOT DONE | None | No hosted run exists. | n/a |
| P1-3 | Real local model through the gateway | PARTIAL | `eval/live_egress_check.py`, `docs/evidence/v2/` | EN, DE, FR synthetic cases and a card block were run through the real gateway and the real model. Before the recognizer changes, gold values reached the model in 3 of 3 positive cases. After, none did. | Five cases. Model writes bare `PERSON_1` tokens that are not restored. Cloud provider not tested (not approved). |
| P1-4 | Real streaming | NOT DONE | None | Streaming is refused (`streaming_not_supported`), as before. | n/a |
| P1-5 | OpenAI SDK compatibility check | NOT DONE | None | n/a | n/a |
| P1-6 | Load test and overhead measurement | NOT DONE | None | n/a | No p95 gateway overhead measured. |
| P1-7 | Metrics endpoint | NOT DONE | None | n/a | n/a |
| P1-8 | Vertical demos | NOT DONE | None | n/a | Existing demo (`gds/demo.py`) unchanged. |
| P1-9 | Control map and threat model updates | NOT DONE | None | n/a | T-45 and T-73 not updated. |
| P1-10 | README and release notes for v2 | NOT DONE | None | n/a | README is the v1.0.0 text. |

## Measured results (this run)

Development set `synthetic_v1` (tuned on in a previous phase; regression check only). Published code and new code give identical numbers:

- Exact micro F1 0.9375, precision 0.9184, recall 0.9574, exact macro F1 0.9575.

The historical stored results are unchanged. The code hash used for benchmark reproduction changed, so revision 4 of the manifest does not reproduce on this code. No new manifest revision has been written.

## Commands used

```bash
cd <release-repo>
python -m pip check
python -m compileall -q gds eval tests
python -m pytest -q -p no:cacheprovider
env ALL_PROXY=socks5://127.0.0.1:9 HTTPS_PROXY=socks5://127.0.0.1:9 python -m pytest -q -p no:cacheprovider
python eval/live_egress_check.py <release-repo> /path/to/output-dir
```

The live check starts the gateway on `127.0.0.1:8201` and expects Ollama on `127.0.0.1:11434` with `qwen2.5:1.5b`. It generates its own keys in memory and does not print them.

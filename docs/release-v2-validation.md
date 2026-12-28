# Release v2 validation (interim)

This is not a release candidate. Several release gates are not met or have not been run. The full task list and its status are in [48h-release-checklist.md](48h-release-checklist.md).

Baseline commit: `4c3db7d` (v1.0.0). Working branch: `v2-hardening`. Nothing has been pushed.

## Release gates

| Gate | Requirement | Status | Evidence |
|---|---|---|---|
| 1. Tests | Full original tests plus new tests green; skips explained | **Passed on this machine.** 262 passed, 6 skipped. The 6 skips need the withheld `synthetic_v1` dataset. | `pytest -q` in the release repository |
| 1. Clean setup | Fresh environment and clean container | **Not run.** No container runtime; no fresh environment built. | n/a |
| 2. Frozen challenge set | Exact F1 at least 0.90, leakage below 2% | **Not run.** The dataset is withheld and was not re-run. No improvement is claimed on it. | Stored results in `docs/benchmark-summary.md`, unchanged |
| 3. External held-out corpus | Separate unmodified corpus, exact and lenient metrics | **Not run.** Corpus not verified or downloaded. | n/a |
| 4. Security regression | Zero protected leaks in expected block or mask cases; clean benign cases unmodified; no raw data in logs | **Partial.** Provider egress and reply tests pass. Egress capture ran on 5 synthetic cases. No deterministic leak suite across the full scope. | `tests/test_providers_egress.py`, `tests/test_reply_scan.py`, `docs/evidence/v2/` |
| 5. Live model | Real model, synthetic cases, independent egress capture | **Partial.** Real local model (`qwen2.5:1.5b`) through the real gateway, 5 cases, egress captured by a relay. | `docs/evidence/v2/live-ollama-before.json`, `docs/evidence/v2/live-ollama-after.json` |
| 6. Benign and utility | Benign block rate at most 2% on a large negative set | **Not measured** at scale. Five benign or reference cases were checked by hand. | `tests/test_recognizers_v2.py` |

## Measurements

### Live model (5 synthetic cases, one run each)

| Case | Before recognizer changes | After recognizer changes |
|---|---|---|
| EN-01 (name, reserved e-mail, drama-range phone) | 2 of 3 gold values in egress | 0 of 3 |
| DE-01 (name, reserved e-mail) | 2 of 2 in egress | 0 of 2 |
| FR-01 (name, reserved e-mail) | 1 of 2 in egress | 0 of 2 |
| BLOCK-01 (test card) | 422, 0 upstream requests | 422, 0 upstream requests |
| BENIGN-01 | Forwarded unchanged | Forwarded unchanged |

Latencies on this machine were 0.8 to 9.7 seconds per case for the model, including first-load time. Those figures are model latency, not gateway overhead, and were not measured separately. The model's reply sometimes repeats values. In DE-01 after the change, the reply contains the original name and e-mail because the gateway restored placeholders that this request issued, which is the intended behaviour. The FR-01 reply contains a bare `PERSON_1` token, which is not a placeholder the gateway recognises, so it was not restored.

Five cases are a smoke test, not a benchmark. Do not read the counts as rates.

### Development set `synthetic_v1` (regression only)

| Measure | Published code | New code |
|---|---|---|
| Exact micro F1 | 0.9375 | 0.9375 |
| Precision | 0.9184 | 0.9184 |
| Recall | 0.9574 | 0.9574 |
| Exact macro F1 | 0.9575 | 0.9575 |

No change on this set. It was tuned on in an earlier phase, so it does not show improvement.

## Known failures

- The gateway does not yet meet the frozen-set targets. Those targets were not re-run.
- The external corpus has not been measured, so there is no external number.
- Phone recall (target 98%) has not been measured.
- Dates of birth were not changed.
- Placeholder names are still counter-based.
- Input framing and parameter handling are unchanged from v1.0.0.
- Docker, CI and the dependency scan have not been run.
- The reviewer harness (`gds_reviewer_smoke.py`) could not be run because its files are not on this machine.

## Score against the rubric (judgement, not measured)

Conservative estimate: **about 40 of 100**. Categories with partial evidence: detection (phone and name candidates, measured only on five live cases), evaluation credibility (metric correction only), security (provider egress and opt-in reply scanning), real model (five cases). Operability, the regulatory narrative and external evaluation have no evidence yet. This is not a 90-point release.

## Reproduction

```bash
cd <release-repo>
python -m pytest -q -p no:cacheprovider
python eval/live_egress_check.py <release-repo> /path/to/output-dir
```

The live check needs Ollama on `127.0.0.1:11434` with `qwen2.5:1.5b` installed.

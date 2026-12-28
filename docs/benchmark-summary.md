# Benchmark summary

Status: **experimental, measured on test data.** These results describe detection on synthetic and frozen test sets. They do not measure real-world privacy effectiveness, and they are not evidence of GDPR compliance.

## 1. What is published and what is withheld

| Dataset | Role | Status in this release |
|---|---|---|
| `synthetic_v1` | Development set | **Withheld.** Tuned on. Not reviewed for publication (41 key-shaped strings). The manifest and result files are published. |
| `heldout_v1` | Diagnostic | **Withheld.** Baseline recorded, not to be used for tuning. |
| `heldout_v2` | Diagnostic | **Withheld.** Baseline recorded, not to be used for tuning. |
| `fresh_v3` | Single diagnostic run | **Withheld.** Run once; not to be tuned against. |
| `challenge_v1` | Frozen challenge set | **Withheld.** Contains a disclosed generator defect (20 of 36 card values were not Luhn-valid). Kept as recorded. Not independent. |
| `challenge_v1_1` | Frozen challenge set (corrected cards) | **Withheld.** Not independent of the design team. Not to be tuned against. |

Published alongside the withheld datasets:

- The dataset **manifests** (`eval/datasets/*MANIFEST.json`). They record file names, SHA-256 hashes, sizes and generation notes. They contain no document text.
- The **result files** (`docs/results/`). Each records the dataset hash, policy hash, metrics and counts. They contain no document text.
- The **benchmark manifests** (`eval/benchmark_manifest*.json`). Revisions 1 to 4 are kept as history. Stored results are never overwritten.

The generators that would recreate the withheld datasets are not published, so the datasets cannot be regenerated from this release.

## 2. What can be reproduced from release artifacts

| Check | Reproducible from the release? | How |
|---|---|---|
| Unit, API, privacy and recogniser tests | **Yes** | `python -m pytest -q`. 227 pass, 6 skip because they need `synthetic_v1`. |
| Code and policy hash checks | **Partly.** The tool needs the dataset file. | `eval/reproduce.py` refuses to run if the code, policy or dataset hash differs from the manifest. Without the withheld dataset, it cannot complete. |
| The numbers in `docs/results/` | **No**, unless the owner supplies the withheld dataset with a matching SHA-256 | The published files record the hashes that a supplied file must match. |
| Live-model check | Requires Ollama and a locally installed model | `eval/live_ollama_check.py` records what was sent upstream and what came back. |
| Demonstration scenarios | Requires a running gateway and keys | `eval/demo_scenarios.py` runs 11 checks. |

## 3. Results

Exact F1 is micro-averaged, matching both span and type. Leakage is the share of sensitive gold values that remain verbatim in the text forwarded to the provider. The denominator is fixed to the sensitive gold count.

| Dataset | Status | Exact F1 | Sensitive leakage | Source file |
|---|---|---|---|---|
| `synthetic_v1` | Development, tuned on | 0.9375 (P 0.9184, R 0.9574; 705 gold spans, 735 predicted) | Not summarised here | `synthetic_v1_reproduced_rev4_2026-12-22.json` |
| `heldout_v1` | Diagnostic, withheld | 0.8370 (P 0.8144, R 0.8610) | 27 of 468 (5.8%) | `heldout_v1_phase6_postchange_diagnostic_2026-12-22.json` |
| `heldout_v2` | Diagnostic, withheld | 0.8822 (P 0.8564, R 0.9096) | 15 of 458 (3.3%) | `heldout_v2_phase6_postchange_diagnostic_2026-12-22.json` |
| `fresh_v3` | Single diagnostic run, withheld | 0.8787 (P 0.8850, R 0.8724) | 49 of 993 (4.9%) | `fresh_v3_phase6_postchange_diagnostic_2026-12-22.json` |
| `challenge_v1` | Frozen, defective card values, not independent | 0.7045 (P 0.7352, R 0.6762) | 154 of 735 (21.0%) | `challenge_v1_phase6_2026-12-22.json` |
| `challenge_v1_1` | Frozen, not independent | **0.7226** (P 0.7428, R 0.7034) | **134 of 735 (18.2%)** | `challenge_v1_1_phase6_2026-12-22.json` |

Heldout and fresh leakage percentages were computed from the stored counts. Each file also records the stored leak rate.

Earlier results are kept beside these in `docs/results/`, including `pre_phase6_baseline` and `recomputed_pre_phase6` files. They show the detector before the Phase 6 changes. The undated file `heldout_v1_postchange_diagnostic.json` contains pre-change values despite its name. It is kept unchanged and is not cited.

### Latency

Detector latency was measured as one analyze call per document, after a warm-up pass, on 270 challenge documents on one development machine: p50 3.57 ms, p95 7.36 ms, mean 4.15 ms. This excludes the provider call and the rest of the gateway path. Results on other hardware will differ.

### Benign documents

On the 60 negative documents in `challenge_v1_1`, 0 were blocked. 22 of them contained at least one detection (ORGANIZATION or PERSON). Those were masked or forwarded unchanged according to policy, not blocked.

## 4. Known weak spots (from the stored per-type results)

- **Dates of birth** on `challenge_v1_1`: recall 0.48, and 31.9% of DATE_OF_BIRTH values leaked.
- **Credit cards** on `challenge_v1` (earlier defective set): recall 0.44. On `challenge_v1_1`, the corrected cards had recall 1.00.
- **Names and locations in provider replies** are not yet checked. This is tracked as T-45.
- **Phone numbers** that fail format validation are not detected. This is tracked as T-73.

## 5. Targets not met

The design targets were exact F1 of at least 0.90, sensitive leakage below 2%, and phone recall of at least 98%. None of the measured results meets all three. They are reported as measured, and no result was tuned against a frozen or withheld set to reach them.

# Benchmark reproducibility

Date: 2026-12-22. All datasets are synthetic. Scores are for the synthetic datasets in this repository and are not real-world accuracy.

## Reproduce a result

From the repository root, with the project venv active:

```bash
.venv/bin/python eval/reproduce.py --benchmark synthetic_v1 --out docs/results/<name>.json
.venv/bin/python eval/reproduce.py --benchmark synthetic_v1 --allow-list empty --out docs/results/<name>.json
```

`eval/reproduce.py` checks, before it runs, the SHA-256 of the dataset, of `policy/policy.yaml` and of the detector source (`gds/*.py`). If any hash differs from `eval/benchmark_manifest.json`, it stops and reports the mismatch. Each output record stores the hashes, the Python and package versions, the command, and the metrics.

Inputs are pinned in the **current** manifest, `eval/benchmark_manifest.json` (revision 2). Revision 1 is kept unchanged as `eval/benchmark_manifest_rev1.json`. See "Manifest revisions" below.

| Input | Value (revision 2) |
|---|---|
| Code (`gds/*.py`) SHA-256 | `c55eb7f6df63bffb6e8aaf5596e01ba9538e031199d859152fd09b357d6e0fe2` |
| Policy `policy/policy.yaml` SHA-256 | `f139f014a73444af4c626cfc4f4f4ab8f2094100b5f3eb17c3c45beebb54b5d2` |
| synthetic_v1 dataset SHA-256 | `5017bdb18be4e10aa00b38e528fa0b37a9029a57b83f5e0da2172a48a876d5e8` |
| Python | 3.12.13 |
| Key packages | presidio-analyzer 2.2.366, presidio-anonymizer 2.2.366, spacy 3.8.21, en/de/fr_core_news/en_core_web `md` 3.8.0, pydantic 2.14.4, fastapi 0.168.4, pytest 9.2.0 (full list in each output record) |

The code hash for the Phase 3.1 and early Phase 5 results does not describe the current code. The reason is recorded under "Manifest revisions".

## Manifest revisions

| Revision | File | Code SHA-256 (`gds/*.py`) | Status |
|---|---|---|---|
| 1 | `eval/benchmark_manifest_rev1.json` (byte-identical to the original, SHA-256 `fe46079c…78ad`) | `606269932d0baeaf9a78271f61938e127279d54b2ff108de05e35eac8fe2e84a` | Historical. Retained, not edited. Its code hash predates the Phase 5 card recogniser and owner-only evidence export, so it no longer verifies. |
| 2 | `eval/benchmark_manifest.json` | `c55eb7f6df63bffb6e8aaf5596e01ba9538e031199d859152fd09b357d6e0fe2` | **Current.** Pins the detector and gateway code as it is now. |

Verification of revision 2:

- `eval/reproduce.py --benchmark synthetic_v1` ran against revision 2 with exit 0 and wrote `docs/results/synthetic_v1_reproduced_rev2_2026-12-22.json`. Exact P 0.9042, R 0.9376, F1 0.9206 (gold 705, predicted 731, true positives 661). This matches the earlier reproduced record.
- Mismatch detection was tested on a scratch copy of `eval/`, `gds/` and `policy/`, not on the working tree. An unmodified copy exited 0. A one-line change to `gds/normalise.py` exited 2 with `code_sha256` named. One added byte in `synthetic_v1.jsonl` exited 2 with `dataset_sha256` named. An appended line in `policy/policy.yaml` exited 2 with `policy_sha256` named. The tool refuses to run on any change, and it writes no result file when it refuses.
- Revision 2 also records the dependency versions and the evaluation command. Each output record repeats them.

Limits of revision 2: it covers `synthetic_v1` only. It does not pin the fresh_v3 or held-out runs, which were produced by `eval/run_heldout.py` and are recorded in their own result files with their hashes.

## synthetic_v1: historical and reproduced figures

Dataset: `eval/datasets/synthetic_v1.jsonl`, 210 documents, 705 gold spans. Development set, tuned on. Exact micro (span and type match).

| Record | Precision | Recall | F1 | Predicted spans | Allow list | Status |
|---|---|---|---|---|---|---|
| Phase 3.1 historical record (the development record (not in this release)) | 0.887 | 0.938 | **0.912** | not recorded | not recorded | Preserved. See below. |
| Reproduced, empty allow list | 0.8872 | 0.9376 | **0.9117** | 745 | empty (0 entries) | `docs/results/synthetic_v1_reproduced_allowlist_empty_2026-12-22.json` |
| Reproduced, enforced policy | 0.9042 | 0.9376 | **0.9206** | 731 | policy (3 entries) | `docs/results/synthetic_v1_reproduced_policy_2026-12-22.json` |
| Reproduced, enforced policy, manifest revision 2 (current code) | 0.9042 | 0.9376 | **0.9206** | 731 | policy (3 entries) | `docs/results/synthetic_v1_reproduced_rev2_2026-12-22.json` |

Both reproduced figures were produced by the same code and dataset. The only difference is the allow list passed to the evaluator.

## Why 0.912 and 0.9206 differ

The policy's `allow_list` contains three entries: `IBAN`, `Bonjour`, `Hallo`. The gateway removes any detection whose value matches an entry before it decides, masks or forwards the text (`gds/detection.py`). The evaluator does the same when it is given the allow list. Removing those 14 predicted spans lifts precision from 0.887 to 0.904, and recall is unchanged at 0.938.

The 0.912 figure reproduces exactly (P 0.8872, R 0.9376, F1 0.9117, 745 predicted) when the allow list is empty. Every held-out result in `docs/results/` was produced with the three-entry allow list (`allow_list_size: 3`), so the empty-allow-list configuration is not the one the project uses elsewhere.

**Status of the historical configuration: reproduced numerically, provenance unverified.** The command, the policy file and the code state used to produce the Phase 3.1 figure were not recorded at the time. The number matches the empty-allow-list run, but nothing in the repository shows that this was the run that was made. It is therefore labelled as a reproduced configuration with unverified provenance, not as an established fact about the historical run. The historical record is kept unchanged.

Time spent on the investigation: about 15 minutes, within the cap. The question "which configuration produced 0.912" is answered as far as the repository allows; the remaining uncertainty is recorded here.

## What to cite

- For the enforced policy, cite **0.9206** (P 0.904, R 0.938), with the dataset and policy hashes above.
- Cite **0.912** only as the historical Phase 3.1 record, and state that it corresponds to an empty allow list.
- Every figure is labelled synthetic and development-set.

## Limits of this reproduction

- The reproduction runs on one machine (Apple M1, macOS 26.6.2). Latency figures vary by machine; the accuracy figures do not depend on latency.
- spaCy model weights are not in the repository. Reproduction needs the same model versions installed locally (see `docs/license-inventory.md`).
- The code hash covers `gds/*.py` only. Tests, evaluation scripts and the policy file are covered by their own hashes.

---

## Phase 6 update (2026-12-22)

Everything below was read from the stored files in `docs/results/` on this date. Earlier sections above are unchanged.
Denominators are fixed, and every figure is labelled with its dataset.

### Manifest revisions (historical files kept)

| Revision | File | Code hash pinned (`gds/*.py`) | Status |
|---|---|---|---|
| 1 | `eval/benchmark_manifest_rev1.json` | (historical) | kept |
| 2 | `eval/benchmark_manifest_rev2.json` | `c55eb7f6…` | kept; no longer verifies, because the code changed |
| 3 | `eval/benchmark_manifest_rev3.json` | `fdcf38c8…` | kept; superseded by the chunked-body fix before publication |
| 4 | `eval/benchmark_manifest.json` | `79c5fe8b…` | **current**; policy `f139f014…`; `synthetic_v1` dataset `5017bdb1…`; dependency versions recorded in the manifest |

Reproduction (`eval/reproduce.py --benchmark synthetic_v1`) under revision 4 exits 0 and writes
`docs/results/synthetic_v1_reproduced_rev4_2026-12-22.json`: exact P 0.9184, R 0.9574, F1 0.9375 (705 gold, 735 predicted).

Hash mismatch detection was tested on a scratch copy against revision 3 (the working tree was not touched):
an unmodified copy exits 0; a changed `gds/normalise.py` exits 2 and names `code_sha256`; a changed dataset exits 2
and names `dataset_sha256`; a changed `policy/policy.yaml` exits 2 and names `policy_sha256`. Revision 4 repeats this
check in the final regression pass (see `docs/final-the development record (not in this release)).

### Before and after, comparable configurations

"Pre" = the code before the Phase 6 detection changes, run on the same dataset with the current policy file. "Post" =
the Phase 6 code. Both were run with the same tool. Files: `docs/results/*_pre_phase6*` and `*_phase6*`.

| Dataset | Status | Exact F1 pre → post | Leaked sensitive spans pre → post (fixed denominator) | Notes |
|---|---|---|---|---|
| `synthetic_v1` | development, tuned on | 0.9206 → 0.9375 | not recorded in this table | Historical 0.912 reproduces with an empty allow list (0.9117 recorded). Not an accuracy claim. |
| `fresh_v3` | diagnostic; gaps were known before the change | 0.8378 → 0.8787 | 78/993 (7.9%) → 49/993 (4.9%) | LOCATION false detections 8 → 10 on 20 negative documents. |
| `heldout_v1` | diagnostic | 0.8145 → 0.8370 | 31/468 (6.6%) → 27/468 (5.8%) | New IBAN false detections on negatives: 0 → 2. LOCATION false detections 14 → 12. |
| `heldout_v2` | diagnostic | 0.8822 → 0.8822 | 15/458 (3.3%) → 15/458 (3.3%) | Unchanged. |
| `challenge_v1` (cards defective, see below) | frozen, not independent | 0.5862 → 0.7045 | 227/735 (30.9%) → 154/735 (20.9%) | Benign block 0/60 before and after. |
| `challenge_v1_1` (corrected cards) | frozen, not independent | 0.6117 → 0.7226 | 209/735 (28.4%) → 134/735 (18.2%) | Benign block 0/60 before and after; benign documents with any detection 22 before and after. |

**Caveat on the held-out and fresh rows.** The Phase 6 changes were motivated partly by gaps already measured on these
sets. Their post-change figures are therefore diagnostic, not independent evaluations. They must not be used as
generalisation claims, and they must not be used to tune further.

### Challenge set: per-type and per-language results (`challenge_v1_1`, post change)

| Type | Gold | Recall (pre → post) | Leaked (pre → post) |
|---|---|---|---|
| CREDIT_CARD | 36 | 1.00 → 1.00 | 0 → 0 |
| EMAIL_ADDRESS | 105 | 1.00 → 1.00 | 0 → 0 |
| IBAN_CODE | 72 | 0.76 → 1.00 | 10 → 0 |
| DATE_OF_BIRTH | 69 | 0.23 → 0.48 | 39 → 22 |
| LOCATION | 138 | 0.02 → 0.59 | 69 → 21 |
| PERSON | 210 | 0.57 → 0.57 | 68 → 68 |
| PHONE_NUMBER | 105 | 0.67 → 0.67 | 23 → 23 |

Per language, leaked spans pre → post: de 64 → 36, en 107 → 73, fr 38 → 25 (of 245 gold spans each).
Forwarding: 233 → 234 documents forwarded, 37 → 36 blocked (270 documents: 210 with sensitive content and 60 benign).
Latency per document (270 documents, one analysis each after warm-up): p50 3.34 → 3.57 ms; p95 7.0 → 7.36 ms.

### Defect disclosure: `challenge_v1` card values

The v1.0 generator built each grouped card value from several separate random cards, so 20 of the 36 gold card values
were not Luhn-valid. The v1.0 result is kept as recorded and labelled with this defect. v1.1 (`eval/generate_challenge_v1.py --version 1.1`)
fixes it: 0 of 36 invalid. Use v1.1 for card recall. The v1.0 card recall (0.44) reflects the defect, not the detector.

### Ambiguous file (not used for any claim)

`docs/results/heldout_v1_postchange_diagnostic.json` (created 11:49, no date in its name) contains the **pre-change**
figures (exact F1 0.8145; leaked 31/468; policy `f139…`), although its name says post-change. The dated file
`heldout_v1_phase6_postchange_diagnostic_2026-12-22.json` (created 13:33) is the post-change record, and
`heldout_v1_recomputed_pre_phase6_2026-12-22.json` is the pre-change record. The undated file is kept unchanged for the record
and is not cited. Its provenance was not recovered.

### Targets (Phase 6 brief) against measured results

| Target | Result | Met? |
|---|---|---|
| Exact F1 ≥ 0.90 on the new frozen set | 0.7226 (`challenge_v1_1`) | No |
| Structured-identifier recall ≥ 98% | Cards 1.00, IBAN 1.00, email 1.00; **phone 0.67** | No (phone) |
| Leakage < 2% | 18.2% on `challenge_v1_1`; 3.3% on `heldout_v2` (diagnostic only) | No |
| p95 < 50 ms | 7.36 ms | Yes |
| No known bypass in high-risk scenarios | Known open: phone numbers failing validation (P1-1), names and places in replies (T-45), DOB without context words (P1-3) | No |

Targets were not adjusted to fit the results. All of these gaps are reported as measured.


## Release code difference (2026-12-22)

The published result files were produced by the development code, whose `code_sha256` is `79c5fe8b3f3f0993...`, the value pinned in `eval/benchmark_manifest.json` (revision 4).

The release copy changes three files under `gds/` (`app.py`, `demo.py`, and the static console script `static/app.js`, which the code hash does not include):

- `gds/app.py`: the evaluation run returns 409 `evaluation_dataset_withheld` when the withheld dataset or manifest is absent, and the runs listing reports `dataset_available`.
- `gds/demo.py`: the placeholder key-shaped literal in scenario DE-02 is replaced with a clearly synthetic, non-functional value (`sk-proj-EXAMPLE-NOT-A-REAL-KEY-0123456789`). The scenario expectation is unchanged.
- `gds/static/app.js`: the evaluation page explains the withheld state.

The release copy's code hash is `e4621ed4d61ce3ea...`. **Revision 4 does not reproduce against the release code.** No new manifest revision is written for the release, and no historical result is cited as reproduced from it. The differences in `app.py` and `demo.py` do not change detection, policy or masking logic. They are not a substitute for the reproduction check, which needs the withheld dataset.

## Revision 5 (2026-12-28, branch v2-hardening)

- `eval/benchmark_manifest.json` is now revision 5. It pins the `gds/*.py` hash of the v2-hardening branch (`087b4e01…`). Revision 4 is kept unchanged as `eval/benchmark_manifest_rev4.json`, and its pinned hash (`79c5fe8b…`) matches the Phase 6 development repository.
- Reproduction of `synthetic_v1` under revision 5 gives exact F1 0.9368 (precision 0.9171, recall 0.9574) with 736 predicted spans against 705 gold. Revision 4 recorded F1 0.9375 with 735 predicted spans. The difference is one extra LOCATION span on the German word "Schlüssel" (T-86). Stored result: `docs/results/synthetic_v1_reproduced_rev5_2026-12-28.json`.
- The dataset is not in this repository. Reproduction was run in a scratch copy with the development datasets from the development repository. Stored results were not overwritten.
- The final untouched sample is not part of any manifest revision. Its hash and overlap checks are in `docs/evidence/v3/models/acquisition_manifest_final.json`.

## Revision 11 (2026-12-29)

- `eval/benchmark_manifest.json` is now revision 11. Revision 10 is kept unchanged as `eval/benchmark_manifest_rev10.json`.
- Two changes under `gds/`: the language of a request with no `language` field is chosen with spaCy's stop-word lists, and the mock provider's exact echo is no longer redacted as new names, places or organisations. No policy file changed. `gds/detection.py` changed, so `detection_core_sha256` changed too.
- Reproduction of `synthetic_v1` gives exact F1 0.9368 under the standard profile and 0.9278 under the strict profile (`docs/results/synthetic_v1_reproduced_rev11_2026-12-29.json` and `..._rev11_strict_2026-12-29.json`). The same runs on the previous commit gave the same scores; only timings differed.
- The benchmark passes each document's language label, so it does not exercise the language choice. No stored metric covers it.
- The dataset is not in this repository. Reproduction was run in a scratch copy. Stored results were not overwritten.
- The container image recorded in the manifest predates this revision and has not been rebuilt.

## Revision 12 (2026-12-29)

- `eval/benchmark_manifest.json` is now revision 12. Revision 11 is kept unchanged as `eval/benchmark_manifest_rev11.json`.
- One change under `gds/`: demonstration mode serves the build scripts that `demo.html` names, because the demonstration page is now a React page. No detection, policy or masking code and no policy file changed, and `detection_core_sha256` is unchanged.
- Reproduction of `synthetic_v1` gives exact F1 0.9368 under the standard profile and 0.9278 under the strict profile (`docs/results/synthetic_v1_reproduced_rev12_2026-12-29.json` and `..._rev12_strict_2026-12-29.json`), the same scores as revision 11.
- The dataset is not in this repository. Reproduction was run in a scratch copy. Stored results were not overwritten.
- The container image recorded in the manifest predates this revision and has not been rebuilt.

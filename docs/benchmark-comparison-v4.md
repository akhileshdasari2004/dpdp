# Benchmark comparison, release v4

Status: prepared 2026-12-28 for the review of PR #2. Every number here is copied from a stored JSON record in this repository.
No number is estimated. Metrics are on synthetic and development data. They are not an accuracy claim for production
traffic, and they make no compliance claim.

## Datasets and their status

| Dataset | Documents | Source | Status | Used for |
|---|---|---|---|---|
| Development split (`openpii_dev`) | 600 | ai4privacy/pii-masking-openpii-1m, revision `ecfdc547f4a0955600cfe6ab98ba2a162207fcc0`, CC-BY-4.0 | tuned on | choosing thresholds and rules |
| Holdout v4 (`openpii_holdout_v4`) | 600 | same dataset, a separate window | used once to decide the frozen configuration; not untouched | the v4 release decision |
| Holdout v5 (`openpii_holdout_v5`) | 600 | same dataset, a separate window, seed 20300101 | measured once, reproduced once; used to choose the default profile | the default-profile decision in this release |
| Clean texts (`negatives.jsonl`) | 120 | generated from templates with a fixed seed (`eval/external/negatives.py`, seed 20270202); invented values; not drawn from the dataset | clean, no gold labels | false-positive measurement |

SHA-256 of each dataset file as recorded in the results (`dataset_sha256`):

- Development split: `0dd6f566a4e5a04a55088da086442f27aa15e4e78f3155b8ca930baae621724c`
- Holdout v4: `830ae8d967f7f394bb2f6db56ce6fb18b6fab8ecff3616184b6bb4d7ffc642b9`
- Holdout v5: `92de38affe5826ee523d927a08bc827c42e310c3c32c2af094987cc2c62d9ff7`

The holdout v5 window and its acquisition are described in `docs/holdout-v5-protocol.md` and
`docs/evidence/v5/acquisition_manifest_holdout_v5.json`. The dataset files are stored outside the repository.

**Disclosure.** The default profile was chosen after the v5 measurement, at the owner's instruction. v5 is therefore no longer
an independent check of that choice. It must not be used to tune rules or thresholds again. A new holdout is needed before
any further claim about the default.

## Results

### Holdout v5, measured once and reproduced

Exact micro scores; whole-value leakage on supported gold spans; detection time from the harness (p50 per document).

| System | Profile | P | R | F1 | Lenient F1 | Leakage | Complete miss | Partial only | Uncertain predictions | p50 ms | Peak RSS MB |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `gds` | standard | 0.5717 | 0.5528 | 0.5621 | 0.7146 | 32.56% | 22.59% (342) | 151 | 0 | 5.97 | 897 |
| `gds_strict` | strict (default) | 0.4637 | 0.5528 | 0.5044 | 0.6412 | 23.18% | 13.08% (198) | 153 | 341 | 5.94 | 1085 |
| `product_union` | ml, standard policy | 0.5555 | 0.6347 | 0.5925 | 0.7503 | 23.84% | 11.23% (170) | 191 | 0 | 28.67 | 1388 |
| `product_union_strict` | ml, strict policy | 0.4640 | 0.6347 | 0.5361 | 0.6789 | 14.46% | 1.78% (27) | 192 | 341 | 26.08 | 1422 |

Per-language whole-value leakage (German, English, French):

| System | de | en | fr |
|---|---|---|---|
| `gds` | 27.1% | 42.1% | 27.7% |
| `gds_strict` | 16.7% | 33.4% | 18.6% |
| `product_union` | 24.6% | 24.1% | 22.9% |
| `product_union_strict` | 14.1% | 15.5% | 13.8% |

Unsupported gold spans (not scored): 1,842. Covered by any overlapping prediction: standard 263, strict 461, ML standard 283, ML strict 478. Coverage by label is in each `docs/evidence/v5/*.json` file.

Reproduction on 2026-12-28 from the final code gave identical metric records for all four systems and for all four clean-text
runs. Only the timing fields differ. Records: `docs/evidence/v5/reproduction-2026-12-28/`.

### Clean texts (120 documents)

| System | Documents flagged | Documents blocked | Findings |
|---|---|---|---|
| `gds` (standard) | 11 (9.2%) | 0 | PERSON 2, LOCATION 6, PHONE_NUMBER 3 |
| `gds_strict` (strict) | 16 (13.3%) | 0 | UNVALIDATED_PHONE 5, PERSON 2, LOCATION 6, PHONE_NUMBER 3 |
| `product_union` | 11 (9.2%) | 0 | as standard |
| `product_union_strict` | 16 (13.3%) | 0 | as strict |

### Why strict gains leakage on the holdout

The strict profile's extra masks are `UNVALIDATED_NUMBER` (card-length digit runs that fail the Luhn check) and
`UNVALIDATED_PHONE` (phone-shaped numbers that fail validation). Under strict these are masked. Under standard they are not
detected.

Covering-span analysis (`eval/external/mask_width.py`, `docs/evidence/v5/mask-width/`):

| System | Supported gold spans | Covered by a containing prediction | Covered only by uncertain candidates | Uncertain predictions | Of those, exact boundary of a gold span |
|---|---|---|---|---|---|
| `gds` | 1,514 | 1,172 | 0 | 0 | 0 |
| `gds_strict` | 1,514 | 1,316 | 144 | 341 | 142 |
| `product_union_strict` | 1,514 | 1,487 | 143 | 341 | 142 |

The 144 spans covered only by uncertain candidates have gold types CREDIT_CARD (91), PHONE_NUMBER (52) and LOCATION (1). The
covering span has the same length as the gold span (median ratio 1.0). The benchmark's typed matching does not credit these
masks, because their label differs from the gold type. That is why exact true positives are 837 under both `gds` and
`gds_strict`, and 961 under both ML systems.

### Holdout v4 and development (for comparison)

| System | Holdout v4 P | Holdout v4 R | Holdout v4 F1 | Holdout v4 leakage | Development F1 (tuned on) | Development leakage (tuned on) |
|---|---|---|---|---|---|---|
| `gds` | 0.5286 | 0.5271 | 0.5278 | 32.2% | 0.5544 | 33.5% |
| `gds_strict` | 0.4489 | 0.5271 | 0.4849 | 21.4% | 0.5177 | 23.2% |
| `product_union` | 0.5165 | 0.6005 | 0.5554 | 24.6% | 0.5876 | 24.3% |
| `product_union_strict` | 0.4483 | 0.6005 | 0.5133 | 13.8% | 0.5517 | 14.0% |

Sources: `docs/evidence/v4/holdout/`, `docs/evidence/v4/dev/`. Holdout v4 is no longer untouched.

## Historical benchmark records (kept, not overwritten)

| Record | Location |
|---|---|
| Benchmark manifest revisions 1 to 7 | `eval/benchmark_manifest_rev1.json` to `rev7.json` (revision 7 is kept unchanged as `eval/benchmark_manifest_rev7.json`) |
| Current manifest (revision 8) | `eval/benchmark_manifest.json` |
| Synthetic reproduction records | `docs/results/` |
| Challenge, frozen | `docs/results/challenge_v1_*`, `docs/evidence/v2`, `docs/evidence/v3` |
| Detection v4 development and holdout | `docs/evidence/v4/dev/`, `docs/evidence/v4/holdout/` |
| Holdout v5 | `docs/evidence/v5/` and `docs/evidence/v5/reproduction-2026-12-28/` |
| Container checks | `docs/evidence/v4/container/` |

No stored record was overwritten in this release. The files added are new names.

## What these numbers do not show

- Production accuracy. The data is synthetic-style and drawn from one public dataset family.
- Performance on the 1,842 unsupported gold spans. Coverage of them is reported, not scored.
- The effect of masking on the usefulness of model replies. Masks are not measured for utility.
- Results on amd64 or Linux. All container checks ran on arm64 under Colima.
- A reviewer-harness result. No reviewer harness was found, so no result exists (see the release notes).

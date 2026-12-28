# Holdout v6 results (release candidate)

Measured on 2026-12-28 under `docs/holdout-v6-protocol.md`, which was written before the sample was drawn. Each configuration ran once. The result files are in `docs/evidence/v6/holdout_v6/`. Everything here is synthetic, from a public dataset, and is not a production accuracy claim.

## Sample and environment

- Sample: `openpii_holdout_v6.jsonl`, 600 documents (200 each in de, en, fr), 1,773 supported gold spans. SHA-256 `ae1a50aecba8ffc7b6e1975df9af6db8c2919fec6d247364103c358ffa37fcad`. Stored outside the repository, as for earlier samples.
- Zero shared document ids with dev, eval, final, holdout v4, holdout v5 and the discarded v4 rows. Zero byte-window overlap with any earlier window (checked by the acquisition code before anything was written).
- Clean texts: the 120 template texts used for v4 and v5 (not drawn from the dataset; disclosed in the protocol).
- Code: the release repository's `gds/` package (`PYTHONPATH` set and checked for each run). Detection core and policies unchanged since manifest revision 8.
- Model environment: Python 3.12.13, torch 2.16.0, transformers 4.57.6, spaCy 3.8.21, Presidio analyzer 2.2.366. Optional model `Davlan/distilbert-base-multilingual-cased-ner-hrl`, weights SHA-256 `c702d2d0…` (matches the manifest). torch and transformers are not in `requirements.lock.txt`; they are needed only for the ML profile (see `docs/optional-ml-model.md`).

## Pre-declared criteria

| ID | Criterion | Result |
|---|---|---|
| C1 | Default profile (`gds_strict`) whole-value leakage within 3 points of its v5 value (23.18%). | **Pass.** v6: 23.24%. Difference 0.06 points. |
| C2 | Enhanced profile (`product_union_strict`) leakage lower than the default's on v6. | **Pass.** v6: 13.65% against 23.24%. |
| C3 | No clean text blocked under any configuration (0 of 120). | **Pass.** 0 blocked for all four. |
| C4 | Zero shared document ids with every earlier file. | **Pass.** Zero for all six. |

## Results

| Configuration | Profile | Precision | Recall | F1 | Lenient F1 | Whole-value leakage | Missed spans | Clean texts flagged (of 120) | Clean texts blocked |
|---|---|---|---|---|---|---|---|---|---|
| `gds` | standard (compatibility) | 0.533 | 0.557 | 0.545 | 0.660 | 32.26% (572 of 1,773) | 572 | 11 | 0 |
| `gds_strict` | strict, **default** | 0.473 | 0.557 | 0.512 | 0.620 | 23.24% (412 of 1,773) | 412 | 16 | 0 |
| `product_union` | ML, standard policy | 0.526 | 0.644 | 0.579 | 0.707 | 22.67% (402 of 1,773) | 402 | 11 | 0 |
| `product_union_strict` | ML, strict policy (**enhanced**) | 0.475 | 0.644 | 0.547 | 0.667 | 13.65% (242 of 1,773) | 242 | 16 | 0 |

Leakage is the share of supported gold spans that no masking span covers. "Missed" is the same count as the leakage numerator. Exact precision, recall and F1 use the benchmark's typed matching. Lenient F1 uses an overlap threshold of 0.5.

Uncertain-candidate predictions (masked, never blocked): 234 under both strict configurations, 0 under the standard ones.

Per-language whole-value leakage:

| Configuration | de | en | fr |
|---|---|---|---|
| `gds` | 26.2% | 36.3% | 33.0% |
| `gds_strict` | 16.9% | 27.6% | 23.9% |
| `product_union` | 21.8% | 22.0% | 24.7% |
| `product_union_strict` | 12.5% | 13.2% | 15.6% |

## Comparison with v5 (stored results)

| Configuration | v5 leakage | v6 leakage | v5 F1 | v6 F1 |
|---|---|---|---|---|
| `gds` | 32.56% | 32.26% | 0.562 | 0.545 |
| `gds_strict` | 23.18% | 23.24% | 0.504 | 0.512 |
| `product_union` | 23.84% | 22.67% | 0.593 | 0.579 |
| `product_union_strict` | 14.46% | 13.65% | 0.536 | 0.547 |

The leakage values agree with v5 to within 1.2 points for every configuration (largest difference: `product_union`, 1.17 points). That supports the v5 finding on a second sample. The F1 values differ by up to 0.02. Different samples have different gold spans, so these are two independent estimates, not one repeated test.

## What this shows and does not show

- The strict profile cuts whole-value leakage by about 9 points on this sample (32.3% to 23.2%) and lowers exact precision by about 6 points. On v5, the mask-width analysis showed that the lower leakage comes mostly from uncertain card-length and phone-shaped masks. They are masked, not blocked, and the typed metrics do not credit them. That analysis has not been repeated on v6.
- The optional model with the strict policy has the lowest leakage (13.7%). Its precision is the same as the default's, and it needs torch and transformers.
- The clean-text false positives are the same as in v5: 11 under standard, 16 under strict, 0 blocked under any configuration. This is one clean set of 120 texts, which is small.
- Latency and memory on this run were higher than on v5 (for example the default's p50 was 7.3 ms against 5.9 ms on v5, and the ML profiles' p50 was 31 to 33 ms against 26 to 29 ms). These are indicative only; the runs did not share a controlled machine state. The `model_load_seconds` field in these files is not reliable and is not reported.

## Not measured here

- Reviewer harness: not available (see the release notes).
- Synthetic development dataset `synthetic_v1`: withheld from this tree; not reproduced here.
- Reply scanning on provider output: not measured. The benchmark measures input text only.
- Languages other than de, en and fr; and entity types outside the supported set (the unsupported gold spans are counted, not scored).
- Production traffic, amd64 or Linux.

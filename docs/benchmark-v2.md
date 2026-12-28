# External benchmark, version 2

This document reports one external evaluation of the detector and a comparison with vanilla Microsoft Presidio, run on identical inputs. Every number here was produced by the scripts in `eval/external/` and is stored under `docs/evidence/v2/external/`.

## Status

- Evaluation split: run **once**, at commit `a12354f`, after the detector was frozen. The development split was used for tuning (see below). The evaluation split was not inspected per document during tuning.
- Targets from the project brief (exact F1 at least 0.90, leakage below 2%) are **not met**. They are reported as failed.
- This is synthetic data written by a third party. It does not measure real-world performance.

## Dataset

- Source: `ai4privacy/pii-masking-openpii-1m`, validation split, pinned to commit `ecfdc547f4a0955600cfe6ab98ba2a162207fcc0`.
- Licence: CC-BY-4.0, as stated on the dataset card. The Hugging Face metadata tag reads `other`. The card was used for the licence decision. Attribution: "Ai4Privacy / Ai Suisse SA".
- The card describes the text as synthetic. The dataset was not checked independently for real personal data.
- Raw text is not committed. Only the acquisition code, the manifest with hashes and the evaluation results are in the repository.
- Download was capped. The file is 920 MB. The script reads fixed byte windows of 4 MB at fixed offsets (`eval/external/openpii_acquire.py`). The file is sorted by language in large blocks, so windows were chosen by probing the offsets.
- Evaluation windows: German at 100 MB, English at 300 MB, French at 500 MB. Development windows: German at 120 MB, English at 260 MB, French at 470 MB. The windows do not overlap (overlap checked: 0 rows).
- Each window is trimmed at both ends to drop partial lines. Rows are filtered to English, German and French. The sample is 200 rows per language, drawn with seed `20270101`.
- Result: 600 evaluation documents and 600 development documents.
- Hashes: evaluation file `f0df417081ee28a5…`, development file `0dd6f566a4e5a04a…` (full SHA-256 in `docs/evidence/v2/external/acquisition_manifest.json`).

## Label mapping

Fixed before any run. Implemented in `eval/external/run_external.py`.

| Dataset label | Project entity |
|---|---|
| GIVENNAME and SURNAME (merged when only whitespace separates them) | PERSON |
| CITY, STREET | LOCATION |
| EMAIL | EMAIL_ADDRESS |
| TELEPHONENUM | PHONE_NUMBER |
| CREDITCARDNUMBER | CREDIT_CARD |

Every other label is **unsupported**: AGE, BUILDINGNUM, DATE, DRIVERLICENSENUM, GENDER, IDCARDNUM, PASSPORTNUM, SEX, SOCIALNUM, TAXNUM, TITLE, ZIPCODE. These spans are counted and listed in the results file. They are not scored as misses, and they are not claimed as detected. In the evaluation split there are **2,207 unsupported gold spans**. These are real exposures that the gateway forwards unless a rule elsewhere catches them. The leakage figures below exclude them, so they understate total exposure.

Both systems are restricted to the same five entity types, use the same thresholds as `policy/policy.yaml` (minimum score 0.5, phone 0.4), and run on the same raw `source_text` with the document language as the hint. The offsets in the dataset match the text in every case (0 mismatches).

## Systems

- **Ours:** `gds.detection.Detector` at commit `a12354f`, with the project recognizers, the normaliser and the policy thresholds.
- **Vanilla Presidio:** `presidio-analyzer` default recognizers for English, German and French, the same spaCy models, no project recognizers, no normalisation. Labelled in the results as the baseline.

## Metrics

- Exact: a predicted span matches a gold span only with the same type and identical offsets, one-to-one.
- Lenient: same type and intersection-over-union of at least 0.5, one-to-one (greedy).
- Macro F1 averages the exact F1 of the five types that have gold spans.
- Whole-value leakage: the share of supported gold spans that no single predicted span (of any type) fully covers. The denominator is every supported gold span, so it cannot shrink.
- No-overlap leakage: the share of gold spans that no predicted span overlaps at all.

These are detection-side measures. They are not the wire measurement described in the brief. Wire capture was run only on the five live cases in `docs/release-v2-validation.md`.

## Results on the evaluation split (600 documents, 1,742 supported gold spans)

| Measure | Ours | Vanilla Presidio |
|---|---:|---:|
| Exact micro precision | 0.533 | 0.540 |
| Exact micro recall | 0.546 | 0.520 |
| Exact micro F1 | **0.539** | 0.530 |
| Exact macro F1 | 0.518 | 0.474 |
| Lenient micro F1 (IoU at least 0.5) | 0.700 | 0.659 |
| Whole-value leakage (supported spans) | **33.0%** | 38.2% |
| No-overlap leakage | 22.0% | 27.9% |
| Median detection time per document | 12.2 ms | 9.8 ms |
| 95th percentile detection time | 30.2 ms | 23.5 ms |

Per type, exact F1 (ours / Presidio):

| Type | Gold | Ours | Presidio |
|---|---:|---:|---:|
| PERSON | 555 | **0.529** | 0.431 |
| LOCATION | 518 | 0.368 | **0.498** |
| PHONE_NUMBER | 233 | **0.515** | 0.379 |
| EMAIL_ADDRESS | 304 | 0.990 | 0.990 |
| CREDIT_CARD | 132 | **0.189** | 0.073 |

Per language, exact F1 (ours / Presidio): German 0.552 / 0.560; English 0.560 / 0.530; French 0.504 / 0.497.

Whole-value leakage by language (ours): German 29.6%, English 39.4%, French 29.1%.

### What the results show

- Location is the weakest type for us. Presidio's location F1 is higher. Part of our gap is boundary: our street patterns keep the house number, which the dataset labels separately as BUILDINGNUM. That choice is deliberate, because a masked street with an unmasked number still leaks an address. The lenient score removes most of the boundary effect, and on lenient micro-F1 we are ahead. We have not separated the boundary effect from the rest.
- Card detection is poor for both systems. Most card-shaped values in this sample fail the Luhn check, so they are not detected. We keep the check to avoid masking arbitrary digit strings. This is a measured trade-off, not a fix.
- Domestic phone numbers without a `+` prefix are missed. The new rules cover international form only.
- Person names with more than three words, and names with titles inside the span, are partly missed.
- Most Swiss and other rural place names are not in the gazetteer and have no context cue, so they are missed.

## Negative corpus (120 project-authored texts)

Dates, order and invoice numbers, reference IDs, technical prose and fictional company names. Generated from templates with seed `20270202` (`eval/external/negatives.py`). Not drawn from the dataset.

| System | Texts with any supported finding | Rate | Texts blocked by policy |
|---|---:|---:|---:|
| Ours | 11 | 9.2% | 0 |
| Vanilla Presidio | 27 | 22.5% | not applicable |

Caveat on timing: the first negative run was made before the detector was frozen, and the count was looked at once. The detector was not changed in response to it. Treat this as a development observation.

## Development split and tuning

The development split (600 documents, same sampling method, different windows) was used to choose the changes listed below. It is not an evaluation result.

| Stage | Exact micro F1 | Whole-value leakage |
|---|---:|---:|
| Published v1.0.0 code | 0.521 | 34.1% |
| After dash normalisation, digit-aware name spans, honorific stripping | 0.560 | 34.3% |
| After four-digit postcode and locality rule | 0.554 | 33.5% |

The four-digit postcode rule was kept because it lowered leakage at a small cost in F1. The trade-off is recorded in the results file.

## Date of birth

The external sample has no date-of-birth label, so date of birth cannot be scored on it. Date of birth was tested on a separate project-authored set of positives and negatives, in `tests/test_dob_location_v2.py`. It covers English, German, French, mixed-language, numeric, written and invalid-date cases. All of those tests pass. This is a unit-level check, not a rate.

## Limits of this benchmark

- The dataset is synthetic and written by a third party. It is not drawn from real traffic.
- Seven of the 19 dataset labels are scored, mapped onto five project types (GIVENNAME and SURNAME together form PERSON, CITY and STREET both form LOCATION). The other twelve labels are unsupported and excluded from scoring, but the gateway forwards them.
- Results are for one sample of 600 documents per split, with no confidence intervals. A 95% interval on exact micro F1 with about 1,700 spans is roughly ±0.02. Differences smaller than that should not be read as real.
- Presidio was run with its default recognizers and no tuning. A tuned Presidio could score higher. This is a baseline, not a best-effort competitor.
- Latency was measured for detection only, not for HTTP or provider time.

## Reproduce

```bash
cd <release-repo>
python eval/external/openpii_acquire.py <data-dir>
python eval/external/run_external.py <data-dir> gds eval <out>/eval_gds.json
python eval/external/run_external.py <data-dir> presidio eval <out>/eval_presidio.json
python eval/external/negatives.py <data-dir>/negatives.jsonl
python eval/external/run_negatives.py <data-dir>/negatives.jsonl gds <out>/neg_gds.json
python eval/external/run_negatives.py <data-dir>/negatives.jsonl presidio <out>/neg_presidio.json
```

The raw data stays in `<data-dir>`. The commit used for the evaluation is `a12354f`.

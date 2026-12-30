# Detection v4: frozen configuration and untouched holdout

Branch `detection-v4`. The configuration was frozen before the holdout was generated (`docs/frozen-configuration-v4.md`). The holdout was measured once per configuration, and nothing was changed after that.

## 1. Result

| | Default (`gds`) | Frozen (`product_union_strict`) |
|---|---|---|
| Whole-value leakage, supported spans (holdout) | 32.2% | **13.8%** |
| Complete miss (no overlap) | 23.8% | **2.6%** |
| Exact F1 (holdout) | 0.528 | 0.513 |
| Lenient F1 (holdout) | 0.672 | 0.658 |
| Benign documents flagged (120 clean texts) | 11 | 16 |
| Benign documents blocked | 0 | 0 |

The owner's blocker is 32.5% leakage. The frozen configuration measures 13.8% on the holdout. It is not zero, and I do not call the blocker resolved. The frozen configuration needs the optional model, whose training-data licence is unresolved (T-79). The default configuration is unchanged at 32.2%.

## 2. Selection and process

- Four configurations were compared on the development split (`openpii_dev`, 600 documents). The rule was written first: zero benign blocks, then lowest whole-value leakage. Only `product_union_strict` met it at the lowest leakage (14.0%).
- One fix was made after the first development run. Uncertain candidates were replacing validated phone detections, and phone recall fell from 0.58 to 0.31. Uncertain candidates now only fill positions where no other detection exists. The before-fix run is kept in `docs/evidence/v4/dev/` for reference.
- The first holdout draw used byte windows that fell in the wrong language blocks. It produced 200 German documents and was discarded unmeasured. The windows were corrected and the change was recorded in the protocol before any measurement.
- The earlier final sample (`openpii_final`, seed 20280101) was used once for the v2 measurement and is no longer untouched. Its results are kept as they were.

## 3. Holdout, all configurations (600 documents, 200 per language, zero overlap with dev, eval or final)

| Configuration | Exact P | Exact R | Exact F1 | Lenient F1 | Whole-value leakage | Complete miss | Partial only | Uncertain masks | Of which on a gold span | p50 / p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| `gds` | 0.5286 | 0.5271 | 0.5278 | 0.6716 | 32.2% | 434 | 153 | 0 | – | 8.4 / 23.6 |
| `gds_strict` | 0.4489 | 0.5271 | 0.4849 | 0.6169 | 21.4% | 236 | 154 | 323 | 322 | 8.2 / 22.5 |
| `product_union` | 0.5165 | 0.6005 | 0.5554 | 0.7114 | 24.6% | 245 | 203 | 0 | – | 34.9 / 71.3 |
| `product_union_strict` (frozen) | 0.4483 | 0.6005 | 0.5133 | 0.6576 | **13.8%** | 47 | 204 | 323 | 322 | 38.4 / 84.3 |

Latency is measured by the harness, which times detection only. The shipped path adds policy and gateway work on top.

Leakage by language, frozen configuration: de 14.5%, en 14.3%, fr 12.7%. Default: de 28.6%, en 41.5%, fr 28.5%.

## 4. Supported and unsupported coverage, reported separately

**Supported types (scored).** Recall by type, frozen configuration against default:

| Type | Default recall | Frozen recall |
|---|---|---|
| EMAIL_ADDRESS | 0.985 | 0.985 |
| PHONE_NUMBER | 0.571 | 0.571 |
| PERSON | 0.494 | 0.627 |
| LOCATION | 0.392 | 0.499 |
| CREDIT_CARD | 0.092 | 0.092 |

The frozen configuration does not raise the recall of CREDIT_CARD or PHONE_NUMBER by type. Card and phone values that fail validation are masked as `UNVALIDATED_NUMBER` and `UNVALIDATED_PHONE`. The leakage metric counts those as covered, so the value is masked. The type-level score does not count them.

**Unsupported labels (not scored for type).** 2,277 gold spans across 12 labels. The frozen configuration covers 508 of them (22%) with some masked span. Coverage varies widely by label: social number 74%, tax number 75%, zip code 38%, building number 35%, title 22%, date 0%, age 0%, passport 0%. The uncertain masks are not designed for these labels, and they cover them only where a digit run happens to fail validation.

## 5. Benign text

On the 120 clean texts, the default configuration flags 11 and the frozen configuration flags 16. Neither configuration blocks any text. The strict profile masks more benign text. That is the cost of the conservative handling. It is not a refusal of the request.

## 6. Precision of the uncertain masks

On the holdout, 322 of 323 uncertain masks overlap some gold span (supported or unsupported). This is high because the dataset is dense with personal identifiers. It does not tell us how the masks behave on ordinary business text. The clean-text result (16 of 120) is the only evidence for that, and it is small.

## 7. Limits

- The frozen configuration is one configuration, measured once on one holdout of 600 documents. The confidence intervals are not computed.
- The holdout is synthetic. It is drawn from a public dataset, and the labels are the dataset's labels.
- The optional model's licence (T-79) is unresolved, so the frozen configuration is not available for default deployment.
- Latency and memory were measured on one development machine. The `gds` and `product_union` rows were measured under different load, so compare them with care.

## 8. Not done in this round

- **Docker build and runtime verification.** No container runtime is installed. Installing one needs separate approval under the project rules, which was not given at the time of this report.
- **Reviewer harness.** I searched both repositories and the documents for a reviewer harness, a spec or files, and found none. The PRD, the commercial roadmap and the threat model mention reviewers only in general terms. I cannot execute a harness I cannot find. I need the files or their location.

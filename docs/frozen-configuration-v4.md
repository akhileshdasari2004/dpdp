# Frozen configuration v4 (selected on the development split)

> **Update, 2026-12-28.** The owner approved the strict profile as the default. The frozen configuration (strict policy with the optional model) is unchanged. The standard profile is kept as `GDS_PROFILE=standard`. See [detection-profiles.md](detection-profiles.md).

Written on 2026-12-28, before the v4 holdout was generated or measured. Changes to the configuration after this point are not allowed for the v4 holdout result.

## 1. Selection rule (declared before the holdout)

Among the four configurations below, select the one that:

1. blocks no benign document in the negative corpus (120 clean texts), and then
2. has the lowest whole-value leakage on the development split (`openpii_dev`, 600 documents).

The four configurations are the standard detector, the standard detector with strict handling, the union with the optional model, and the union with strict handling. All four are reported on the holdout, whichever is selected.

## 2. Development results

Development split, 600 documents, SHA-256 `0dd6f566…`. Stored in `docs/evidence/v4/dev/`.

| Configuration | Exact P | Exact R | Exact F1 | Lenient F1 | Whole-value leakage | Complete miss | Partial only | Uncertain masks | Benign docs flagged (of 120) | Benign blocks |
|---|---|---|---|---|---|---|---|---|---|---|
| `gds` (standard) | 0.5525 | 0.5563 | 0.5544 | 0.6602 | 33.5% | 473 | 165 | 0 | 11 | 0 |
| `gds_strict` | 0.4842 | 0.5563 | 0.5177 | 0.6166 | 23.2% | 274 | 168 | 270 | 16 | 0 |
| `product_union` | 0.5417 | 0.6420 | 0.5876 | 0.7084 | 24.3% | 237 | 226 | 0 | 11 | 0 |
| `product_union_strict` | 0.4838 | 0.6420 | 0.5517 | 0.6652 | **14.0%** | 38 | 229 | 270 | 16 | 0 |

Notes:

- "Uncertain masks" are `UNVALIDATED_NUMBER` and `UNVALIDATED_PHONE` predictions. They have no gold type of their own, so they lower precision in the exact figures. On this split, every uncertain mask overlaps a gold span of some label (supported or unsupported).
- `gds_strict_before_uncertain_yield_fix` (`docs/evidence/v4/dev/`) is the first run of the strict detector. In that run, an uncertain candidate scored 0.5 and replaced a validated phone detection scored 0.4, which cut phone recall from 0.58 to 0.31. The fix in section 3 stops that. The fix was made after seeing that run, on the development split. The holdout has not been used for it.

## 3. Frozen configuration

Selected by the rule: **`product_union_strict`**. It is the shipped detection path with:

- the production `Detector` with `strict_credentials=True` and `uncertain=True`;
- the optional NER union attached (`GDS_NER_MODEL_DIR`): `Davlan/distilbert-base-multilingual-cased-ner-hrl`, hub commit `d421f57d5b1d36b375408588669e9340f9b11a89`, `model.safetensors` SHA-256 `c702d2d069b66236f57552155c90b50b0b89a7762190b423ded3910ef953ac29`, licence AFL-3.0 with the training-data risk recorded as T-79;
- the policy `policy/policy-strict.yaml`, SHA-256 `1dc666b8785bf15d…` (full value in `eval/benchmark_manifest.json` revision 6);
- the detector source, `gds/*.py` SHA-256 `a4f469f7b3771f92…` (pinned in manifest revision 6).

Standard profile unchanged. The default policy and default detector do not change: the same development numbers were reproduced before the strict changes (`gds`: F1 0.5544, leakage 33.5%).

## 4. Holdout protocol

- New sample `openpii_holdout_v4`, drawn from the same dataset revision as the earlier samples.
- Seed `20290101`. Byte offsets chosen so that no window overlaps an earlier window: de 150,000,000; en 275,000,000; fr 490,000,000. Earlier windows: dev (120M, 260M, 470M), eval (100M, 300M, 500M), final (130M, 285M, 480M).

### Amendment before measurement (2026-12-28)

The first attempt used en 335,000,000 and fr 525,000,000. The dataset is stored in language blocks, and those two windows fell in other language blocks (es and hr). The sample came out as 200 German documents and no English or French. That file was moved aside as `discarded_openpii_holdout_v4_offsets_335M_525M.jsonl`. It was never evaluated and no label in it was read. The offsets were replaced by en 275,000,000 and fr 490,000,000, which sit in the English and French blocks and overlap no earlier window. The seed, the rest of the protocol and the frozen configuration are unchanged.
- The sample must have zero document overlap with the development, evaluation and earlier final samples, and it is recorded in an acquisition manifest with its SHA-256.
- Each configuration is run once on the holdout. Nothing is changed after that run. Results are reported whatever they show.
- The negative corpus is reused for the benign check, as in section 2.

## 5. What this record does not claim

- The configuration was chosen on development data. The holdout is the only independent measurement.
- The optional model's licence question (T-79) is unresolved. The frozen configuration does not make it acceptable.
- The uncertain masks lower leakage by masking more text. Their precision is measured on the holdout and reported.

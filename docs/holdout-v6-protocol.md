# Holdout v6 protocol (untouched external holdout for the release candidate)

Written on 2026-12-28, before the v6 sample was generated or measured. It fixes the sample, the configurations, the pass criteria and the reporting rule. Changes after this point are not allowed for the v6 result.

## Purpose

v6 tests the default and the enhanced profiles on a sample that no decision has used. It does not select a configuration. The default profile was chosen after v5 was measured (see `docs/benchmark-comparison-v4.md`), so v5 is no longer an independent check. v6 is the first sample drawn after that decision.

## Code under test

The detection core, the policies and the gateway are the code of manifest revision 8 (`eval/benchmark_manifest.json`). This release candidate does not change anything under `gds/` or `policy/`. Code hash `c8f9a3dc…`; detection-core hash `7f4a23e9…`.

## Sample

- File: `openpii_holdout_v6.jsonl` in `~/gds-eval-data/openpii-v1/`, outside the repository, as for the earlier samples.
- Source and dataset revision: `ai4privacy/pii-masking-openpii-1m`, revision `ecfdc547f4a0955600cfe6ab98ba2a162207fcc0`, the same as all earlier samples. Licence on the dataset card: CC-BY-4.0, attribution "Ai4Privacy / Ai Suisse SA".
- Seed `20310101`. It is not used by any earlier sample (dev `20270101`, clean texts `20270202`, final `20280101`, holdout v4 `20290101`, holdout v5 `20300101`). 200 documents per language (de, en, fr), 600 in total.
- Byte offsets, each a 4 MiB window: de `140,000,000`, en `240,000,000`, fr `445,000,000`.
- The offsets were chosen by probing the language field alone, every 20 MB across the file. The probe read no labels and no source text. The probe showed these blocks: German about 100M to 175M, English about 200M to 315M, French about 430M to 520M. The three offsets sit inside those blocks.
- Each window must contain at least 200 rows in its own language. The acquisition code stops if it does not. The manifest records the per-window counts.

### Windows used before v6 (none may overlap)

| Sample | de | en | fr |
|---|---|---|---|
| dev | 120M | 260M | 470M |
| eval | 100M | 300M | 500M |
| final | 130M | 285M | 480M |
| holdout v4 | 150M | 275M | 490M |
| holdout v5 | 158M | 309M | 507M |
| discarded v4 attempt (rows were read, none used) | 150M | 335M | 525M |

v6 windows lie between these: de 140M is between 134.2M and 150M; en 240M is below 260M; fr 445M is below 470M.

### Overlap rule

The overlap check counts shared document ids with every earlier file: dev, eval, final, holdout v4, holdout v5, and the discarded v4 rows. It must be zero for each. The acquisition code writes the counts to the v6 manifest and stops if any is not zero.

## Configurations

1. `gds`: standard policy, no model. The standard profile, kept as an explicit compatibility option.
2. `gds_strict`: strict policy, no model. **The default profile** (no torch needed).
3. `product_union`: standard policy with the optional model. The ML profile with the standard policy. Needs torch and transformers.
4. `product_union_strict`: strict policy with the optional model. **The enhanced (ML) profile**, which is the frozen configuration. Needs torch and transformers.

Each configuration runs once on the v6 sample, and results are saved as new files. The clean-text set is the 120 template texts from `eval/external/negatives.py`. They are the same texts used for v4 and v5, so they have been run three times before. They are not drawn from the dataset, and this is disclosed.

## Pass criteria (declared before measurement)

| ID | Criterion | Basis |
|---|---|---|
| C1 | Default profile (`gds_strict`) whole-value leakage on v6 is within 3 points of its v5 value (23.2%). | Checks that the default's leakage holds on a new sample. |
| C2 | Enhanced profile (`product_union_strict`) whole-value leakage on v6 is lower than the default profile's on v6. | Checks that the model still adds coverage on a new sample. |
| C3 | No clean text is blocked under any of the four configurations (0 of 120). | The non-weakening rule for blocks. |
| C4 | Zero shared document ids with every earlier file. | Checks that the sample is untouched. |

## Reporting rule

All four configurations are reported with every measured metric, whatever the result. No configuration is chosen, changed or retuned on the basis of v6. If a criterion fails, the release notes say so and do not explain it away. Precision and recall are reported with the same definitions as v4 and v5.

## Disclosure

- The clean-text set is not new (see above).
- v6 comes from the same validation split of the same dataset as v4 and v5. It is untouched by any decision, but it is not independent of the dataset's style, and it is synthetic data.
- The language-field probe and the byte offsets are chosen by a person. That is a choice, and it is disclosed here.

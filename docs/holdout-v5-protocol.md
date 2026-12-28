# Holdout v5 protocol (final external benchmark, manifest revision 7)

> **Update, 2026-12-28.** The default profile changed after this measurement. Where this protocol says "the default profile", it means the standard profile as it was then. The v5 results were used to choose the new default, so v5 is no longer an independent check. See [benchmark-comparison-v4.md](benchmark-comparison-v4.md).

Written on 2026-12-28, before the v5 sample was generated or measured. It fixes the sample, the configurations and the pass criteria. Changes after this point are not allowed for the v5 result.

## Purpose

v5 is a replication and a final check on the final code. It does not select a configuration: the frozen configuration was chosen in `docs/frozen-configuration-v4.md` and is not changed. v5 tests whether the v4 numbers hold on a sample that no decision has used.

## Code under test

Manifest revision 7 (`eval/benchmark_manifest.json`). Full-code hash `875dc36b…`; detection-core hash `7f4a23e9…`, identical to revision 6. The only code change since revision 6 is demo routing in `gds/app.py`. Detection, policy and gateway behaviour are unchanged.

## Sample

- File: `openpii_holdout_v5.jsonl` in `/Users/akhildasari/gds-eval-data/openpii-v1/` (outside the repository, as before).
- Dataset revision `ecfdc547f4a0955600cfe6ab98ba2a162207fcc0`, the same as the earlier samples.
- Seed `20300101`. 200 documents per language (de, en, fr), 600 in total.
- Byte offsets, each a 4 MiB window: de `158,000,000`, en `309,000,000`, fr `507,000,000`.
- Each window was checked by its language field alone before this protocol was written. The probe read no labels. These offsets sit inside the German, English and French blocks: each window holds about 1,600 rows in its own language and none in another. No window overlaps any earlier window (dev, eval, final, holdout v4).

Disclosure: the first candidate offsets (de 170M, en 315M, fr 515M) were probed by language field only and rejected, because they fell in the Greek, Spanish and Croatian blocks. No holdout was generated from them.

- The overlap check must show zero shared documents with dev, eval, final and holdout v4.

## Configurations (unchanged from v4)

1. `gds`: the default profile.
2. `gds_strict`: the strict profile without the optional model. Needs no torch.
3. `product_union`: the default profile with the optional model. Needs torch, not in the preferred stack.
4. `product_union_strict`: the frozen configuration. Needs torch.

Each is run once. Results are saved as new files and nothing is overwritten.

## Pass criteria (declared before measurement)

| ID | Criterion | Basis |
|---|---|---|
| C1 | `gds` whole-value leakage on v5 is within 3 points of its v4 value (32.2%). | Confirms the default leakage problem persists. |
| C2 | `gds_strict` whole-value leakage on v5 is at least 5 points below `gds` on v5. | Confirms the strict profile's gain without torch. |
| C3 | `product_union_strict` whole-value leakage on v5 is within 3 points of its v4 value (13.8%). | Confirms the frozen configuration. |
| C4 | No configuration blocks a benign text in the 120-text negative corpus, measured on the rev 7 code. | Benign-block rule. |
| C5 | The container route check passes 34 of 34 main checks and 6 of 6 demo checks on the rev 7 image. | Route validation. |
| C6 | The regression suite passes in the clean environment, and the tracked-file secret scan exits 0. | Release hygiene. |

A criterion that fails is reported as FAIL with its numbers. It is not reworded or re-measured.

## Not claimed

- No leakage target of zero. The owner's blocker was 32.5% leakage on the default profile. This protocol measures whether that figure is still about 32% on fresh data. It does not claim the blocker is resolved.
- No compliance claim of any kind.
- No claim beyond the synthetic, public dataset used.

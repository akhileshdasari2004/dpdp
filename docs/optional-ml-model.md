# Optional ML model (GDS_PROFILE=ml)

Status: experimental, off by default, not shipped, and not in the container image. Adoption is deferred by the owner for this release (decision of 2026-12-29, item L-7 in `docs/license-inventory.md`; see Adoption decision below). Threats T-79 and T-91 are in `docs/threat-model.md`. Until that decision, the ML profile is for local evaluation only.

## Adoption decision (owner, 2026-12-29)

The owner deferred adoption of this model for the current release. It stays experimental, off by default, not shipped and not in the image. Any future adoption needs all of the following, recorded before the default or the image changes:

1. A written review of the training-data terms of `Davlan/distilbert-base-multilingual-cased-ner-hrl` (threat T-79), with the outcome recorded as L-7 in `docs/license-inventory.md`.
2. A decision on whether the weights or the packages are distributed. The release image contains neither.
3. A new, untouched evaluation sample. Holdout v6 has already been used to judge this configuration, so it cannot be the basis for adoption.
4. A timeout on model inference, with a test. None is set today (`gds/ner_model.py`).
5. Pinned, hashed installs for the optional packages (`torch` 2.16.0 and `transformers` 4.57.6 are in no lock file today) and the model revision (the hub commit recorded in `eval/benchmark_manifest.json`).
6. Latency and memory measured on the deployment target, saved as evidence in the same way as the holdout runs.

## What it adds

A token-classification model finds person and location names. Its spans are added only where no structured detection already covers the text, and the strict policy applies to the result. It cannot remove or weaken a structured detection. Measured effect on holdout v6 (`docs/holdout-v6-results.md`): whole-value leakage 13.65% with the model and the strict policy, against 23.24% for the default profile. Exact precision is 0.475 against 0.473. The model adds no clean-text blocks.

## Installation (operator steps)

The project does not download the model or install these packages for you. None of the steps below was run as part of the release image.

1. Install the pinned optional packages. These are not in `requirements.lock.txt`, and the release image does not contain them.

   ```bash
   pip install -r requirements-optional-ner.txt
   ```

   The file pins `torch==2.16.0` and `transformers==4.57.6`, the versions used for the measurements. On disk in the measurement environment, torch is 591 MB and transformers is 112 MB. Check free disk space before you install.

2. Fetch the model at the pinned commit with a Hugging Face client that accepts a revision. This is `Davlan/distilbert-base-multilingual-cased-ner-hrl` at commit `d421f57d5b1d36b375408588669e9340f9b11a89`.

3. Check the weights. The SHA-256 of `model.safetensors` must be `c702d2d069b66236f57552155c90b50b0b89a7762190b423ded3910ef953ac29`.

   ```bash
   shasum -a 256 /path/to/model/model.safetensors
   ```

4. Make sure the directory is complete. The loader reads files only from disk (`local_files_only=True`), so it needs `config.json`, `model.safetensors`, `vocab.txt`, `tokenizer_config.json` and `special_tokens_map.json`. The measured copy holds 515 MB.

5. Decide on the licence yourself (see below). The project cannot accept it for you.

6. Start the gateway with the profile and the directory:

   ```bash
   export GDS_PROFILE=ml
   export GDS_NER_MODEL_DIR=/path/to/model
   python -m gds
   ```

The release container image does not run this profile. It contains no torch, no transformers and no model. A container that runs `ml` would need a derived image with the pinned packages and a read-only mount of the model. That image was not built or tested for this release.

## Resource requirements (measured)

Measured in the evaluation harness on an arm64 Mac, CPU only (`device=-1`), no GPU. Each figure comes from a single run on 600 documents, so treat them as indicative, not as benchmarks.

| | Without the model (standard or strict) | With the model |
|---|---|---|
| Peak resident memory of the harness process, v5 and v6 | 0.9 to 1.2 GB | 1.2 to 1.4 GB |
| Median time per document (p50), v5 and v6 | 6 to 7 ms | 26 to 33 ms |

The memory figures are for the whole harness process, not the gateway alone, and the model's own share was not isolated. Model load time is not reported: the `model_load_seconds` field in the result files is not reliable in this run.

Sources: `docs/evidence/v5/` and `docs/evidence/v6/holdout_v6/`.

## Licence

The model page lists the licence as AFL-3.0 (confirmed on 2026-12-28 at the pinned commit). The model card lists no training datasets, so the terms of the training data cannot be checked from the card. Threat T-79 records the risk that the data carries research-only terms. The full entry, with the licences still to be recorded for torch and transformers, is in `docs/license-inventory.md` section 6 (open items L-7 and L-8).

Adopting the model is an owner decision. Until it is made, the model should not be offered to anyone else.

## Failure behaviour

The rule is that a configured model never fails silently. The gateway either refuses to start or refuses the request. It never falls back to a weaker profile.

| Situation | Behaviour | Evidence |
|---|---|---|
| `GDS_PROFILE=ml` and no `GDS_NER_MODEL_DIR` | Start-up refused, exit status 1 | `docs/evidence/v6/container/startup-refusals-rc1.txt`; `tests/test_profiles.py` |
| `GDS_NER_MODEL_DIR` set with the standard or strict profile | Start-up refused, exit status 1. The model is never loaded for those profiles. | same |
| `GDS_PROFILE=ml`, packages not installed | Start-up refused with `optional NER packages are not installed` | `startup-refusals-rc1.txt` (the image has no torch) |
| `GDS_PROFILE=ml`, directory missing or unreadable | Start-up refused with `optional NER model could not be loaded`. The message never includes document text. | `startup-refusals-rc1.txt`; `gds/ner_model.py` |
| `GDS_PROFILE=ml`, model fails while a request runs | The request is refused with 503 `detection_unavailable`. Nothing is forwarded. The audit row records the code. | `gds/gateway.py` (the 503 path); `tests/test_profiles.py` (a stub that fails on each call) |
| Model returns no spans for a document | No extra spans are added. Structured detection stands. | `gds/ner_model.py` |

Known gaps in this behaviour:

- No timeout is set on model inference in `gds/ner_model.py`. A model call that hangs would hold the request. This was not tested.
- Only CPU was used. GPU behaviour was not tested.
- The container path with the model was not built or run for this release.

## Not verified

- A hung model under load (see above).
- Accuracy on text outside English, German and French, or on document types other than those in the benchmark.
- amd64 and Linux.
- The model's behaviour across different torch or transformers versions. Only the pinned versions were used.

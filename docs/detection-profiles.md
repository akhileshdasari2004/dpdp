# Detection profiles

Status: prepared for the review of PR #2 on 2026-12-28. Not approved for production or pilot use. This document makes no
compliance or certification claim. It describes what the software does and what was measured.

## Summary

| Profile | Select with | Policy file | Optional model | Use it when |
|---|---|---|---|---|
| `strict` (default) | `GDS_PROFILE=strict`, or leave it unset | `policy/policy-strict.yaml` | not used | every new store, unless you have a reason not to |
| `standard` (compatibility) | `GDS_PROFILE=standard` | `policy/policy.yaml` | not used | you need the previous behaviour, for example to keep an existing deployment's results comparable |
| `ml` (optional) | `GDS_PROFILE=ml` and `GDS_NER_MODEL_DIR` | `policy/policy-strict.yaml` | required | you can supply torch, transformers and a local copy of the model, and you have resolved its licence (see below) |

The default changed from `standard` to `strict` in this release. The standard profile is kept as an explicit option and
is not deprecated. Its historical benchmark records are unchanged.

## What each profile does

**strict** uses `policy/policy-strict.yaml`. Compared with `standard`:

- The same things are blocked: credit card numbers, German tax identifiers, French NIR numbers and API-key-like strings.
  The strict policy never allows an entity that the standard policy blocks or masks. This is checked on the shipped files by
  `tests/test_policy_strict.py`.
- Low-entropy credential-shaped strings are blocked. The standard profile forwards them.
- Organisation names, SIREN, SIRET and BIC are masked. The standard profile allows them.
- Provider replies are scanned for names, places and organisations, and those are masked. The standard profile does not scan
  replies for those types. One exception: when the built-in mock provider's reply is exactly its label followed by the last
  user message as sent, names, places and organisations are not redacted, because the reply holds nothing new. Structured
  identifiers are still scanned. A real provider cannot qualify, whatever it returns: the gateway checks the provider's type.
- Card-length digit runs that fail the Luhn check, and phone-shaped numbers that fail validation, are masked as
  `UNVALIDATED_NUMBER` and `UNVALIDATED_PHONE`. The standard profile does not detect them. They are masked, never blocked.

**standard** uses `policy/policy.yaml`. It allows organisations and business identifiers, does not scan provider replies for
names, places and organisations, forwards low-entropy credential-shaped strings, and does not detect the uncertain number
candidates above. It still blocks credit card numbers, tax identifiers, NIR numbers and key-like strings.

**ml** is the strict profile with an optional second detector attached. The second detector is a multilingual
token-classification model (`Davlan/distilbert-base-multilingual-cased-ner-hrl`, hub commit `d421f57d5b1d36b375408588669e9340f9b11a89`).
It adds person and location spans only where no structured detection already covers the text. It needs `torch` and
`transformers`, which are outside the project's preferred stack, and it needs a local copy of the model. The model's
licence is AFL-3.0, and the terms that apply to its training data are unresolved (threat T-79). Nothing in this repository
downloads or ships the model.

## Selecting a profile

```bash
# default: strict, no optional model
export GDS_PROFILE=strict        # or leave GDS_PROFILE unset

# the compatibility option
export GDS_PROFILE=standard

# the optional model (requires torch, transformers and a local model copy)
export GDS_PROFILE=ml
export GDS_NER_MODEL_DIR=/path/to/local/model
```

Start-up is refused, with a message that names the problem and not the value, when:

- `GDS_PROFILE` is not `strict`, `standard` or `ml`;
- `GDS_PROFILE=ml` and `GDS_NER_MODEL_DIR` is not set;
- `GDS_NER_MODEL_DIR` is set and `GDS_PROFILE` is not `ml`. A configured model is never quietly ignored;
- the ML profile is selected and the detector has no model attached;
- the configured model cannot be loaded, including when its packages are missing.

## Unavailable optional models: what happens

No situation below leads to a silent downgrade to a weaker profile.

| Situation | Behaviour | Where it is checked |
|---|---|---|
| `GDS_PROFILE=ml`, no model directory | start-up refused | `tests/test_profiles.py`; container check (`docs/evidence/v4/container/`) |
| `GDS_PROFILE=ml`, model directory missing or its packages not installed | start-up refused | `tests/test_profiles.py`; container check (the image has no torch or transformers) |
| model directory set with `strict` or `standard` | start-up refused | `tests/test_profiles.py`; container check |
| unknown `GDS_PROFILE` | start-up refused | `tests/test_profiles.py`; container check |
| the model fails while a request is being analysed | that request is refused with `503 detection_unavailable`; nothing is forwarded | `tests/test_profiles.py` (a failing model stub; the provider is never called) |
| the model runs but misses a name | not detectable at run time; it appears as a recall difference in the benchmark below | the benchmark |

The container image contains no spaCy models, no torch and no transformers. It can run the strict and standard profiles only
when the models are mounted from outside the image, and it cannot start the ML profile at all.

## Existing deployments

- A store keeps the policy it was given. Upgrading does not change the policy in force for an existing database.
- `GDS_PROFILE` decides which policy file is used when a store is created. It does not overwrite a stored policy.
- At start-up, the gateway logs a warning when the stored policy differs from the selected profile. Look for it.
- To move an existing store to the strict policy, replace the stored policy. This creates a new policy version, and older
  versions are kept:

```bash
python3 -c 'import json; print(json.dumps({"yaml": open("policy/policy-strict.yaml", encoding="utf-8").read()}))' > body.json
curl -sS -X PUT http://127.0.0.1:8080/admin/policy \
  -H "Authorization: Bearer $GDS_ADMIN_API_KEY" -H "Content-Type: application/json" --data @body.json
```

## Measured trade-offs

Every number below comes from a stored run in this repository. The figures are on synthetic and development data, not
production traffic. "Whole-value leakage" is the share of supported gold spans whose whole value is not covered by one
predicted span (`eval/external/run_external.py`). Precision, recall and F1 are exact-type micro scores. Clean texts are 120 template-generated texts with invented values and no personal data (`eval/external/negatives.py`). Latency is detection time in the harness, not the gateway path.

**Primary measurement: holdout v5** (600 documents, 1,514 supported gold spans; measured once, reproduced once more on
2026-12-28; see [benchmark-comparison-v4.md](benchmark-comparison-v4.md)).

| Profile | Precision | Recall | F1 | Whole-value leakage | Clean texts flagged (of 120) | Clean texts blocked | Detection p50 |
|---|---|---|---|---|---|---|---|
| standard | 0.572 | 0.553 | 0.562 | **32.6%** | 11 (9.2%) | 0 | 6.0 ms |
| strict (default) | 0.464 | 0.553 | 0.504 | **23.2%** | 16 (13.3%) | 0 | 5.9 ms |
| ml, standard policy | 0.556 | 0.635 | 0.593 | 23.8% | 11 (9.2%) | 0 | 28.7 ms |
| ml with strict policy | 0.464 | 0.635 | 0.536 | **14.5%** | 16 (13.3%) | 0 | 26.1 ms |

Evidence: `docs/evidence/v5/` (first run), `docs/evidence/v5/reproduction-2026-12-28/` (reproduction, identical on every
metric except timing), `docs/evidence/v5/mask-width/` (analysis of where the strict gains come from).

### What the trade-off means

1. **Leakage falls by about 9 points under strict, and by about 18 points with the optional model.** The strict profile
   masks card-length and phone-shaped numbers that fail validation. On this holdout, 144 supported gold spans are covered
   only by those uncertain masks: 91 are card numbers and 52 are phone numbers, and the covering masks are the same length as the gold spans. The benchmark's exact and lenient matching compares labels, so these masks are not credited as true
   positives. Exact true positives are 837 under both standard and strict. The leakage metric does not compare labels, so it
   credits them.
2. **The gain is not an artefact of wide masks.** The leakage metric counts a span as covering if it contains the gold span,
   however wide it is. I checked: for the 144 spans covered only by uncertain masks, the covering span is the same length as
   the gold span (median ratio 1.0, 90th percentile 1.0). Across all covered spans under strict, 0.99% are more than twice the
   gold length (`docs/evidence/v5/mask-width/gds_strict.json`).
3. **Precision falls for a measurement reason and a real one.** Strict predicts 1,805 spans against 1,464 for standard. The 341 extra spans are all uncertain candidates. 142 of them have the exact boundary of a supported gold span but a different label. The other 199 are not exact matches for a supported span. All 341 overlap some labelled span of any type in the holdout, so none falls in text with no label. The exact precision figure therefore understates how much of this is correct masking. It also does not show that the masks are right about the type.
4. **The false-positive cost is on clean text, and it is small but real.** Under strict, 16 of 120 clean texts are flagged,
   against 11 under standard. The 5 extra are phone-shaped numbers that fail validation (`UNVALIDATED_PHONE`). No clean text is
   blocked under either profile. The same 16 documents are flagged in the v4 development record and in the v5 record.
5. **The optional model is the largest step, and it has costs.** It lowers leakage to 14.5% under the strict policy. It needs
   torch and transformers, takes about four times as long per document in the harness (p50 26 to 29 ms, against 6 ms), and its
   licence terms are unresolved (T-79). It is not part of the default.
6. **Latency under the default is unchanged.** The strict profile's detection p50 is 5.9 ms, against 6.0 ms for standard.

### Earlier measurements, for comparison

These were measured before the default changed. Holdout v4 was used once to decide the frozen configuration and is no longer
untouched. The development split was used for tuning.

| Profile | Holdout v4 leakage | Holdout v4 F1 | Development leakage (tuned on) | Development F1 (tuned on) |
|---|---|---|---|---|
| standard | 32.2% | 0.528 | 33.5% | 0.554 |
| strict (default) | 21.4% | 0.485 | 23.2% | 0.518 |
| ml, standard policy | 24.6% | 0.555 | 24.3% | 0.588 |
| ml with strict policy | 13.8% | 0.513 | 14.0% | 0.552 |

Sources: `docs/evidence/v4/holdout/` and `docs/evidence/v4/dev/`. The v4 clean-text counts are in
`docs/evidence/v4/dev/negatives-*.json` (11 standard, 16 strict, 11 ml standard, 16 ml strict).

### What is not measured

- Blocks on documents. The harness measures spans, not policy decisions, so the number of holdout documents the strict policy
  blocks was not recorded in v5. The policy blocks the same entity types under both profiles, by design.
- The effect of the strict profile's reply scanning on provider replies. The benchmark measures input text only. Replies from
  a real model, especially in German and French, can have ordinary words redacted as names or organisations.
- The choice of language for a request without a `language` field. The benchmark passes each document's language label.
- Masking of organisations and business identifiers on clean text. The 120 clean texts contain none of those findings.
- Unsupported entity types. 1,842 gold spans in the holdout have types the harness does not score. The frozen configuration covers 478 of them with some prediction (263 under standard). Coverage is reported, not scored, and leakage figures do not describe these spans.
- Languages other than the three in the corpus, and documents longer than the detector's processing limits.

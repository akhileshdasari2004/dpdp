# Release validation report (v2-hardening, 2026-12-28)

This report covers the detection work, the security work and the delivery checks for branch `v2-hardening`. The branch was merged into `main` as PR #1 (merge commit `678c6de`). The CI workflow ran on GitHub for that branch (run 52268539368), and both of its jobs passed. The Docker image has not been built.

Every number below comes from a stored file in `docs/evidence/v3/`, `docs/results/` or `docs/evidence/v2/`. Where a check was not run, the report says so.

## 1. Measured before and after comparison

### 1.1 What changed

- Placeholders now carry a per-request random part (`<TYPE_N_NONCE>`). Before, they were `<TYPE_N>`.
- The strict policy is never weaker than the standard policy. Before this round it was: it left card numbers, tax IDs, NIR and key-shaped strings at their default action.
- Strict credential blocking was added. Under the strict profile, a low-entropy key such as `sk_test_000…` is blocked. The standard profile is unchanged.
- An egress allowlist, framing checks and a per-key rate limit were added.
- An optional alternative NER model can be added to the production detector as a union. It is off by default.

### 1.2 Detection, untouched final sample (600 documents, SHA-256 `e89ddc28…`, overlap with the development and evaluation files: 0)

The selection rule was written down before this run: choose the setup with the lowest whole-value leakage among those with benign false positives no higher than the current detector and exact F1 at least the current detector's. It selects the hybrid union. The rule was applied to the development split only.

| Setup | Exact P | Exact R | Exact F1 | Lenient F1 | Whole-value leakage | Complete miss | Partial only | p50 / p95 ms | Peak RSS MB |
|---|---|---|---|---|---|---|---|---|---|
| Presidio, unmodified | 0.5177 | 0.5021 | 0.5098 | 0.6220 | 38.1% | 491 (30.1%) | 129 | 14.9 / 47.7 | 535 |
| Current GDS detector | 0.5534 | 0.5629 | 0.5581 | 0.6677 | 32.5% | 397 (24.4%) | 132 | 18.3 / 59.5 | 609 |
| NER model alone | 0.5685 | 0.3874 | 0.4608 | 0.5725 | 59.0% | 737 (45.2%) | 224 | 63.2 / 179.8 | 337 |
| Hybrid (replace) | 0.5689 | 0.6212 | 0.5939 | 0.7347 | 31.6% | 263 (16.1%) | 252 | 100.4 / 311.8 | 769 |
| Hybrid union (selected by the rule) | 0.5455 | 0.6476 | 0.5922 | 0.7151 | 23.6% | 201 (12.3%) | 183 | 53.7 / 127.6 | 719 |
| Shipped path, union on | 0.5455 | 0.6470 | 0.5920 | 0.7150 | 23.6% | 202 (12.4%) | 183 | 54.9 / 125.0 | 977 |

Notes:

- The shipped path row comes from `eval/external/run_external.py` with the `product_union` system, which uses the production `Detector` with the optional model attached. It differs from the hybrid union row by a small number of spans (no-overlap count 202 against 201). The digit and edge rule that the union applies to model spans was added after the harness run, which explains the difference. The two rows are not byte-identical.
- The development split gave the same ordering. Current detector: exact F1 0.5544 and whole-value leakage 33.5%. Hybrid union: exact F1 0.5873 and whole-value leakage 24.3%.
- Whole-value leakage is the share of supported gold spans not covered by one prediction. "Complete miss" is the part with no overlap at all. "Partial only" is the part a prediction covers in part. The first two columns of the leakage split add to the whole-value figure.

### 1.3 Blocking and benign text

| Measure | Default (model off) | Union (model on) |
|---|---|---|
| Untouched sample, documents blocked by policy | 19 of 600 (3.2%), all CREDIT_CARD | 19 of 600 (3.2%), all CREDIT_CARD |
| Untouched sample, p50 / p95 ms (detection, policy, decision) | 13.2 / 33.8 | 80.1 / 327.6 |
| Untouched sample, peak RSS MB | 649 | 890 |
| Clean texts (120), documents blocked | 0 | 0 |
| Clean texts, documents with any supported finding | 11 of 120 (9.2%) | 11 of 120 (9.2%) |

Presidio, unmodified, flags 27 of the 120 clean texts (22.5%). The NER model alone flags none. The hybrid flags 3 (2.5%).

### 1.4 Development set, for reference only

`openpii_dev` (600 documents) was used to choose the setup, so these numbers are not independent. Current detector: exact F1 0.5544, whole-value leakage 33.5%. Hybrid union: exact F1 0.5873, whole-value leakage 24.3%. Both are stored in `docs/evidence/v3/models/`.

### 1.5 Synthetic development benchmark under the new code

Manifest revision 5 pins the new `gds/` source. Reproduction of `synthetic_v1` gives exact F1 0.9368 (P 0.9171, R 0.9574). Revision 4 recorded 0.9375 (P 0.9184, R 0.9574). The difference is one extra LOCATION span on the German word "Schlüssel" (T-86). The record is `docs/results/synthetic_v1_reproduced_rev5_2026-12-28.json`.

### 1.6 Bottom line for the 33% blocker

The default configuration still leaves 32.5% of supported spans whole-value uncovered on the untouched sample. The blocker is not resolved in the default configuration. The optional union lowers it to 23.6%. It does not clear the blocker either. The union needs torch and transformers, which the preferred stack does not allow, and its training data has a licence question. Turning it on is the owner's decision.

## 2. Entity categories

### 2.1 Supported by the product (21 types)

Person, location, organization, email address, phone number, IP address, URL, credit card, IBAN, BIC, date of birth (numeric and written), German tax ID, French NIR, SIREN, SIRET, postcode, city, API-key-shaped strings (strict credentials), and the policy-level types listed in `policy/policy.yaml`.

### 2.2 Scored in the external comparison (5 gold labels)

PERSON, LOCATION, EMAIL_ADDRESS, PHONE_NUMBER, CREDIT_CARD. Counts: 1,629 gold spans.

### 2.3 Not scored in the external comparison (12 gold labels, 2,065 spans)

AGE, BUILDINGNUM, DATE, DRIVERLICENSENUM, GENDER, IDCARDNUM, PASSPORTNUM, SEX, SOCIALNUM, TAXNUM, TITLE, ZIPCODE. This comparison does not measure whether these were masked. Their exposure is unknown.

### 2.4 Known detection gaps

Names and places in provider replies (standard profile only). Phone numbers that fail validation (T-73). Domestic phone numbers without a `+`. Common German nouns flagged as names (for example `Referenz`), and the new `Schlüssel` span under the optional model (T-86). Card values that fail the Luhn check in the dataset (card recall is low, 15 of 113 gold cards on the untouched sample).

## 3. Independent benchmark results

- **Untouched final sample** (`openpii`, seed 20280101, 600 documents, no overlap with dev or eval): Section 1.2. Acquisition and overlap records: `docs/evidence/v3/models/acquisition_manifest_final.json`.
- **Negative corpus** (120 clean texts, written for this project, seed 20270202): Section 1.3.
- **Synthetic development benchmark**: Section 1.5. Development only; tuned on.
- **Frozen challenge and diagnostic sets** (`challenge_v1_1`, `heldout_v1`, `heldout_v2`, `fresh_v3`): not re-run this round. The stored results from Phase 6 are unchanged. These sets are not independent of me and must not be tuned against.

All datasets are synthetic. The source of the external dataset is `ai4privacy/pii-masking-openpii-1m` (revision `ecfdc547…`), listed as CC-BY-4.0 on its card, with attribution to Ai4Privacy and Ai Suisse SA. The dataset is not committed to the repository.

## 4. Real provider evidence

Model: `qwen2.5:1.5b` through Ollama on this machine (digest `65ec0654…`). Every request the model received went through an independent relay, which recorded the bytes.

### 4.1 Live check (`eval/live_egress_check.py`, `docs/evidence/v3/live-ollama-v3.json`)

| Case | Gateway | Requests reaching the model | Gold values in what the model received | Outcome |
|---|---|---|---|---|
| EN-01 (name, email, phone) | 200 | 1 | 0 of 3 | PASS |
| DE-01 (name, email) | 200 | 1 | 0 of 2 | PASS |
| FR-01 (name, email) | 200 | 1 | 0 of 2 | PASS |
| BLOCK-01 (test card number) | 422 | 0 | 0 of 1 | PASS |
| BENIGN-01 (no personal data) | 200 | 1, unchanged | 0 of 0 | PASS |

The model received, for example, `Customer <PERSON_1_bd7f2ddea143> (<EMAIL_ADDRESS_1_bd7f2ddea143>, <PHONE_NUMBER_1_bd7f2ddea143>) asks about a late invoice.` In the DE-01 and FR-01 replies the caller's own email came back restored. In EN-01 the model wrote the placeholder without its brackets, so it was not restored.

### 4.2 Industry demonstrations (`eval/demos_live.py`, `docs/evidence/v3/demos-live.json`)

| Scenario | Policy | Gateway | Model received | Notes |
|---|---|---|---|---|
| D1 customer support, English | standard | 200 | placeholders only | Model reply contained an unrestored `PERSON_1_…` token and an `[email]` label, not a value |
| D2 retail banking, German, card in prompt | standard | 422 `blocked_by_policy` | nothing | Blocked on CREDIT_CARD (a PERSON was also found and masked) |
| D3 HR screening, French, date of birth | standard | 200 | placeholders only | Date of birth masked as `<DATE_OF_BIRTH_1_…>` |
| D4 developer snippet with a test key | strict | 422 `blocked_by_policy` | nothing | Blocked on API_KEY_LIKE |
| D5 ticket that asks for an engineer's name | strict | 200 | placeholders only | Name in the reply redacted as `[REDACTED:PERSON]` |

Caveats: `qwen2.5:1.5b` is a small model. It sometimes drops the brackets around a placeholder, which means the token is not restored. It also invented a company name in one reply. Neither exposed a protected value, because the model never received one.

## 5. Security test results

Test suite on the clean environment: **329 passed, 6 skipped** (all six skips need the withheld `synthetic_v1` dataset, so they cannot run in this repository). The security-specific tests:

- `tests/test_security_v2.py` (21 tests): framing (duplicate and non-digit `Content-Length`, chunked, wrong media type, oversize), rate limiting (refusal after budget with no provider call, bounded and refilling limiter, raw key never stored), fault injection (detector failure gives 503 with no echo, provider exception gives 502 with no echo, provider timeout gives 504, invalid stored policy gives 503, reply card gives 502), no-leak checks across provider payloads, every audit table, logs and error bodies, and adversarial placeholder forms.
- `tests/test_policy_strict.py` (8 tests): the strict profile is never weaker than the standard profile on every entity, default action, threshold, allow list, reply-scan setting and credential setting. The strict profile blocks `sk_test_0000…`, which the standard profile does not.
- `tests/test_config.py`: allowlist behaviour (loopback allowed, listed host over https only, unlisted DNS names refused, userinfo refused, wildcards refused, the old private-range flag fails closed).
- `tests/test_ner_optional.py` (8 tests): the union rule, structured-span priority, the allow list, no identifier types added, fail-closed start-up when a configured model cannot load, and no path in error text. These run without torch.
- Load test (`eval/load_test.py`, in-process, earlier run): `docs/evidence/v2/load-test.json`. It was not re-run this round.

Limits of these tests: DNS rebinding is not tested and is not handled (T-83). The rate limiter is in memory (T-84). The framing tests cover the forms listed above, not every HTTP variant.

## 6. Deployment and CI evidence

| Check | Result | Evidence |
|---|---|---|
| Clean install from `requirements.lock.txt` in a new venv (uv, Python 3.12.13) with the three spaCy models | Installed. The three models load. | `clean-install.log` in the scratch folder |
| Full test suite in the clean venv | 329 passed, 6 skipped | `clean-tests.log` in the scratch folder |
| Dependency vulnerability audit (`pip-audit -r requirements.lock.txt`) | No known vulnerabilities in the locked packages. The three spaCy models were skipped: they are not on PyPI and cannot be audited this way. | `pip-audit.txt` in the scratch folder |
| Secret scan (`detect-secrets`, version 1.5.0) over every tracked text file | 114 entries in `.secrets.baseline`, all reviewed: test fixtures, SHA-256 hashes in evidence files, policy keywords. The three token-shaped entries in `tests/test_recognizers_phase31.py` are synthetic (`ghp_aaaa…`, the AWS documentation example key, `glpat-EXAMPLE…`). The scan exits 0 against the baseline. | `.secrets.baseline` (committed) |
| Secret scan with gitleaks or trufflehog | Not run. Neither is installed. | none |
| CI workflow (`.github/workflows/ci.yml`) on GitHub, PR #1, run 52268539368 | **Passed.** The `test` job (install, spaCy models, pytest, pip-audit) and the `credential-scan` job (detect-secrets against the baseline) both completed with success. | GitHub Actions run 52268539368 |
| Docker image build and runtime | **Not run.** No container runtime is installed, and the project rules require approval before installing one. | none |
| Reproduction under manifest revision 5 | Reproduced on `synthetic_v1` (F1 0.9368). Dataset is not in this repository, so the run used a scratch copy with the development datasets. | `docs/results/synthetic_v1_reproduced_rev5_2026-12-28.json` |
| Reviewer harness | **Not done.** The reviewer files were not found in the searches made in earlier rounds. | none |

The merge order: PR #1 was merged while the `test` job was still in progress, at the owner's request. The merge was pinned to head commit `bba0417`, the commit reviewed. The `test` job then finished with success.

Pending decisions for the owner: the licence and training-data question for the optional model (T-79); whether the strict credential block should become the default (D4); and the open items in `docs/publication-review.md`.

## 7. Remaining risks

Ranked by how much they matter for a release decision.

1. **Default leakage.** 32.5% of supported spans are not covered by one prediction on the untouched sample. This is the blocker and it is not resolved.
2. **Unscored entity types.** 2,065 gold spans (about 56% of all gold spans) have labels this comparison does not score. Their exposure is unknown.
3. **Names and places in replies (T-45, T-74).** Not redacted under the standard profile.
4. **Low-entropy keys under the standard profile (D4).** Forwarded. The strict profile blocks them.
5. **Optional model licence and dependency (T-79, T-80).** Training data terms are unresolved. The model adds torch and transformers, which the preferred stack does not allow.
6. **DNS rebinding (T-83).** The allowlist checks names, not resolved addresses.
7. **Per-process rate limiting (T-84).** A restart or a second worker resets the budget.
8. **Phone numbers (T-73).** Failing validation, missed.
9. **Small local model.** Drops placeholder brackets and invents text (T-87). Not a value leak, but it weakens the restored reply.
10. **Untested platforms.** The Docker image is unbuilt. CI ran once on GitHub, for PR #1, and passed. The release is otherwise tested on one machine.
11. **Dataset withholding.** The datasets are not in this repository, so an outside party cannot reproduce the numbers from the repository alone. Hashes and manifests are recorded.
12. **Non-independent sets.** `challenge_v1_1`, `heldout_v1`, `heldout_v2` and `synthetic_v1` were used for tuning or diagnosis. Only the untouched sample of this round is independent of the choices made.

## 8. Evidence-backed portfolio score

This is a checklist, not a percentage. Each criterion is scored against the evidence above.

| # | Criterion | Result | Evidence |
|---|---|---|---|
| 1 | Detection compared on an untouched sample with a rule written in advance | Met | Section 1.2 |
| 2 | Default configuration reduces leakage to an acceptable level | Not met (32.5%) | Section 1.2 |
| 3 | Security controls tested for isolation, strict profile, egress, framing and rate | Met | Section 5 |
| 4 | Real provider traffic captured and inspected | Met (small model, limits recorded) | Section 4 |
| 5 | Clean install reproduces the full test run | Met (329 passed, 6 skipped) | Section 6 |
| 6 | Dependency audit of the lock file | Partial (spaCy models not auditable) | Section 6 |
| 7 | Secret scan with a triaged baseline | Partial (detect-secrets only; no gitleaks) | Section 6 |
| 8 | CI executed on the hosting platform | Met (run 52268539368: both jobs passed) | Section 6 |
| 9 | Docker image built and run | Not met (no runtime) | Section 6 |
| 10 | Threat model, architecture and GDPR control mapping updated | Met | `docs/threat-model.md` (T-79 to T-88), `docs/architecture.md` section 11, `gds/control_map.yaml` (16 controls) |
| 11 | Development benchmark reproduced under the current code | Met, with a measured change (0.9375 to 0.9368) | Section 1.5 |
| 12 | Licence recorded for every model in use | Partial (optional model open; spaCy models as recorded) | `docs/license-inventory.md`, T-79 |

Result: **7 met, 3 partial, 2 not met**, out of 12.

Every claim above is limited to what was measured. This is not a certification, and it is not a statement that the software is compliant with the GDPR or with any other regulation. Review by a qualified person is needed before any external use.

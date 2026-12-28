# Acceptance report, version 2

Status vocabulary: **PASS** means a passing test tagged with the criterion, or a measured run stored in `docs/evidence/v2/`. **FAIL** means a measured result that misses the criterion. **NOT VERIFIED** means no evidence was produced in this round. Commit reference: the detector and tooling are in `a12354f`; later work is uncommitted at the time of writing.

Acceptance IDs are the ones in the project's PRD (`docs/PRD.md`, in the development repository). The full execution brief for the 48-hour round is not in this workspace, so the portfolio score it asks for is not computed here.

## Acceptance criteria

| ID | Status | Evidence |
|---|---|---|
| AC-API-01 | PASS | Demo D1 (`docs/evidence/v2/demos.json`): the provider received placeholders, not the email or phone; the reply was restored for the caller. IBAN case is in the existing API tests. |
| AC-API-02 | PASS | Test tagged AC-API-02 passes in the full run (285 passed). |
| AC-API-03 | PASS | Test tagged AC-API-03 passes. |
| AC-API-04 | PASS | Test tagged AC-API-04 passes. |
| AC-API-05 | PASS | Test tagged AC-API-05 passes (bind address). |
| AC-AUD-01 | PASS | Test tagged AC-AUD-01 passes. |
| AC-AUD-02 | PASS | Test tagged AC-AUD-02 passes. |
| AC-AUD-03 | PASS | Test tagged AC-AUD-03 passes. |
| AC-DET-01 | PASS | The tagged test passes and the evaluation lab reports every type. Separately, the brief's external target (exact F1 at least 0.90) is **FAIL**: exact micro F1 on the untouched split is 0.539, and the external evaluation scores only 5 of 21 entity types. |
| AC-DET-02 | PASS | Test tagged AC-DET-02 passes (IBAN checksum). |
| AC-DET-03 | NOT VERIFIED | Check-digit tests for FR_NIR, DE_TAX_ID and FR_SIRET were not re-run in this round. |
| AC-DET-04 | PASS | Test tagged AC-DET-04 passes (normalisation). |
| AC-POL-01 | PASS | Test tagged AC-POL-01 passes (block returns 422). Demo D2 shows the same. |
| AC-POL-02 | NOT VERIFIED | No test or run in this round. |
| AC-POL-03 | PASS | Test tagged AC-POL-03 passes. |
| AC-POL-04 | NOT VERIFIED | No test or run in this round. |
| AC-EVAL-01 | PASS | Test tagged AC-EVAL-01 passes (fixed-seed reproducibility). |
| AC-EVAL-02 | PASS | Test tagged AC-EVAL-02 passes. External results include dataset hashes (`docs/evidence/v2/external/`). |
| AC-EVID-01 | PASS | Test tagged AC-EVID-01 passes. |
| AC-EVID-02 | NOT VERIFIED | Phrase test not re-run in this round. |
| AC-UI-01 | NOT VERIFIED | No browser run this round. |
| AC-UI-02 | NOT VERIFIED | No browser run this round. |
| AC-UI-03 | NOT VERIFIED | No browser run this round. |
| AC-DOC-01 | NOT VERIFIED | The README was not updated in this round. |
| AC-DOC-02 | PASS | Test tagged AC-DOC-02 (grep for forbidden claims) passes. |
| AC-DOC-03 | NOT VERIFIED | Not checked in this round. |

Summary of the 26 PRD criteria: 17 PASS, 0 FAIL, 9 NOT VERIFIED. The brief's external F1 target (0.90) is FAIL and is reported separately above.

## Measured results from this round

- **External evaluation, untouched split (600 documents, 1,742 supported gold spans):** ours exact micro F1 0.539, leakage 33.0%; vanilla Presidio exact micro F1 0.530, leakage 38.2%. Details in `docs/benchmark-v2.md`.
- **Negative corpus (120 clean texts):** ours flags 9.2% and blocks none; Presidio flags 22.5%.
- **Load (in-process, mock provider, 300 requests per level):** see `docs/evidence/v2/load-test.json`. Throughput is roughly 53 to 73 requests per second at concurrency 1 to 25, with no errors. p95 rises from 27 ms to 482 ms at concurrency 25. Detection is CPU-bound in one process, so added concurrency adds queueing rather than throughput. Peak RSS 497 MB.
- **Dependency audit:** `pip-audit` against `requirements.lock.txt` reports no known vulnerabilities. The two spaCy model packages are not on PyPI and could not be audited.
- **Five demonstrations (fictional data, mock provider):** `docs/evidence/v2/demos.json` (standard profile) and `demos-strict.json`. Results are listed below.

## Demonstrations

| ID | Case | Result |
|---|---|---|
| D1 | English support request with email and phone | 200. Provider received placeholders only (0 gold values sent). Reply restored for the caller. |
| D2 | German banking request with a published test card number | Standard profile: 422 blocked, provider not called. Strict profile: masked (`<CREDIT_CARD_1>`), 200. Strict is a policy choice; the file masks cards rather than blocking them. |
| D3 | French HR screening with name, date of birth and email | 200. Provider received placeholders only (0 gold values sent). |
| D4 | Developer snippet with a `sk_test_` key | **Gap.** The key was sent to the provider in both profiles. The key validator rejects values with fewer than 8 distinct characters, and this value is all zeros. The filter is deliberate, but it lets low-entropy key-shaped strings through. Not changed in this round. |
| D5 | Provider reply names a person the user never sent | Standard profile: email redacted, name not redacted (by design, the standard profile does not screen names in replies). Strict profile: name and email both redacted. |

## Blockers and items not done

- **Reviewer harness (`gds_reviewer_smoke.py`, `gds_reviewer_baseline.json`): BLOCKED.** Searches of `/`, the user folders and temp folders found no such files. The Downloads, Desktop and Documents text search was still running at the time of writing. The harness was not run on either tree.
- **Docker and CI container builds: BLOCKED.** Docker and Colima are not installed. Installing a container runtime needs the owner's approval under the project rules. The Dockerfile remains an unverified build.
- **CI workflow (`.github/workflows/ci.yml`): written, NOT VERIFIED on GitHub.** It was not run. Its spaCy model install step uses `--direct` and needs checking on a real runner.
- **Secret scan:** not run locally, because neither gitleaks nor trufflehog is installed. The CI workflow includes a gitleaks step.
- **Security hardening not done in this round:** request-scoped placeholder namespaces with random tokens, literal-placeholder collision handling, cross-request isolation tests, fault injection, rate limiting, and the provider egress allowlist in `config.py`. The egress fixes already in `6cae921` (proxy isolation, bounded reads, no redirects) remain.
- **README, architecture diagram, threat model and GDPR control matrix: not updated in this round.**
- **External evaluation limits:** only 5 of 21 entity types are scored. 2,207 gold spans with other labels (dates, titles, ages, postcodes, identifiers) are forwarded by the gateway and are not counted in leakage. Measured leakage therefore understates real exposure.
- **Known detection gaps:** Luhn-invalid card values in the dataset are not detected (card recall 0.19). Domestic phone numbers without `+` are missed. Rural place names without a gazetteer entry are missed. Multi-word names are partly missed. The NER model produces common-noun false positives (for example "Referenz" as a person).

## Changes made in this round

- `gds/normalise.py`: U+2010 to U+2012 map to ASCII hyphen.
- `gds/detection.py`: spaCy NER spans are trimmed of digit-bearing edge tokens and rejected if a digit sits inside; honorifics are stripped from person spans.
- `gds/recognizers.py`: numeric dates after a date-of-birth context word (calendar-checked), the hyphenated German context form, an optional article before written dates, and four-digit postcode plus locality as location.
- `tests/test_dob_location_v2.py`: 23 tests for these changes.
- `eval/external/` and `eval/` scripts for the evaluation, the negative corpus, the load test and the demonstrations.
- Evidence files under `docs/evidence/v2/`.

Test suite at the time of writing: 285 passed, 6 skipped.

## Process note

Tuning used the development split only. The untouched evaluation split was run once, after the detector commit `a12354f`. Two changes to the digit rule were made during development: the first version also applied to my own pattern spans, which lowered F1 and raised leakage, so it was restricted to spaCy spans; then whole-span rejection was replaced by trimming digit-bearing edge tokens. The four-digit postcode rule was kept because it lowered leakage, at a small cost in F1. The first negative-corpus run was made before the detector was frozen and was not used to change the detector.

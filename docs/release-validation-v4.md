# Release validation v4

> **Update, 2026-12-28.** The owner has since approved the strict profile as the default. Passages that describe the standard profile as the default describe the state before that change. The current state is in [release-notes-v4.md](release-notes-v4.md) and [detection-profiles.md](detection-profiles.md).

Date: 2026-12-28. Code: `gds/` at commit `e174e46` on branch `detection-v4` (PR #2). Manifest revision 7. Earlier reports are kept as written: `docs/release-validation-v3.md` and the v2 records.

This report answers the five tasks in the owner's latest request. Each criterion was written down before its measurement (`docs/holdout-v5-protocol.md`). Failures are reported as failures.

## Summary

| Task | Status | Evidence |
|---|---|---|
| 1. Restart Colima; validate all gateway routes in the container | **PASS** (34 of 34 main checks, 6 of 6 demo checks) | `docs/evidence/v4/container/routes.json`, `routes-demo.json` |
| 2. Provision spaCy models without breaching redistribution terms | **PASS** for the engineering scope. Counsel review L-1 and L-2 still applies to any shipped model-bearing image | `scripts/provision_models.sh`, `docs/model-provisioning.md` |
| 3. Review PR #2 and report merge readiness | **Ready, with conditions** (listed below). Not merged | PR #2 |
| 4. Detection improvements, prioritising the 32.5% leakage | **Partial.** No new detection logic this round. The default leakage is still about 32%. Measured options listed below | `docs/evidence/v5/` |
| 5. Final external benchmark and regression suite | **C1 to C4 PASS. C5 PASS with a caveat. C6 PASS** | Holdout v5, `docs/evidence/v5/` |

## 1. Gateway routes in the container

Image `gds-shield:detection-v4`, built from the current `gds/` and Dockerfile. It was not rebuilt after the `pyproject.toml` change that declares `phonenumbers`, because free disk fell to 0.9 GiB. That package was already installed at the same version, so the image's contents do not change. Colima 0.10.3, Docker server 29.5.2, arm64. Spacy models mounted read-only from outside the image. Test keys were random and not stored.

Main profile, 34 checks, all PASS:

- Health: `GET /health` without a key returns 200 with `{"status":"ok"}` only.
- `GET /v1/models`: 401 without a key, 403 with the admin key, 200 with the client key and the two model names.
- `POST /v1/chat/completions`: 401 without a key, 403 with the admin key, 400 `streaming_not_supported` for `stream=true`, 200 with an email masked, 422 for a test card number.
- `POST /v1/embeddings` and `POST /v1/responses`: 404 `unsupported_route`, never forwarded.
- `GET`, `PUT /admin/policy`: 401 without a key, 403 with the client key, 200 with the admin key. `PUT` with invalid YAML gives 422 `policy_invalid`, and the valid current policy is stored as a new version.
- `POST /admin/playground/analyze` and `/run`: admin key only; `run` returns the four expected fields.
- `POST /admin/evaluation/run`: 409 `evaluation_dataset_withheld` (the dataset is withheld from the release); `GET /admin/evaluation/runs` reports `dataset_available: false`.
- `POST /admin/evidence/export`: 422 `invalid_range` for end before start; 200 and files written under `/app/data` for a valid range.
- `GET /admin/audit`: 200, and the audit text contains neither the test email nor the test card number.
- `GET /ui/index.html`: 200 static page.
- Method, path and framing: `DELETE /health` 405; unknown path 404; chunked body 411; duplicate `Content-Length` 400; non-JSON content type 415; 2 MB body 413.
- Rate limit: 429 `rate_limited` after the client key's bucket is used up (checked last).
- `GET /demo/scenarios` with demo mode off: 404.

Demo profile (`GDS_DEMO_MODE=1`), 6 of 6 PASS: `/demo/scenarios`, `/demo/summary` and `/ui/demo.html` are served; `/admin/*` and `/v1/chat/completions` are not reachable; `/ui/index.html` returns 307 to `/ui/demo.html`.

**Defect found and fixed.** In developer mode the `/demo/*` routes were registered, which breaks architecture 3.1 and the rule that only those routes exist. They are now registered only in demo mode. One existing test asserted the old behaviour; it now asserts the rule, and a new test covers the developer-mode 404. This is a behaviour change for anyone who used the demo routes in developer mode. It is listed for the owner to acknowledge.

## 2. Model provisioning

- The image contains no spaCy model (`pip list` shows none). The repository contains no model file.
- `scripts/provision_models.sh` downloads three pinned spaCy 3.8.0 wheels from the official release URLs, verifies each SHA-256 before installing, and installs with `--no-deps` into a directory the operator chooses. It was tested twice: a clean install passed, and a one-byte change in a wheel stopped it before the target was created.
- The container mounts that directory read-only with `PYTHONPATH` set. The route checks above ran this way.
- Licence basis, from `docs/license-inventory.md`: MIT for `en_core_web_md` and `de_core_news_md` (with open review L-2 for OntoNotes and TIGER terms before any commercial distribution); LGPL-LR for `fr_core_news_md` (review L-1 before any shipped image contains it). The project does not redistribute any of them.
- `en_core_web_lg` (allowed by the preferred stack) was not installed. It is a 400 MB download. The machine did not have the free space to install it safely.

## 3. PR #2 merge readiness

Ready, with these conditions:

1. CI must pass on the new commit `e174e46` (and the evidence commit that follows this report). The previous CI runs were on `d602a21` and `a9fa60f`, which passed.
2. The demo-route change (section 1) changes developer-mode behaviour. The owner should acknowledge it.
3. The default profile still leaks about 32% on fresh data. The PR does not claim to fix the blocker. Its opt-in strict profile lowers leakage (section 4).
4. The Dockerfile installs unpinned dependencies with `pip install .`. A lock-based install is recommended before any image is published.
5. Shipped policies set `default_action: mask`. An operator who sets `default_action: block` would block uncertain candidates too. The tests cover the shipped policies only.

Reviewed and found acceptable: the detection diff (the uncertain candidates only fill gaps and never override a validated type, and the strict policy masks them); no compliance wording in added lines; no em dashes in added lines; the secret scan passes. Defects found during review and fixed on the branch: `phonenumbers` was imported but not declared; the README still said the image could not be built.

I have not merged PR #2. The owner approved merging PR #1, not this one.

## 4. Detection improvements and leakage

No new detection logic was added in this round. The reasons:

- The remaining large gains come from two existing levers, and neither is a free change: the optional model needs torch and transformers, which are outside the preferred stack and have an unresolved licence (T-79); the English large model needs about 1.3 GB of free disk.
- Adding new rules now and tuning them on the development set would not be an independent improvement. A new rule would need a new holdout.

What the measurements show (holdout v5, one run each, 600 documents, 1,514 supported gold spans):

| Configuration | Whole-value leakage | Complete miss | Exact F1 | Clean texts flagged (of 120) | Clean texts blocked |
|---|---|---|---|---|---|
| `gds` (default) | **32.6%** | 22.6% | 0.562 | 11 | 0 |
| `gds_strict` (no torch) | **23.2%** | 13.1% | 0.504 | 16 | 0 |
| `product_union` (torch) | 23.8% | 11.2% | 0.593 | 11 | 0 |
| `product_union_strict` (torch, frozen) | **14.5%** | 1.8% | 0.536 | 16 | 0 |

Per language, leakage for the default profile is German 27.1%, English 42.1%, French 27.7%. For the strict profile without torch: German 16.7%, English 33.4%, French 18.6%.

Options for the owner, in order of cost:

1. Make the strict profile the default. Measured: leakage 23.2% against 32.6%, with 16 clean texts flagged against 11, and no benign blocks. This changes what every operator sees by default, so it is the owner's decision.
2. Approve torch and transformers and the optional model's licence review (T-79). Measured: 14.5% with the strict profile.
3. Free about 1.3 GB and evaluate `en_core_web_lg`. Not measured.

Unsupported labels remain weakly covered: 478 of 1,842 unsupported gold spans in the frozen configuration. Coverage is 0% for dates, age and passport numbers.

## 5. Final external benchmark and regression suite

Holdout v5: `openpii_holdout_v5`, seed 20300101, offsets de 158M, en 309M, fr 507M, 200 documents per language. Zero overlap with dev, eval, final and holdout v4. The sample was used once. The earlier v5 offsets (170M, 315M, 515M) were rejected from a language-only probe because they fell in the Greek, Spanish and Croatian blocks.

| Criterion | Pre-declared test | Result | Verdict |
|---|---|---|---|
| C1 | `gds` leakage on v5 within 3 points of its v4 value (32.2%) | 32.6%, a difference of 0.4 points | **PASS** |
| C2 | `gds_strict` at least 5 points below `gds` on v5 | 23.2%, 9.4 points lower | **PASS** |
| C3 | `product_union_strict` within 3 points of its v4 value (13.8%) | 14.5%, a difference of 0.7 points | **PASS** |
| C4 | No benign block in the 120-text corpus, rev 7 code | 0 blocks for all four configurations | **PASS** |
| C5 | Container route check on the rev 7 image: 34 of 34 and 6 of 6 | 34 of 34 and 6 of 6 on the image built from the same `gds/` and Dockerfile. Not rebuilt after the `pyproject.toml` change (same package version already installed) | **PASS, with caveat** |
| C6 | Regression suite passes; secret scan exits 0 | 340 passed, 6 skipped (clean environment). Secret scan run on the final tree | **PASS** |

Notes:

- The v5 result matches v4 for every configuration, so the leakage figures are reproducible on a second independent sample. They are still synthetic, public-dataset results.
- The default leakage of 32% is the owner's blocker. It is not resolved by this release.
- Latency in the v5 run was measured with the Colima VM stopped, on this Mac under normal load. Earlier runs were slower under load, so compare latency only within one run.

## Blockers and open items

1. **Default leakage about 32%.** Needs an owner decision (section 4).
2. **Disk.** Free space is 0.9 GiB. The Colima VM (2.6 GB) and its cached image (317 MB) are mine. I did not delete them, because you asked to stop disk cleanup. Deleting the VM would free the space and mean rebuilding the image later.
3. **Docker on amd64 and Linux** has not been run. Only arm64 under Colima was tested.
4. **Reviewer harness.** I could not find any harness, spec or files in either repository.
5. **Optional model.** Needs torch and transformers (outside the preferred stack) and a licence decision (T-79).
6. **Counsel review** L-1 and L-2 applies to any future image that contains a model.
7. **Dockerfile dependencies** are unpinned.

## Evidence

- `docs/evidence/v4/container/routes.json`, `routes-demo.json`: route check results (status and error codes only).
- `docs/evidence/v5/`: holdout v5 results for the four configurations, the negative-corpus results, and the acquisition manifest. Checked for raw-text keys: none.
- `docs/holdout-v5-protocol.md`: the protocol and criteria, written before measurement.
- `eval/benchmark_manifest.json` revision 7; revision 6 kept as `eval/benchmark_manifest_rev6.json`. The detection core is byte-identical between revisions 6 and 7.

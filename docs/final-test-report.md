# Final test report (Phase 6, 2026-12-22)

Scope: the final code of this phase. All runs were executed in this session on the local machine (macOS, Python 3.12.13,
the project venv, loopback only). Nothing was deployed or published. Results are stated as they were observed. A step
that did not run is marked NOT VERIFIED.

## 1. Automated suite

| Command | Result |
|---|---|
| `.venv/bin/python -m pytest -q` (final code) | **231 passed** in 13.08 s |

New test files this phase: `tests/test_phase6_detection.py` (detection), `tests/test_phase6_reliability.py`
(fault injection, audit ordering, chunked-body refusal, static XSS and external-asset guards), `tests/test_phase6_demo.py`
(demo mode: route isolation, rate limit, masking, refusals, summary metadata, normal mode unchanged).

Regression checks (a test that cannot fail proves nothing), run on a scratch copy of the baseline:

| Test | Result with the fix | Result without the fix |
|---|---|---|
| Audit failure before forwarding | pass | pass (documented as a guard for a regression, not a new fix) |
| Failed final audit withholds the reply | pass | **fails** on baseline |
| Blocked request with audit failure refused | pass | **fails** on baseline |
| Evidence export disk full (monkeypatched `ENOSPC`) | pass | **fails** on baseline |
| Chunked body over the cap refused (411) | pass | **fails** when the check is removed (scratch copy) |

## 2. Benchmark reproduction and manifest integrity

| Step | Result |
|---|---|
| `eval/reproduce.py --benchmark synthetic_v1` under manifest revision 4 | exit 0; exact P 0.9184, R 0.9574, F1 0.9375 (705 gold, 735 predicted) |
| Unmodified scratch copy | exit 0 |
| Changed `gds/normalise.py` (scratch) | exit 2, names `code_sha256` |
| Changed dataset (scratch) | exit 2, names `dataset_sha256` |
| Changed `policy/policy.yaml` (scratch) | exit 2, names `policy_sha256` |

Earlier stored results (`docs/results/`) were not overwritten. Reproduction output for revision 4 is a new file.

## 3. Live model check (real local model)

`eval/live_ollama_check.py --model qwen2.5:1.5b` (Ollama on 127.0.0.1, Apache-2.0 model):

- 3 cases. All upstream leak checks passed: no protected value in the bytes sent to the model.
- The blocked case sent nothing upstream.
- Evidence file: `docs/evidence/phase6/live_ollama_2026-12-22.json`.

This is three cases, not a benchmark.

## 4. Demonstration scenario runner (developer instance, port 8080)

`eval/demo_scenarios.py` against the final code: **11 of 11 PASS, 0 failures.**
Covers EN-01, DE-01, FR-01 (masked; the business identifier is kept), EN-02 (live reply), EN-03, DE-02, FR-02 (blocked before
any provider call), POL-01 (policy decisions), EVAL-01 (evaluation run, `synthetic_v1`, exact F1 0.9375), EVID-01 (evidence export
written as JSON and Markdown) and AUTH-01 (key separation: 403, 403, 401).
Results file kept outside the repository: a results file outside the repository (path omitted).

## 5. Browser verification (built-in browser, restricted demo page on 127.0.0.1:8090)

| Check | Result |
|---|---|
| Scenario list renders; every scenario is labelled with its expected outcome | PASS |
| Refusal (EN-03) shows the detection (`CREDIT_CARD`, action `block`), says nothing was forwarded, and shows an audit ID | PASS (after a fix: the refusal earlier said "No personal data detected") |
| Keyboard only: Tab order is skip link, About, then scenario buttons; focus outline visible | PASS |
| Keyboard only: Enter on a focused scenario runs it and fills the result table | PASS |
| 375 px wide: no horizontal overflow | PASS (checked by measuring document width) |
| Dark theme | NOT VERIFIED (not checked) |
| Developer console (`/ui/`, admin key) journeys in a browser | NOT VERIFIED in Phase 6. Requires entering the admin key in the browser; API-level tests cover the routes. Phase 5 browser records are in the development record (not in this release). |
| Screenshots saved as files | NOT VERIFIED. The browser tools here do not save image files to the repository. |

## 6. Installation and distribution

| Step | Result |
|---|---|
| Pinned requirements written (`requirements.lock.txt`, 73 packages, spaCy models by URL with hash) | written; **a fresh install was not run** (downloads, not approved) → NOT VERIFIED |
| Startup of the existing environment, `python -m gds`, health check on 8080 and 8090 | PASS (200) |
| Dockerfile start command `uvicorn gds.app:app` | **FAILS** locally (`Attribute "app" not found in module "gds.app"`). Corrected to `python -m gds`. |
| Docker image build | NOT VERIFIED (no container runtime; installing one is not approved) |
| `.env.example` contains placeholders only | PASS (checked; new settings documented) |
| Dependency vulnerability scan | NOT VERIFIED (no scanner installed; not approved) |

## 7. Security and privacy checks

| Check | Result |
|---|---|
| Demo key values in any repository file | 0 files (byte search) |
| Key-shaped strings | Found in 9 files: see the development record (not in this release) 3.2. **41 in `synthetic_v1`**, not 0 as the earlier checklist said. |
| Personal identifiers in repository text (pattern search) | 0 matches |
| Commit author address | the owner's personal address appears in every commit (decision in the development record (not in this release) 3.1) |
| Tracked databases, exports, weights | 0 |
| Chunked request bodies | refused with 411 (fixed in this phase; test and live check) |
| Demo mode: privileged and provider routes absent (404 or redirect) | PASS (test suite) |
| No external scripts, stylesheets or fonts in static pages | PASS (test) |
| No `innerHTML` or equivalent in static scripts | PASS (test) |

## 8. Disk and resources

Free space on the build machine was about 8.3 GiB at the time of the last check (96% used). No large downloads or
installs were made. No real disk was filled; fault injection used monkeypatch and mocks.

## 9. Spend

Additional financial spend in this phase: **zero.** No paid service, domain, hosting, asset, template, or account was used.
Web search was used to read public hosting documentation (`docs/deployment-options.md`).

## 10. What this report does not show

- That the detector meets the targets. It does not (`docs/benchmark-reproducibility.md`, Phase 6 section, targets table).
- That the product is secure. No external review, no penetration test, no dependency scan.
- That a fresh install works. It has not been run.
- That the Docker image builds. It has not been built.
- That the public demo can be hosted safely. It has not been hosted.

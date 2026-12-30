# Final acceptance report: GDPR Shield v4.0.0-rc.2

Date: 2026-12-29. Scope: final release acceptance only. This step added no features, changed no code, policy, lock, manifest or stored result, downloaded no model, used no paid service, deployed nothing to production, and made no commit, tag, pull request or GitHub write.

**Verdict.** Release candidate v4.0.0-rc.2 is accepted as a frozen candidate for portfolio presentation, with the limits in this report. It is not accepted for a public demonstration hosted by anyone else, a customer pilot, or production. CI passing on the release commit is not, by itself, a production verdict.

Results use four values: PASS, FAIL, NOT VERIFIED (the check was not run or cannot be run here) and DEFERRED (an owner decision or owner input is needed).

## 1. Release state

| Criterion | Evidence | Result |
|---|---|---|
| Pull request #4 merged with merge commit `e1de4a6` | `gh pr view`: state MERGED, merge commit `e1de4a6`, merged 2026-12-28 15:40 UTC | PASS |
| `origin/main` is `e1de4a6`, with parents `d9b975b` (rc.1 merge) and `f60b9c4` (rc.2 commit) | `git rev-parse`, `git show -s --format=%P` | PASS |
| Tag `v4.0.0-rc.2` is annotated, on `f60b9c4`, which is an ancestor of `main`, and pushed | `git ls-remote --tags`, `git merge-base --is-ancestor` | PASS |
| Tag `v4.0.0-rc.1` unchanged at `59ed3af` | `git ls-remote --tags` | PASS |
| No code, policy, lock or Dockerfile change between `v4.0.0-rc.2` and `origin/main` | `git diff --stat` over those paths is empty | PASS |
| Stored benchmark results and evidence unchanged since rc.1 (only `eval/benchmark_manifest.json` modified; revision 9 copy added) | `git diff --name-status v4.0.0-rc.1 origin/main -- eval docs/evidence` | PASS |
| Release notes for rc.1 unchanged since its tag | `git diff` | PASS |
| Working tree clean at the start of this step | `git status` | PASS |

## 2. Build, tests and CI

The evidence below was recorded on 2026-12-28, on the tree that became `f60b9c4`. Nothing in the code or locks changed afterwards.

| Criterion | Evidence | Result |
|---|---|---|
| CI run 52308948341 on `f60b9c4` completed with success; 2 checks passed, 0 failed | `gh run list`, `gh pr checks` | PASS |
| Full test suite from a clean export of the release tree: 360 passed, 6 skipped | pytest, development lock | PASS |
| Manifest consistency tests (6 tests), included in the 360 | pytest | PASS |
| Container image rebuilt from `git archive v4.0.0-rc.2` has the recorded ID `514eeb6314ab` | `docker build`, `docker inspect` | PASS |
| Image installs exactly the 67 runtime pins plus the project package; no test tool and no spaCy model; `pip check` passes | pip freeze, pip check | PASS |
| Start with no models refused (exit 1); four invalid start-up configurations refused (exit 1) | container runs | PASS |
| Strict default: 34 of 34 routes and 4 of 4 profile checks; demo: 6 of 6 routes; standard: 4 of 4 profile checks; no tracebacks in those logs | `docs/evidence/rc2/container/` | PASS |
| `pip-audit` 2.10.1: no known vulnerabilities for the runtime lock or the development lock | `docs/evidence/rc2/audit/` | PASS |
| Secret scan at `f60b9c4`: 18 reviewed digest entries added to the baseline; rescan exits 0 | `detect-secrets-hook` | PASS |
| CI builds or runs the container | `.github/workflows/ci.yml` has no Docker step | NOT VERIFIED |
| Container tested on amd64 or on a Linux host | Only arm64 under Colima was tested | NOT VERIFIED |

## 3. Benchmarks and limitations

| Criterion | Evidence | Result |
|---|---|---|
| Holdout v6 numbers in the release notes match the stored evidence at four decimals: `gds` precision 0.5332, F1 0.5450; `gds_strict` 0.4734, 0.5119; `product_union_strict` 0.4748, 0.5465 | `docs/evidence/v6/holdout_v6/*.json` | PASS |
| Whole-value leakage: 32.26% (572 of 1,773), 23.24% (412 of 1,773), 13.65% (242 of 1,773) | `docs/holdout-v6-results.md` | PASS |
| Pre-declared criteria C1 to C4 as recorded: C1 23.24% against v5 23.18% (within 3 points); C2 enhanced below default; C3 no clean text blocked; C4 no shared document ids | `docs/holdout-v6-results.md`. C1 and C2 were recomputed from the stored values. C3 and C4 were not recomputed in this step | PASS |
| The protocol was fixed before the v6 sample was drawn | The protocol declares this (written 2026-12-28). Git cannot show the order: the protocol and the v6 evidence were committed together in `v4.0.0-rc.1` (`59ed3af`) | NOT VERIFIED |
| Historical results preserved (earlier evidence and manifests kept, no overwrite since rc.1) | `git diff --name-status` over rc.1 to main | PASS |
| Limitations recorded: default profile leaves 23.24% of supported spans uncovered; strict flags 16 of 120 clean texts; the optional model's 13.65% is experimental; no timeout on model inference; DNS rebinding not handled by the provider allowlist; in-memory per-process rate limiter; dataset withheld from the tree; arm64 only | `docs/release-notes-v4.0.0-rc.2.md`, `README.md` (lines 169 to 174), `docs/optional-ml-model.md` (line 77) | PASS |
| Known detection gap recorded: Luhn-failing card values masked as `UNVALIDATED_NUMBER`, so CREDIT_CARD type recall stays at 0.09 | `docs/threat-model.md` T-90 | PASS (documented; not fixed, which is outside this scope) |

## 4. Security

| Criterion | Evidence | Result |
|---|---|---|
| No open critical or high security finding in the repository's own records | Threat-model residual ratings: no High or Critical; eight Medium (T-05, T-23, T-24, T-33, T-36, T-41, T-43, T-44). `pip-audit` clean. The publication exposure in section 5 is handled there | PASS |
| Threat model reviewed against the rc.2 changes | Not reviewed in this step | NOT VERIFIED |
| Static analysis (SAST) | Not run. No such tool is in the approved stack | NOT VERIFIED |
| Container runs as uid 10001; binds 0.0.0.0 only inside the container; documented as loopback-only publish | `Dockerfile`, release notes | PASS |
| Client and admin keys required; no defaults; start-up refused without them | Threat model T-13; start-up refusal checks above | PASS |
| DNS rebinding handled for provider calls | README line 169: not handled | FAIL for any hosted or public use |
| Rate limiting holds across processes | README line 170: in memory, per process | FAIL for any hosted or public use |

## 5. Publication and licence

| Criterion | Evidence | Result |
|---|---|---|
| Repository visibility is intended | `gh repo view`: PUBLIC. Visibility was not changed during this acceptance check, and no record of the approval that made it public is held here. The earlier phase's checklist listed publishing to GitHub as an approval-gated step | DEFERRED (owner to confirm) |
| `LICENSE` is the official Apache-2.0 text | Byte comparison against apache.org on 2026-12-28. The file has been tracked since the initial commit `4c3db7d`, so the licence has been public with the code since that commit | PASS (as recorded 2026-12-28; not re-fetched in this step) |
| Owner confirmation of ownership and publication rights for Apache-2.0 | Not given. Not assumed | DEFERRED (owner) |
| Public history contains six `eval/datasets` paths from the initial commit `4c3db7d`. All six are `MANIFEST.json` files holding metadata such as generator names, seeds and counts, not dataset records. No `.jsonl`, `.csv`, `.parquet`, `.xlsx` or `.tsv` file appears in any reachable commit. Scan of the six manifests and of 37 dataset-named result and evidence files: zero email, phone, IBAN, card, SSN or credential-shaped matches | Read-only audit on 2026-12-29 of 16 refs and 24 reachable commits; counts only | PASS for dataset content. The manifests stay public unless the owner decides otherwise (section 9). The older working copy's publication review FAIL cites its `synthetic_v1` key-shaped strings, and that dataset is not in this repository's history |
| Key-shaped strings in history | The six manifests: none, across ten credential pattern families. Outside `eval/datasets`, nine files were touched by commits that add or remove Stripe-style key shapes (`4c3db7d`, `8ea0152`, `b8d008a`, `bba0417`, `33efb11`). They hold two distinct strings, both placeholder-like by shape (one is repeated characters, one carries a label). Nine files on `main` match the pattern. The older working copy's review records 41 such strings in `synthetic_v1`, which is not in this repository's history | Shape-based scan, counts only, 2026-12-29. No provider check was made | NOT VERIFIED (owner to confirm both strings are placeholders, section 9) |
| Commit author addresses in the public history use the GitHub noreply domain | All 18 authors' addresses (domain check only) | PASS (publication review item 3.1) |
| French spaCy model not shipped (LGPL-LR) | Not in the image or the lock | PASS (item 3.6) |
| Local Git objects from the older working copy | Owner decision; not inspected | DEFERRED (item 3.3) |
| Dataset provenance and independence | Owner decision | DEFERRED (item 3.5) |
| Publication review verdict (older working copy: `docs/publication-review.md`) | Verdict: FAIL for public source release | FAIL |

## 6. Owner decisions, as recorded

1. **Optional ML model (L-7, T-79): DEFERRED.** Not adopted for this release. It stays experimental, off by default, not shipped and not in the image. The evidence needed for any future adoption is listed in `docs/optional-ml-model.md` under "Adoption decision".
2. **Contributor licence agreement (L-9): DEFERRED.** Interim contribution position:
   - No CLA and no DCO sign-off check exist. `.github/workflows/ci.yml` has no such step.
   - Section 5 of the Apache-2.0 licence (the `LICENSE` file) states that a contribution intentionally submitted for inclusion is under the licence's terms unless the contributor states otherwise. This describes the licence's existing terms. It creates no new commitment by the owner.
   - A CLA is still needed before any terms other than the licence's own are accepted. No CONTRIBUTING file was added in this step.
3. **Apache-2.0: RETAINED, conditional.** Retained for the release candidate, subject to the owner's explicit confirmation of ownership and publication rights (L-10). Those rights are NOT VERIFIED and are not assumed.
4. **Reviewer harness: NOT RUN.** See section 7.

## 7. Reviewer harness: what is needed to execute it

Nothing was found, so the harness was not run. Within existing permissions it cannot run today.

- **Files named in the earlier reports:** `gds_reviewer_smoke.py` and `gds_reviewer_baseline.json` (`docs/acceptance-report-v2.md`). They are not on this machine. This step searched `/Users/akhildasari` and `/private/tmp` by name and Spotlight by name. They also do not appear in any commit on any ref in this repository's history.
- **Invocation:** no file in the repository documents how the harness is run. The 48-hour checklist says only "run before changes". The owner must supply the exact command, arguments, working directory and any environment variables.
- **Environment:** Python 3.12 with `requirements-dev.lock.txt`. Add `requirements-models.lock.txt` and the optional packages only if the harness loads the model. Whether it needs a running gateway on `127.0.0.1`, or the container with models mounted, is not recorded.
- **Keys:** synthetic test keys in an environment file, each at least 32 characters and distinct. No real keys.
- **Baseline meaning:** the baseline was recorded for the v2 code (227 tests then, 360 now). The owner must say whether it applies to rc.2. A baseline regenerated for rc.2 is a new result and must not replace the old one.
- **Owner action:** supply the two files and the command, or retire the criterion.

Result: DEFERRED (blocked on the owner's files).

## 8. Readiness by use

| Use | Result | Reasons |
|---|---|---|
| Portfolio (the owner's page, with the code and evidence reviewable) | PASS | The release state is verified, limits are documented and the claims are checked. Conditions: the owner's decisions on the manifests and the two key-shaped strings (section 5), and the reviewer harness status, must be stated alongside the link |
| Public demonstration hosted by anyone else | FAIL | DNS rebinding not handled; rate limiter per process and in memory; no hosting, TLS or exposure review is recorded; arm64 only |
| Customer pilot | FAIL | Licence rights not confirmed (DEFERRED); default profile leaves 23.24% of supported spans uncovered; reviewer criterion not run; no load or soak test recorded for rc.2; refusal output is a traceback in the `ml` profile |
| Production | FAIL | All pilot reasons, plus: no SAST; locks pin versions but not hashes; amd64 and Linux not tested; no independent security review; no operations runbook verified (the earlier readiness and liveness split is not re-verified) |

## 9. Remaining release blockers, in order

For a stable release (the minimum):

1. **Owner:** confirm ownership and publication rights for Apache-2.0, or change the licence (L-10).
2. **Owner:** decide the two public-history questions. (a) The six `eval/datasets` manifests from the initial commit hold metadata only. Accept them as public, or stop tracking them in a future change. Stopping tracking does not remove them from history. (b) Confirm that the two key-shaped strings outside `eval/datasets` are placeholders. If either is a live credential, revoke it at the provider first; a history rewrite would then need separate approval. No history rewrite or repository change has been made, and none will be made without approval.
3. **Owner:** confirm that making the repository public was approved, since no record of that approval is held here.
4. **Owner:** supply the reviewer harness files and command, or retire the criterion.

Not blocking a portfolio presentation, but needed before any pilot: DNS rebinding control, a rate limit that holds across processes, a timeout on model inference (if the model is ever enabled), a clean start-up refusal in the `ml` profile, amd64 testing, hash-pinned installs, and SAST.

## 10. Changes made in this step

All uncommitted, on branch `release-candidate-v4-rc2`:

- `docs/release-acceptance-v4.0.0-rc.2.md` (this report, new)
- `docs/optional-ml-model.md` (deferral decision and adoption evidence)
- `docs/license-inventory.md` (L-7 and L-9 updated, L-10 added)
- `docs/release-notes-v4.0.0-rc.2.md` (a status block at the top with corrections; the rest of the notes is unchanged)

No code, lock, policy, manifest, stored result, tag, branch on the remote or pull request was changed.

Correction of 2026-12-29, on branch `docs/correct-dataset-exposure-wording` (pull request into `main`): the section 5 rows for the dataset history and key-shaped strings, the section 8 portfolio condition, section 9 item 2, and the status block of the release notes. Documentation only.

## 11. Not claimed

- Not production ready. Not approved for pilot or public demonstration hosted by others.
- Not GDPR compliant or certified, and no compliance with any regulation is guaranteed.
- No benchmark result beyond the stored holdout v6 measurements, all on synthetic data.

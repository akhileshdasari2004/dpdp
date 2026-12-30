# GDPR Shield v4.0.0-rc.2: release notes

Status: **release candidate. Not approved for production, pilot or public release.** The project licence is Apache-2.0, decided by the owner for this candidate (decision D2, 2026-12-28). This candidate supersedes `v4.0.0-rc.1` for new work. The tag `v4.0.0-rc.1` has not been moved, and its notes are unchanged in [release-notes-v4.0.0-rc.1.md](release-notes-v4.0.0-rc.1.md).

**Status after the tag (2026-12-29).** Pull request #4 was merged into `main` as merge commit `e1de4a6` after CI passed on `f60b9c4`. The tag `v4.0.0-rc.2` remains on `f60b9c4`. The owner's decisions and the final acceptance verdicts are in [release-acceptance-v4.0.0-rc.2.md](release-acceptance-v4.0.0-rc.2.md). The "Decisions needed from the owner" list at the end of this file is superseded by that report.

**Update (2026-12-30).** The owner approved publication of the repository as an open-source engineering portfolio project. This is not approval for pilot or production use, which remains not approved.

Corrections found in the 2026-12-29 review:

- "The protocol was written before the sample was drawn" repeats the protocol's own declaration, dated 2026-12-28. Git cannot show the order, because the protocol and the v6 evidence were committed together in `v4.0.0-rc.1`.
- "The synthetic development dataset is withheld" is true of the repository. The history does contain six `eval/datasets` manifest files from the initial commit `4c3db7d`, but they hold metadata only, not dataset records. Two key-shaped strings outside `eval/datasets` await owner review. See section 5 of the acceptance report.
- The repository is public on GitHub. This file did not say so.

This candidate makes no compliance, certification or "guarantees compliance" claim. It is a control-evidence and detection prototype with the limits listed below.

## What changed from v4.0.0-rc.1

- **Licence decided.** Apache-2.0. The `LICENSE` file was kept and compared byte for byte with the official text at https://www.apache.org/licenses/LICENSE-2.0.txt on 2026-12-28: identical. The owner is responsible for the rights to license the project's own code. This candidate does not verify those rights.
- **Runtime-only dependency lock.** `requirements.lock.txt` now holds the 67 runtime pins the gateway needs. It no longer contains pytest or the three spaCy model lines.
- **Separate development and models locks.** `requirements-dev.lock.txt` (88 pins) adds pytest, pip-audit 2.10.1 and detect-secrets 1.5.0, with their dependencies, on top of the runtime pins at the same versions. `requirements-models.lock.txt` pins the three spaCy models by release URL and SHA-256. Neither is in the image.
- **Dockerfile** installs `requirements.lock.txt` directly. The filter that removed model lines is gone, because the runtime lock has none.
- **CI** installs the development lock and the models lock, and audits both locks with pip-audit. The step that upgraded pip was removed, because the development lock pins pip.
- **Third-party notices** were regenerated from the installed metadata with a script (`eval/licence_table.py`). The notices file had pointed to a review file that is not in the repository. That reference is removed.
- **Optional ML model** is documented as experimental and disabled by default. It is not in the image and is not shipped. The default profile does not load it, and tests check that.
- **README** shows the holdout v6 results with four-decimal values from the stored evidence. The v4 results are kept under a historical heading.
- **Code and policy are unchanged.** No file under `gds/` or `policy/` changed. The code hash and the policy hashes are the revision 8 values, so the measured results in holdout v6 still describe this code. Package version stays `0.1.0`.
- **Manifest revision 10** records this candidate. Revision 9 is kept as a file.

## Dependency locks

| File | Pins | Used for | In the image |
|---|---|---|---|
| `requirements.lock.txt` | 67 | Runtime | Yes |
| `requirements-dev.lock.txt` | 88 | Tests, CI security tools | No |
| `requirements-models.lock.txt` | 3 | spaCy models (URL and SHA-256) | No |
| `requirements-dev.in` | 2 | Input for the development lock | No |

How the locks were checked on 2026-12-28:

- A fresh Python 3.12.13 environment was built from `requirements.lock.txt` with `uv pip sync`: 67 packages installed, `uv pip check` reports no problems, and no spaCy model is present.
- A fresh environment was built from `requirements-dev.lock.txt` and `requirements-models.lock.txt`: 91 packages (88 pins and 3 models), `uv pip check` reports no problems.
- The full test suite ran in that development environment: 360 passed, 6 skipped.
- `pip-audit` 2.10.1 reported "No known vulnerabilities found" for `requirements.lock.txt` and for `requirements-dev.lock.txt`. Records are in `docs/evidence/rc2/audit/`.
- Every runtime pin is also in the development lock at the same version.

The locks pin exact versions. They do not pin hashes, so pip cannot check the artifacts it downloads against the lock. Adding hashes is open work (see limitations).

Lock hashes (SHA-256 of the files as committed in this candidate):
see `docs/evidence/rc2/locks/lock-sha256.txt` and `eval/benchmark_manifest.json` (`dependency_locks`).

## Licence and notices

- Project: Apache-2.0. `LICENSE` is the unmodified official text.
- Runtime packages: 67. Their licences, from installed metadata, are MIT, BSD, Apache-2.0, ISC, PSF-2.0, MIT-0 and the combined forms listed in `THIRD_PARTY_NOTICES.md`. Two copyleft-adjacent licences are present: MPL-2.0 for certifi, and MPL-2.0 AND MIT for tqdm. The image carries them unmodified. No GPL-family runtime package is present.
- 65 of the 67 runtime packages ship their licence file in the installed distribution. The two Presidio packages do not, so their MIT text is reproduced in `THIRD_PARTY_NOTICES.md`.
- spaCy models (not in the image): `en_core_web_md` and `de_core_news_md` are MIT according to their metadata. Their training-data terms are still under review (L-2). `fr_core_news_md` is LGPL-LR and is not in the image (L-1).
- Optional model (not shipped, not in the image): torch 2.16.0 (Apache-2.0 AND Apache-2.0 WITH LLVM-exception, metadata), transformers 4.57.6 (Apache-2.0, metadata), and the model `Davlan/distilbert-base-multilingual-cased-ner-hrl` (AFL-3.0, model card). Its training-data terms are unresolved (T-79).

## Container image

- Image: `gds-shield:v4.0.0-rc.2`, ID `sha256:514eeb6314abd4441242b7fe15efd2ef4719993e1518089a8a2cca3768b5beb0`, 584 MB as reported by `docker images`.
- Built with the legacy builder on Colima 0.10.3 (vz, arm64), Docker server 29.5.2, from the staged tree of the release branch. The tree ids of the paths the Dockerfile copies are in `docs/evidence/rc2/image-tree.txt`. The build record is `docs/evidence/rc2/build-summary.txt`.
- Installed in the image: exactly the 67 runtime pins plus the project package. No test tool and no spaCy model. `pip check` reports "No broken requirements found".
- The container runs as uid 10001 and binds to 0.0.0.0 inside the container only. Publish it on host loopback.

| Check (run one container at a time) | Result |
|---|---|
| Start with no models | Refused, exit status 1 (fail closed): `OSError: [E050] Can't find model 'en_core_web_md'` |
| Four invalid start-up configurations | Each refused, exit status 1 |
| Strict default, main route checks (models mounted read-only from outside the image) | 34 of 34 |
| Strict default, profile checks | 4 of 4 |
| Demo mode, route checks | 6 of 6 |
| Standard profile, profile checks (run alone) | 4 of 4 |
| Tracebacks in the strict, demo and standard container logs | 0 |

The container evidence is in `docs/evidence/rc2/container/`.

## Optional ML model

Experimental, off by default, not shipped, not in the image. Adoption is an owner decision (L-7), and the training-data terms are unresolved (T-79). The enhanced configuration (the optional model with the strict policy) is the only measured configuration that uses it. Its measured results are in the table below, and they are not a recommendation for production use.

## Measured results (holdout v6, measured once, unchanged in this candidate)

Holdout v6 is a 600-document external sample (1,773 supported spans). It was drawn from byte windows and document IDs that no earlier sample used. The protocol was written before the sample was drawn: [holdout-v6-protocol.md](holdout-v6-protocol.md). Full results: [holdout-v6-results.md](holdout-v6-results.md). Stored evidence: `docs/evidence/v6/holdout_v6/`.

| Configuration | Whole-value leakage | Exact precision | Exact F1 | Benign texts blocked (of 120) |
|---|---|---|---|---|
| Standard profile (compatibility) | 32.26% | 0.5332 | 0.5450 | 0 |
| Strict profile (default) | 23.24% | 0.4734 | 0.5119 | 0 |
| Enhanced: optional model with the strict policy (experimental) | 13.65% | 0.4748 | 0.5465 | 0 |

Pre-declared criteria (from the protocol): C1, default leakage within 3 points of v5 (23.18%): pass, 23.24%. C2, enhanced below default: pass. C3, no clean text blocked: pass, all four configurations. C4, no shared documents with earlier samples: pass.

This candidate did not measure anything new. Its detection code and policies are byte-identical in hash to revision 8, which produced these numbers.

## Verification record

| Check | Result |
|---|---|
| Full test suite, development environment from the new locks | 360 passed, 6 skipped |
| Manifest consistency tests (`tests/test_manifest_consistency.py`) | 6 passed |
| `pip-audit` 2.10.1, runtime lock and development lock | No known vulnerabilities |
| Container build, installed set, `pip check`, refusals, route and profile checks | As in the table above |
| Secret scan (`detect-secrets` 1.5.0 against `.secrets.baseline`) | 18 new findings, all SHA-256 digests or commit identifiers in known fields. Each was checked and added to the baseline. The rescan of all tracked files exits 0 |
| Independent reviewer criterion | **Unverified.** No reviewer harness was supplied, so the criterion has not been run |

## Reproducible commands

Replace the placeholders in angle brackets.

```bash
# 1. Runtime environment (what the container installs)
python3.12 -m venv <runtime-venv>
<runtime-venv>/bin/pip install -r requirements.lock.txt

# 2. Development environment: tests, CI tools and models
python3.12 -m venv <dev-venv>
<dev-venv>/bin/pip install -r requirements-dev.lock.txt -r requirements-models.lock.txt
<dev-venv>/bin/python -m pytest -q -p no:cacheprovider

# 3. Audits and the licence table
<dev-venv>/bin/python -m pip_audit -r requirements.lock.txt --progress-spinner off
<dev-venv>/bin/python -m pip_audit -r requirements-dev.lock.txt --progress-spinner off
<dev-venv>/bin/python eval/licence_table.py requirements.lock.txt

# 4. Build the image from the tagged source, in an empty directory
mkdir <src-dir> && git archive v4.0.0-rc.2 | tar -x -C <src-dir>
docker build -t gds-shield:v4.0.0-rc.2 <src-dir>

# 5. Start-up refusal with no models (expect exit status 1)
docker run --rm --env-file <env-file> gds-shield:v4.0.0-rc.2

# 6. Strict default with the models mounted from outside the image
docker run -d --name gds-check -p 127.0.0.1:18080:8080 \
  -v <models-dir>:/opt/gds-models:ro -e PYTHONPATH=/opt/gds-models \
  --env-file <env-file> gds-shield:v4.0.0-rc.2
GDS_ROUTES_ENV=<env-file> PYTHONPATH=<src-dir> <dev-venv>/bin/python eval/container_routes_check.py \
  --base http://127.0.0.1:18080 --out <routes.json>
PYTHONPATH=<src-dir> <dev-venv>/bin/python eval/container_profile_check.py --base http://127.0.0.1:18080 \
  --env-file <env-file> --policy-file policy/policy-strict.yaml --expect-key-blocked yes --out <profile.json>
docker rm -f gds-check
```

`<env-file>` holds `GDS_CLIENT_API_KEY` and `GDS_ADMIN_API_KEY`, each at least 32 characters and distinct. `<models-dir>` is the directory that `scripts/provision_models.sh` fills (see [model-provisioning.md](model-provisioning.md)). Run evaluation commands from a checkout with `PYTHONPATH` set to it, because a script run from its own folder does not put the working directory on the import path.

## Known limitations and residual risks

1. **The default profile still leaves 23.24% of supported spans uncovered** on holdout v6. This is a reduction from the standard profile (32.26%), not a solution. The gap is not closed by tuning, and the frozen sets must not be tuned against.
2. **The strict profile flags more clean text than the standard profile.** It flags 16 of the 120 clean texts, against 11 for the standard profile. No clean text is blocked by policy in either profile.
3. **The enhanced configuration needs the optional model,** which is experimental, not shipped, and carries unresolved training-data terms (T-79). Its 13.65% figure must not be read as the default behaviour.
4. **Licence items are open for models and for the owner.** The French model is LGPL-LR (L-1). The German and English models have training-data terms under review (L-2). A contributor licence agreement has not been decided (L-9). The optional model's adoption has not been decided (L-7). None of these affects the image in this candidate, because the image contains no model.
5. **Licence evidence is from metadata and installed licence files,** not from a legal review. The owner's right to license the project's own code is not verified here.
6. **The container was tested on arm64 under Colima only.** No amd64 or Linux host was tested. CI runs on Ubuntu, but CI does not run the container.
7. **Model refusal output is a traceback.** A start-up with `GDS_PROFILE=ml` and a model directory exits with status 1, but the message is an unhandled traceback, not a clean error. This is open (see `docs/docker-verification.md`).
8. **The locks pin versions but not hashes.** Hash-checking installs are not in place. The three spaCy wheels are checked against SHA-256 by `scripts/provision_models.sh` and by the models lock.
9. **The locks were generated on macOS arm64 with `uv`.** The image installs them on Linux and CI installs them on Ubuntu, and both passed. A lock regenerated on another platform may differ.
10. **Inference has no timeout** in the optional model path (see `docs/optional-ml-model.md`).
11. **The reviewer harness is unverified.** No harness files were supplied. The criterion is retained as unverified until the harness is executed.
12. **The synthetic development dataset is withheld,** so the development-set results cannot be reproduced from this repository.
13. **The project instruction file in the older working copy** (outside this repository) still describes D2 as pending. This repository does not track that file. It should be updated by the owner.
14. **Single-process limits** remain: the rate limiter is in memory, and DNS rebinding is not handled by the provider allowlist (see the README).

## Not claimed

- Not production ready. Not approved for pilot or public release.
- Not GDPR compliant or certified, and this candidate does not guarantee compliance with any regulation.
- No benchmark result beyond the stored holdout v6 measurements, all labelled as synthetic data.

## Decisions needed from the owner

1. Approve merging the pull request for `v4.0.0-rc.2` into `main`, after CI passes on the release commit. Nothing has been merged.
2. Decide whether to adopt the optional model (L-7, T-79). Until then it stays experimental and off by default.
3. Decide whether to require a contributor licence agreement before outside contributions (L-9).
4. Supply the independent reviewer harness and run it, or retire the criterion.
5. Confirm that the owner holds the rights needed to license the project's code under Apache-2.0.

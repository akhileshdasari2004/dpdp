# Release notes: GDPR Shield v4.0.0-rc.1

Status: **release candidate. Not approved for production, pilot or public release.** No licence file decision has been made (D2 is open; see limitations). This release makes no compliance or certification claim. It supports control evidence; the determination is the operator's.

- Branch: `release-candidate-v4` (from `origin/main` at `d856cd6`, the merge of PR #2).
- Tag: `v4.0.0-rc.1`.
- Package version: `0.1.0`, unchanged, so the code hash stays at manifest revision 8.
- Benchmark manifest: revision 9 (`eval/benchmark_manifest.json`). Revision 8 is kept unchanged as `eval/benchmark_manifest_rev8.json`.
- Container image: `gds-shield:v4.0.0-rc.1`.

## What changed since PR #2

| Area | Change |
|---|---|
| Container | Installs the 70 pins in `requirements.lock.txt` with `--no-deps`. The three spaCy model lines (`name @ URL`) are removed first, so no model is in the image. `pip check` runs after the install. Before this, the image ran `pip install .` with unpinned lower bounds. |
| Evaluation | New untouched external holdout v6, drawn by `eval/external/openpii_acquire.py --holdout-v6`. Its byte windows and document ids were checked against every earlier sample before anything was written. |
| Documents | `docs/holdout-v6-protocol.md` (written before the sample was drawn), `docs/holdout-v6-results.md`, `docs/optional-ml-model.md`, this file. `docs/license-inventory.md` gains section 6 (the optional model) and open items L-7 and L-8. |
| Manifest | Revision 9. It adds the v6 record and the release candidate's container record. Nothing under `gds/` or `policy/` changed since revision 8. |
| Docs | Superseded notes added to earlier release documents. The README and the recruiter draft were updated. Earlier figures stay as they were measured. |

No change under `gds/`, `policy/` or the detection configuration. The behaviour of the release is the behaviour of revision 8.

## Behaviour (unchanged from PR #2)

- New stores start with the **strict** profile (`GDS_PROFILE` unset or `strict`). The **standard** profile is `GDS_PROFILE=standard`, a compatibility option.
- `GDS_PROFILE=ml` needs a local model directory (`GDS_NER_MODEL_DIR`). Without it, or with an unloadable model, the gateway refuses to start. A model that fails during a request returns 503 `detection_unavailable`, and nothing is forwarded. See `docs/optional-ml-model.md`.
- `/demo/*` exists only with `GDS_DEMO_MODE=1`.

## Measured results (holdout v6)

Measured once, under `docs/holdout-v6-protocol.md`. 600 documents (200 each in de, en, fr), 1,773 supported gold spans. Synthetic data from a public dataset. Not a production accuracy claim.

| Configuration | Profile | Precision | Recall | F1 | Whole-value leakage | Clean texts flagged (of 120) | Clean texts blocked |
|---|---|---|---|---|---|---|---|
| `gds` | standard (compatibility) | 0.533 | 0.557 | 0.545 | 32.26% | 11 | 0 |
| `gds_strict` | strict, **default** | 0.473 | 0.557 | 0.512 | 23.24% | 16 | 0 |
| `product_union` | ML, standard policy | 0.526 | 0.644 | 0.579 | 22.67% | 11 | 0 |
| `product_union_strict` | ML, strict policy (**enhanced**) | 0.475 | 0.644 | 0.547 | 13.65% | 16 | 0 |

Pre-declared criteria:

| ID | Criterion | Result |
|---|---|---|
| C1 | Default leakage within 3 points of its v5 value (23.18%) | Pass: 23.24% |
| C2 | Enhanced leakage lower than the default's | Pass: 13.65% against 23.24% |
| C3 | No clean text blocked under any configuration | Pass: 0 for all four |
| C4 | Zero shared document ids with every earlier file | Pass: zero for all six |

The default profile's leakage on v6 is within 0.06 points of v5, and the standard profile's is within 0.3 points. Strict lowers leakage by about 9 points and lowers exact precision by about 6 points. Full detail, including the comparison with v5 and what the numbers do not show: `docs/holdout-v6-results.md`.

## Verification record

| Check | Result | Evidence |
|---|---|---|
| Test suite, project environment | 360 passed, 6 skipped | run on the release branch |
| Test suite, environment built from `requirements.lock.txt` | 360 passed, 6 skipped. The lock environment imports the release code. | run on the release branch |
| Manifest consistency (code hash, detection-core hash, policy hashes, profile table) | 6 passed | `tests/test_manifest_consistency.py` |
| Image dependency check | `pip check`: no broken requirements | image build log |
| Image installed set against the lock | Identical: 70 pins. No spaCy model package present. | `docs/evidence/v6/container/pip-freeze-rc1.txt` |
| Image code and policies against the repository | Identical (hash comparison, both policy files match manifest revision 8) | this record |
| Start with no models mounted | Refused, exit status 1 (fail closed) | `docs/evidence/v6/container/startup-no-models-rc1.txt` |
| Four invalid start-up configurations | Each refused, exit status 1 | `docs/evidence/v6/container/startup-refusals-rc1.txt` |
| Strict default container, main route checks | 34 of 34 | `docs/evidence/v6/container/routes-strict-default-rc1.json` |
| Strict default container, profile checks | 4 of 4 | `docs/evidence/v6/container/profile-strict-default-rc1.json` |
| Demo container (`GDS_DEMO_MODE=1`), demo route checks | 6 of 6 | `docs/evidence/v6/container/routes-demo-rc1.json` |
| Standard profile container, profile checks | 4 of 4 | `docs/evidence/v6/container/profile-standard-rc1.json` |
| Holdout v6 pre-declared criteria | C1 to C4 pass | `docs/holdout-v6-results.md` |

The standard profile container was first started alongside the strict and demo containers. The Colima VM has 3 GiB of memory, and Docker recorded that container as OOM-killed (`OOMKilled=true`). It was run again on its own, and the result above is from that run. Each loaded container uses about 1 GB. Run containers one or two at a time on a 3 GiB VM.

## Reproducible commands

These are the commands used, with placeholders for paths. They assume the spaCy models are provisioned into a directory (see `scripts/provision_models.sh` and `docs/model-provisioning.md`).

```bash
# 1. Install the pinned environment and run the tests
pip install -r requirements.lock.txt
pip install -e . --no-deps
python -m pytest -q
python -m pytest -q tests/test_manifest_consistency.py

# 2. Build the image from this tag
docker build -t gds-shield:v4.0.0-rc.1 .

# 3. Run the gateway with the models mounted from outside the image (strict default)
docker run --rm -p 127.0.0.1:8080:8080 \
  -v <models-dir>:/opt/gds-models:ro -e PYTHONPATH=/opt/gds-models \
  --env-file <env-file> gds-shield:v4.0.0-rc.1
# <env-file> holds GDS_CLIENT_API_KEY and GDS_ADMIN_API_KEY (each at least 32 characters, distinct).

# 4. Container checks (the gateway must be running on the given port)
GDS_ROUTES_ENV=<env-file> python eval/container_routes_check.py --base http://127.0.0.1:8080 --out <out.json>
python eval/container_profile_check.py --base http://127.0.0.1:8080 --env-file <env-file> \
  --policy-file policy/policy-strict.yaml --expect-key-blocked yes --out <out.json>

# 5. Holdout v6: draw the sample (needs network access to the dataset, pinned to one revision)
python eval/external/openpii_acquire.py <data-dir> --holdout-v6

# 6. Holdout v6: score each configuration (the optional model needs torch and transformers)
PYTHONPATH=<repo> GDS_NER_MODEL_DIR=<model-dir> \
  python eval/external/run_external.py <data-dir> gds_strict holdout_v6 <out.json>
python eval/external/run_negatives.py <data-dir>/negatives.jsonl gds_strict <out.json>

# 7. Verify a stored benchmark against the manifest (requires the dataset in the tree)
python eval/reproduce.py --benchmark synthetic_v1 --profile strict
```

Note on the working copy: the release code lives in `~/Downloads/dpdp-release/repo`. A separate older folder, `~/Downloads/dpdp` (commit `6d16239`), has its own `.venv` and an older `gds/` package. Run evaluation commands from the release repository with `PYTHONPATH` set to it, as above. The model environment imports `gds` from the current directory, so running it from the older folder would test the older code.

## Known limitations and residual risks

1. **Leakage is reduced, not solved.** The default profile leaves 23.2% of supported spans uncovered on v6 (32.3% for the standard profile). The enhanced profile, with the optional model, leaves 13.7%.
2. **Precision falls under strict.** Exact precision is 0.473 under the default, against 0.533 under standard. Clean-text flags rise from 11 to 16 of 120. None is blocked.
3. **Holdout v6 is untouched but not independent of v5's decisions.** The default was chosen after v5 was measured, so v5 can no longer be used to test it. v6 is the first sample drawn after that choice. It comes from the same dataset, the same validation split and the same style of synthetic text as v4 and v5.
4. **Clean texts are reused.** The 120 clean texts were used in v4, v5 and v6. They are template-generated and not drawn from the dataset, but they have been run three times.
5. **A `LICENSE` file is present.** The Apache-2.0 text has been tracked since the initial commit (`4c3db7d`). Decision D2 is still open, and the project rules say not to add a licence file until it is decided. This release does not remove or change it. Keep it or remove it once D2 is decided (open item L-8).
6. **The optional model is not shipped and its terms are not settled.** The model is AFL-3.0. Its training-data terms are unresolved (threat T-79), and the licences of torch and transformers are not yet recorded (open item L-7). The ML profile should not be offered to anyone else until the owner decides.
7. **The reviewer harness is unverified.** No files were supplied. No commit on any branch has a file with "reviewer" in its path. The criterion is kept as unverified.
8. **The container was checked on arm64 under Colima only.** amd64 and Linux were not tested.
9. **The image includes development packages.** The lock file pins `pytest`, `pluggy` and `iniconfig`, so they are installed in the image. A runtime-only lock would remove them. That is an owner decision.
10. **The development dataset is not in this tree.** `eval/datasets/synthetic_v1.jsonl` is withheld pending publication review (41 key-shaped strings). `eval/reproduce.py --benchmark synthetic_v1` stops with `dataset_not_in_tree` here.
11. **Latency and memory figures are indicative.** They come from single runs and vary between runs on this machine.
12. **Reply scanning is not measured.** The benchmark measures input text only.
13. **Two code comments are out of date.** `gds/recognizers.py` (around lines 17 and 329) still describe the standard policy as the default. They are left unchanged so that the detection-core hash stays fixed.
14. **Stopped test containers and two images remain on the machine.** Containers from earlier checks are stopped and kept, and so are the images `gds-shield:detection-v4` and `gds-shield:v4.0.0-rc.1`. No cleanup was performed, as instructed.
15. **Disk space is tight.** About 2.6 GiB was free on the data volume during these checks.
16. **Another working copy exists.** `~/Downloads/dpdp` is an older checkout with its own environment. See the note above.

## Not claimed

- Production readiness, pilot readiness or public release readiness.
- Not claimed: GDPR compliance, certification, or any statement that the software guarantees compliance.
- Licence clearance for the models or for the project.
- Any improvement beyond the measured numbers. The default profile reduces leakage on the measured samples at a cost in precision. It has not been shown to be the right trade-off for any particular deployment.
- Accuracy on production traffic, on languages other than English, German and French, or on entity types outside the supported set.

## Decisions needed from the owner

1. Approve merging the release candidate pull request once its CI passes.
2. Decide D2 (the project licence) and whether to keep the existing `LICENSE` file (L-8).
3. Decide whether to adopt the optional model (T-79, L-7).
4. Supply the reviewer harness files, or retire the criterion.
5. Decide whether the image should install a runtime-only lock without `pytest`.

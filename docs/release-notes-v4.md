# Release notes: v4 candidate (detection profiles and container verification)

Status: candidate on PR #2 (branch `detection-v4`). Not merged. Not approved for production, pilot or public release. The
project's licence is not decided (D2). This release makes no compliance or certification claim.

> **Superseded, 2026-12-28.** The release candidate is now `v4.0.0-rc.1`; see [release-notes-v4.0.0-rc.1.md](release-notes-v4.0.0-rc.1.md). Two statements above are wrong: a `LICENSE` file (Apache-2.0 text) has been tracked since the initial commit `4c3db7d`, and decision D2 is still open. The container was later rebuilt from the lock file. The figures in this document are unchanged.

## Highlights

- **The strict profile is the default** for a new store. The standard profile is kept as `GDS_PROFILE=standard`.
- **The optional ML profile refuses to start without its model.** A configured model is never silently ignored, and a model
  that fails while a request is being analysed refuses that request.
- **Demo routes exist only in demo mode.** They were registered in developer mode, which broke the rule that only the routes in
  architecture section 3.1 exist.
- **Model provisioning** installs the three pinned spaCy models after SHA-256 checks. The image still contains no models.
- **Benchmark manifest revision 8.** Revision 7 is kept unchanged. `eval/reproduce.py` takes `--profile`, and its default is
  unchanged, so historical records still reproduce with their original command.
- **Holdout v5** was measured once, and the final code reproduced its records identically.

## Behaviour changes

Read these before upgrading.

1. **New stores start with the strict policy.** An existing store keeps the policy it was given. At start-up the gateway logs
   a warning when that stored policy differs from the selected profile.
2. **Strict blocks low-entropy credential-shaped strings.** The standard profile forwards them.
3. **Strict masks organisations, SIREN, SIRET and BIC.** The standard profile allows them.
4. **Strict scans provider replies** for names, places and organisations, and masks what it finds. The standard profile does not
   scan replies for those types.
5. **Strict masks uncertain number candidates.** Card-length digit runs that fail the Luhn check, and phone-shaped numbers that
   fail validation, are masked as `UNVALIDATED_NUMBER` and `UNVALIDATED_PHONE`. They are never blocked. On the 120 clean texts,
   16 are flagged under strict and 11 under standard, and none is blocked under either.
6. **`/demo/*` returns 404 outside demo mode.** This changes developer-mode behaviour, which earlier returned 200 for
   `GET /demo/scenarios`.
7. **Start-up is refused** when `GDS_PROFILE` is unknown, when `GDS_PROFILE=ml` has no model directory, when a model directory is
   set with a profile other than `ml`, when the ML profile has no attached model, or when the model cannot load.
8. **Policy header comments changed** in `policy/policy.yaml` and `policy/policy-strict.yaml`. The parsed rules are identical to
   the previous revision (checked). Their SHA-256 values changed, and revision 8 records the new values.

## Upgrade steps

```bash
# Set the profile explicitly so the choice is recorded in your deployment.
export GDS_PROFILE=strict        # or: standard

# Check the start-up log for a warning that the stored policy differs from the profile.
```

To move an existing store to the strict policy, replace the stored policy. Older versions are kept. The command is in
[detection-profiles.md](detection-profiles.md#existing-deployments).

## Measured results

Holdout v5: 600 documents, 1,514 supported gold spans. Whole-value leakage is the share of supported spans not covered by one
prediction. Metrics are on synthetic and development data, and they are not a production accuracy claim.

| Profile | Precision | Recall | F1 | Whole-value leakage | Clean texts flagged (of 120) | Clean texts blocked |
|---|---|---|---|---|---|---|
| standard | 0.572 | 0.553 | 0.562 | 32.6% | 11 | 0 |
| strict (default) | 0.464 | 0.553 | 0.504 | 23.2% | 16 | 0 |
| ml, standard policy | 0.556 | 0.635 | 0.593 | 23.8% | 11 | 0 |
| ml with strict policy | 0.464 | 0.635 | 0.536 | 14.5% | 16 | 0 |

The strict profile's lower leakage comes from masks on card-length and phone-shaped numbers that fail validation. On this
holdout those masks have the same length as the gold spans they cover. The benchmark's typed matching does not credit them,
because their labels differ from the gold types, so exact recall is the same under both profiles. Full analysis, including
the v4 holdout and the development split: [benchmark-comparison-v4.md](benchmark-comparison-v4.md).

## Verification performed

| Check | Result | Record |
|---|---|---|
| Test suite, project environment | 360 passed, 6 skipped | run on 2026-12-28 |
| Test suite, environment built from `requirements.lock.txt` | 360 passed, 6 skipped | run on 2026-12-28 |
| Container, strict default, main route checks | 34 of 34 | `docs/evidence/v4/container/routes-strict-default-2026-12-28.json` |
| Container, strict default, profile probes | 4 of 4 | `docs/evidence/v4/container/profile-strict-default-2026-12-28.json` |
| Container, standard option, profile probes | 4 of 4 | `docs/evidence/v4/container/profile-standard-2026-12-28.json` |
| Container, demo mode, demo route checks | 6 of 6 | `docs/evidence/v4/container/routes-demo-2026-12-28.json` |
| Container, four invalid start-up configurations | each refused with exit status 1 | `docs/evidence/v4/container/startup-refusals-2026-12-28.txt` |
| Holdout v5, reproduction from final code | metric records identical for four systems and four clean-text runs | `docs/evidence/v5/reproduction-2026-12-28/` |
| Manifest consistency (code hash, detection-core hash, policy hashes, profile table) | 6 tests pass | `tests/test_manifest_consistency.py` |
| Container package set | recorded | `docs/evidence/v4/container/pip-freeze-image-2026-12-28.txt` |

**How the container was checked.** The image `gds-shield:detection-v4` was built on 2026-12-28, before the default change. It was not rebuilt from the
final commit, because the free disk space on this machine (about 1 GB) is too small for a full dependency download. For these
checks the final `gds/` and `policy/` directories were mounted over the image's copies, the models were mounted read-only from
outside the image, and the container's loaded code was confirmed to be `/app/gds/config.py`. The package set the image runs is
the one in the pip freeze above.

The four invalid start-up configurations were run with the image: an ML profile with no model directory, an ML profile with a
model directory that does not exist, an unknown profile, and a model directory with the strict default. Each exited with status 1
and a message that names the problem.

## Residual risks and open items

1. **The container was not rebuilt from the final commit.** The checks used the final code mounted over the earlier image.
   A rebuild is needed before any release. It needs more free disk space than this machine has now.
2. **The container's dependencies differ from `requirements.lock.txt`.** The Dockerfile runs `pip install .`, which resolves
   unpinned lower bounds, so the image does not use the lock file. Nine packages differ (fastapi 0.169.1 in the image against
   0.168.4 in the lock, and annotated-types, httpcore2, httpx2, pygments, python-dotenv, regex, smart-open and typer). The
   proposed fix is to install from the lock file in the Dockerfile and rebuild. This changes what the container runs, so it needs
   explicit approval.
3. **Holdout v5 is no longer an independent check.** It was used to choose the default profile. Any further claim about the default
   needs a new holdout.
4. **The leakage blocker is reduced, not resolved.** Under the default, 23.2% of supported spans on holdout v5 are not covered
   by one prediction. With the optional model, the figure is 14.5%.
5. **The optional model is not shipped and has unresolved terms.** It needs torch and transformers, which are outside the
   preferred stack. Its licence is AFL-3.0, and the training-data terms are unresolved (threat T-79). Counsel review items L-1
   (`fr_core_news_md`, LGPL-LR) and L-2 (OntoNotes and TIGER terms) apply to any image that contains a model.
6. **Unsupported entity types are not scored.** 1,842 gold spans in the holdout have types the harness does not score. The frozen
   configuration covers 478 of them with some prediction.
7. **The reviewer harness was not found.** The two files named in `docs/acceptance-report-v2.md` (`gds_reviewer_smoke.py` and
   `gds_reviewer_baseline.json`) appear in no tracked file, in no commit's file list, and in no Spotlight search. The criterion is
   retained as **unverified**. No reviewer result exists.
8. **The development dataset is not in this tree.** `eval/datasets/synthetic_v1.jsonl` is withheld pending publication review, so
   `eval/reproduce.py --benchmark synthetic_v1` stops with `dataset_not_in_tree` here. The publication review also lists 41
   key-shaped strings in that dataset that must be resolved.
9. **Not tested on amd64 or Linux.** All container checks ran on arm64 under Colima.
10. **Two code comments are out of date.** `gds/recognizers.py` (around lines 17 and 329) still describes the standard policy as the
    default. They are left unchanged, so the detection-core hash that revision 8 records stays fixed. Fix them in the next revision.
11. **Strict reply scanning is not measured.** The benchmark measures input text only.
12. **Clean-text false positives.** Strict flags 16 of 120 clean texts, against 11 under standard. The extra five are phone-shaped
    numbers that fail validation.
13. **Licence.** Decision D2 is open, so the project has no licence file and is not approved for distribution.
14. **PR #2 has not been merged.** CI must pass on the final commit first, and the owner has not yet approved the merge.

## Not claimed

- Production readiness, pilot readiness or public release readiness.
- Not claimed: GDPR compliance, certification, or any statement that the software guarantees compliance. The software supports control
  evidence. The determination is the operator's.
- Accuracy beyond the measured synthetic and development data.
- Any number that is not in a stored record in this repository.
- Behaviour on amd64 or Linux.

## Open decisions for the owner

1. Approve or refuse the merge of PR #2 once CI passes on the final commit.
2. Approve the Dockerfile change to install from `requirements.lock.txt`, followed by a rebuild.
3. Choose whether to rebuild the image now, which needs more free disk space, or after cleanup of the Colima VM (about 2.6 GB).
4. Decide on the optional model: approval for torch and the T-79 review, or keep it out of the supported profiles.
5. Supply the reviewer harness files, or retire the criterion.
6. Decide the licence (D2).

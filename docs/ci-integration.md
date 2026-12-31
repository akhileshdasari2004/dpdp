# Privacy quality gates in CI

A gate measures a policy on labelled data and fails the pipeline when the result breaks your criteria.

## Commands and exit codes

```bash
gdpr-shield policy validate policy/policy-strict.yaml
gdpr-shield evaluate --policy policy/policy-strict.yaml --out reports/evaluation.json
gdpr-shield check --criteria eval/gates/regression.yaml --policy policy/policy-strict.yaml --report reports/gate.json
```

| Exit code | Meaning |
|---|---|
| 0 | Passed |
| 1 | Failed: at least one criterion not met |
| 2 | Wrong usage, unreadable or invalid criteria or policy |
| 3 | Not evaluated: no data for a criterion, missing or mismatched baseline, unreadable dataset, no checks defined, no overall leakage limit or baseline, or a monitor-mode policy |

A gate that cannot be evaluated never exits 0.

## Criteria file

```yaml
dataset: synthetic_compare_v1        # or a path to your own JSONL, relative to this file
overall:
  max_any_leakage: 0.19              # share of labelled values that survive in any part
  min_recall: 0.80                   # relaxed recall (overlap of at least 0.5)
  max_over_redaction: 0.065
entities:
  EMAIL_ADDRESS: {max_any_leakage: 0.0}
languages:
  de: {max_any_leakage: 0.21}
baseline:
  file: baseline_strict.json         # written by `gdpr-shield evaluate --out`
  max_any_leakage_increase: 0.0
  max_recall_drop: 0.0
  max_over_redaction_increase: 0.005
```

Also available: `max_whole_value_leakage`, `max_character_leakage`, `min_precision`.

The file must set an overall `max_..._leakage` limit or a `baseline`. Recall and precision count values that are detected
and then allowed through, so on their own they would pass a policy that allows everything.

`eval/gates/regression.yaml` is a regression floor set just under what the strict policy measured when it was
written. Passing it means "no worse than then". `eval/gates/target.yaml` is a stricter goal that the detectors do
not meet today, so it fails.

## Your own data

One JSON object per line. Offsets are Unicode code points. Use synthetic or properly authorised data only; reports
contain metrics and hashes, never text.

```json
{"language": "en", "text": "Mail ab@example.org", "spans": [{"type": "EMAIL_ADDRESS", "start": 5, "end": 19}]}
```

Record a new baseline whenever the dataset changes; a baseline from a different dataset hash is refused.

## GitHub Actions

[`.github/workflows/privacy-gate.yml`](../.github/workflows/privacy-gate.yml) validates the policies, evaluates,
runs the gate, then runs it again on a deliberately weakened policy and requires exit code 1. The commands were run
locally; see the test record for whether the workflow itself has run on GitHub.

To use it from another repository, check out this repository at a pinned commit in your pipeline and install it with
`pip install -e .` after the lock files (the built-in profiles are read from the checkout). Keep your policy and
criteria files in your own repository and pass their paths to the same commands.

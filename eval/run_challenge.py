"""Run the challenge dataset: detection, provider-input leakage, blocking, benign block rate and latency.

Builds on eval/run_heldout.py (metrics, leakage and negative false positives use the same definitions). Adds:
- policy outcomes per document: forwarded, masked, blocked (enforce mode), and the benign block rate;
- detection latency p50 and p95 for a single analyze call per document, measured after a warm-up pass;
- the manifest hash is verified first, so a changed dataset is refused.

Output contains counts, rates and timings only. It never writes document text.
Usage: python eval/run_challenge.py --dataset eval/datasets/challenge_v1.jsonl \
           --manifest eval/datasets/challenge_v1_MANIFEST.json --out docs/results/challenge_v1_<date>.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

from gds.detection import Detector  # noqa: E402
from gds.evaluation import load_dataset, run_evaluation  # noqa: E402
from gds.policy import decide, parse_policy_yaml  # noqa: E402
from run_heldout import measure_leakage, negative_false_positives  # noqa: E402


def _percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return round(ordered[index], 2)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--policy", type=Path, default=ROOT / "policy" / "policy.yaml")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    policy, policy_sha = parse_policy_yaml(args.policy.read_text(encoding="utf-8"))
    detector = Detector()
    allow = policy.normalised_allow_list()
    run = run_evaluation(
        detector, args.dataset, args.manifest, policy.min_score, allow, policy.entity_min_scores,
    )
    docs = load_dataset(args.dataset)

    # Warm-up, then time one analyze call per document (the same call the gateway makes).
    for doc in docs[:10]:
        detector.analyze(doc["text"], doc["language"], min_score=policy.min_score, allow_list=allow,
                         thresholds=policy.entity_min_scores)
    latencies: list[float] = []
    forwarded = blocked = masked_only = 0
    negatives_total = negatives_blocked = 0
    per_language_blocked: dict[str, int] = {}
    for doc in docs:
        started = time.perf_counter()
        found = detector.analyze(doc["text"], doc["language"], min_score=policy.min_score, allow_list=allow,
                                 thresholds=policy.entity_min_scores)
        latencies.append((time.perf_counter() - started) * 1000)
        decision = decide(found, policy)
        if decision.blocked:
            blocked += 1
            per_language_blocked[doc["language"]] = per_language_blocked.get(doc["language"], 0) + 1
        else:
            forwarded += 1
            if decision.action_counts.get("mask", 0):
                masked_only += 1
        if not doc["spans"]:
            negatives_total += 1
            negatives_blocked += int(decision.blocked)

    leakage = measure_leakage(detector, docs, policy)
    negatives = negative_false_positives(detector, docs, policy)
    sensitive_gold = sum(v["sensitive_gold"] for v in leakage["per_type"].values())
    leaked_total = sum(v["leaked"] for v in leakage["per_type"].values())

    result = {
        "dataset_name": run["dataset_name"],
        "dataset_sha256": run["dataset_sha256"],
        "policy_sha256": policy_sha,
        "policy_mode": policy.mode,
        "code_sha256_note": "see eval/benchmark_manifest.json for the code hash the tool was run against",
        "environment": run["environment"],
        "documents": len(docs),
        "detection": run["metrics"],
        "leakage": {
            "fixed_denominator_sensitive_gold": sensitive_gold,
            "leaked": leaked_total,
            "leak_rate": round(leaked_total / sensitive_gold, 4) if sensitive_gold else None,
            "per_type": leakage["per_type"],
            "per_language": leakage["per_language"],
            "per_kind": leakage.get("per_kind", {}),
            "definition": leakage["definition"],
        },
        "provider_forwarding": {
            "forwarded_documents": forwarded,
            "forwarded_with_masking": masked_only,
            "blocked_documents": blocked,
            "blocked_by_language": per_language_blocked,
        },
        "benign": {
            "negative_documents": negatives_total,
            "negative_documents_blocked": negatives_blocked,
            "benign_block_rate": round(negatives_blocked / negatives_total, 4) if negatives_total else None,
            "false_detections": negatives,
        },
        "latency_ms_per_document": {
            "n": len(latencies),
            "p50": _percentile(latencies, 50),
            "p95": _percentile(latencies, 95),
            "mean": round(statistics.fmean(latencies), 2),
        },
        "dataset_file_sha256": hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    m = run["metrics"]["exact"]["micro"]
    print(f"exact P={m['precision']} R={m['recall']} F1={m['f1']} | leak={leaked_total}/{sensitive_gold} "
          f"| blocked={blocked}/{len(docs)} | benign block={negatives_blocked}/{negatives_total} "
          f"| p50={result['latency_ms_per_document']['p50']}ms p95={result['latency_ms_per_document']['p95']}ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

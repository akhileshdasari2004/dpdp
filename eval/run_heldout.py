"""Run detection metrics and provider-input leakage on a frozen synthetic dataset.

Two separate measurements, reported separately:

1. Detection quality (precision, recall, F1 per language and per entity type; exact and lenient IoU >= 0.5), via
   gds.evaluation.run_evaluation. The manifest hash is verified first, so a changed dataset is refused.

2. Provider-input leakage. For each gold span whose policy action is mask or block (i.e. "sensitive"), the value
   is checked against the text the gateway would forward to a provider after policy and masking. A span counts as
   leaked if its exact text still appears in that forwarded text. A document the policy blocks forwards nothing.
   Allowed entity types (for example ORGANIZATION under the default policy) are not counted as sensitive.

Negative documents (no gold spans) are used only to count false detections per type.

Output contains metrics and counts only. It never writes document text.
Usage: python eval/run_heldout.py --dataset eval/datasets/heldout_v1.jsonl \
           --manifest eval/datasets/heldout_v1_MANIFEST.json --out docs/results/heldout_v1_baseline.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gds.detection import ENTITIES, Detector  # noqa: E402
from gds.evaluation import load_dataset, run_evaluation  # noqa: E402
from gds.masking import RequestMap  # noqa: E402
from gds.policy import decide, parse_policy_yaml  # noqa: E402


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def measure_leakage(detector: Detector, docs: list[dict], policy) -> dict:
    allow = policy.normalised_allow_list()
    per_type: dict[str, dict[str, int]] = defaultdict(lambda: {"sensitive_gold": 0, "leaked": 0})
    per_language: dict[str, dict[str, int]] = defaultdict(lambda: {"sensitive_gold": 0, "leaked": 0})
    per_kind: dict[str, dict[str, int]] = defaultdict(lambda: {"sensitive_gold": 0, "leaked": 0})
    blocked_docs = forwarded_docs = 0
    for doc in docs:
        if not doc["spans"]:
            continue
        found = detector.analyze(
            doc["text"], doc["language"], min_score=policy.min_score, allow_list=allow,
            thresholds=policy.entity_min_scores,
        )
        decision = decide(found, policy)
        if decision.blocked:
            blocked_docs += 1
            forwarded = None  # nothing leaves the gateway
        else:
            forwarded_docs += 1
            to_mask = [det for det, action in decision.actions if action == "mask"]
            forwarded = RequestMap().mask(doc["text"], to_mask) if policy.mode == "enforce" else doc["text"]
        for span in doc["spans"]:
            if policy.action_for(span["type"]) == "allow":
                continue
            value = doc["text"][span["start"] : span["end"]]
            leaked = forwarded is not None and value in forwarded
            for bucket in (per_type[span["type"]], per_language[doc["language"]], per_kind[doc["kind"]]):
                bucket["sensitive_gold"] += 1
                bucket["leaked"] += int(leaked)

    def summarise(buckets: dict[str, dict[str, int]]) -> dict[str, dict[str, object]]:
        return {
            key: {**counts, "leak_rate": _rate(counts["leaked"], counts["sensitive_gold"])}
            for key, counts in sorted(buckets.items())
        }

    total = {"sensitive_gold": 0, "leaked": 0}
    for counts in per_type.values():
        total["sensitive_gold"] += counts["sensitive_gold"]
        total["leaked"] += counts["leaked"]
    supported = {k: v for k, v in per_type.items() if k in ENTITIES}
    unsupported = {k: v for k, v in per_type.items() if k not in ENTITIES}
    sup_total = sum(v["sensitive_gold"] for v in supported.values())
    sup_leak = sum(v["leaked"] for v in supported.values())
    uns_total = sum(v["sensitive_gold"] for v in unsupported.values())
    uns_leak = sum(v["leaked"] for v in unsupported.values())
    return {
        "definition": (
            "leaked = gold value text still present verbatim in the text forwarded to the provider after masking; "
            "blocked documents forward nothing; ORGANIZATION and other allow-action types are excluded"
        ),
        "overall": {**total, "leak_rate": _rate(total["leaked"], total["sensitive_gold"])},
        "supported_by_detector": {"sensitive_gold": sup_total, "leaked": sup_leak,
                                  "leak_rate": _rate(sup_leak, sup_total)},
        "unsupported_by_detector": {"sensitive_gold": uns_total, "leaked": uns_leak,
                                    "leak_rate": _rate(uns_leak, uns_total)},
        "per_type": summarise(per_type),
        "per_language": summarise(per_language),
        "per_document_kind": summarise(per_kind),
        "documents_blocked_by_policy": blocked_docs,
        "documents_forwarded": forwarded_docs,
    }


def negative_false_positives(detector: Detector, docs: list[dict], policy) -> dict:
    allow = policy.normalised_allow_list()
    by_type: dict[str, int] = defaultdict(int)
    documents_with_any = 0
    negatives = [d for d in docs if not d["spans"]]
    for doc in negatives:
        found = detector.analyze(
            doc["text"], doc["language"], min_score=policy.min_score, allow_list=allow,
            thresholds=policy.entity_min_scores,
        )
        if found:
            documents_with_any += 1
        for det in found:
            by_type[det.entity_type] += 1
    return {
        "negative_documents": len(negatives),
        "documents_with_any_detection": documents_with_any,
        "false_detections_by_type": dict(sorted(by_type.items())),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--policy", type=Path, default=ROOT / "policy" / "policy.yaml")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    policy, policy_sha = parse_policy_yaml(args.policy.read_text(encoding="utf-8"))
    detector = Detector()
    run = run_evaluation(
        detector, args.dataset, args.manifest, policy.min_score,
        policy.normalised_allow_list(), policy.entity_min_scores,
    )
    docs = load_dataset(args.dataset)
    leakage = measure_leakage(detector, docs, policy)
    negatives = negative_false_positives(detector, docs, policy)
    result = {
        "dataset_name": run["dataset_name"],
        "dataset_sha256": run["dataset_sha256"],
        "policy_sha256": policy_sha,
        "policy_mode": policy.mode,
        "environment": run["environment"],
        "detection": run["metrics"],
        "leakage": leakage,
        "negatives": negatives,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

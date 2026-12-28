"""How much wider than the gold span is the prediction that counts as covering it?

The leakage metric in run_external.py counts a supported gold span as covered when any prediction contains it, with no
limit on size. A wide mask therefore counts as protection. This script measures how wide the covering predictions are,
using the harness's own definitions (gold_spans, covered and the detector classes), so the numbers come from the same
spans as the benchmark. It is read-only on the data and writes one JSON summary.

Usage (from the repository root; the ML systems need GDS_NER_MODEL_DIR and the environment with torch):
  .venv/bin/python eval/external/mask_width.py <data_dir> <system> <split> <out.json>
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_external as H  # noqa: E402  (same definitions as the benchmark)


def _quantile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(q * (len(ordered) - 1)))], 3)


def analyse(data_dir: Path, system: str, split: str) -> dict:
    docs = [json.loads(line) for line in (data_dir / f"openpii_{split}.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()]
    detector = {"gds": H.GdsDetector, "gds_strict": H.GdsStrictDetector,
                "product_union_strict": H.ProductUnionStrict}[system]()
    gold_total = covered_total = only_uncertain = 0
    ratios_covered: list[float] = []
    ratios_only_uncertain: list[float] = []
    gold_types_only_uncertain: Counter = Counter()
    uncertain_labels_only_uncertain: Counter = Counter()
    uncertain_predicted = uncertain_same_boundary_as_gold = 0
    for doc in docs:
        gold, _ = H.gold_spans(doc)
        predicted = detector.analyze(doc["text"], doc["language"])
        for p in predicted:
            if p.entity_type.startswith("UNVALIDATED_"):
                uncertain_predicted += 1
                if any(g[1] == p.start and g[2] == p.end for g in gold):
                    uncertain_same_boundary_as_gold += 1
        for g in gold:
            gold_total += 1
            covering = [p for p in predicted if p.start <= g[2] and g[1] <= p.end]
            if not covering:
                continue
            covered_total += 1
            length = max(1, g[2] - g[1])
            narrowest = min(covering, key=lambda p: p.end - p.start)
            ratio = (narrowest.end - narrowest.start) / length
            ratios_covered.append(ratio)
            if all(p.entity_type.startswith("UNVALIDATED_") for p in covering):
                only_uncertain += 1
                ratios_only_uncertain.append(ratio)
                gold_types_only_uncertain[g[0]] += 1
                for p in covering:
                    uncertain_labels_only_uncertain[p.entity_type] += 1
    return {
        "system": system,
        "split": split,
        "documents": len(docs),
        "supported_gold_spans": gold_total,
        "covered_by_containment": covered_total,
        "covered_only_by_uncertain_candidates": only_uncertain,
        "gold_types_of_those_spans": dict(gold_types_only_uncertain.most_common()),
        "uncertain_labels_covering_those_spans": dict(uncertain_labels_only_uncertain.most_common()),
        "uncertain_predictions": uncertain_predicted,
        "uncertain_predictions_with_the_exact_boundary_of_a_gold_span": uncertain_same_boundary_as_gold,
        "covering_span_to_gold_length_ratio_all_covered": {
            "median": round(statistics.median(ratios_covered), 3) if ratios_covered else None,
            "p90": _quantile(ratios_covered, 0.9),
            "share_more_than_twice_gold": round(sum(r > 2 for r in ratios_covered) / len(ratios_covered), 4)
            if ratios_covered else None,
        },
        "covering_span_to_gold_length_ratio_uncertain_only": {
            "median": round(statistics.median(ratios_only_uncertain), 3) if ratios_only_uncertain else None,
            "p90": _quantile(ratios_only_uncertain, 0.9),
            "share_more_than_twice_gold": round(sum(r > 2 for r in ratios_only_uncertain) / len(ratios_only_uncertain), 4)
            if ratios_only_uncertain else None,
        },
    }


def main() -> int:
    data_dir, system, split, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4])
    result = analyse(data_dir, system, split)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

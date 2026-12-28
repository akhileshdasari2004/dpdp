"""Measure the shipped detector with the standard policy: blocking rate, benign blocks and latency.

Usage: python eval/external/product_check.py <jsonl> <out.json>
GDS_NER_MODEL_DIR enables the optional model. Counts only; no text is written to the output.
"""

from __future__ import annotations

import json
import os
import resource
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from gds.detection import Detector  # noqa: E402
from gds.policy import decide, parse_policy_yaml  # noqa: E402


def main(corpus: Path, out: Path) -> None:
    ner = None
    if os.environ.get("GDS_NER_MODEL_DIR"):
        from gds.ner_model import NerModel
        ner = NerModel(os.environ["GDS_NER_MODEL_DIR"])
    detector = Detector(ner_model=ner)
    policy, _ = parse_policy_yaml((ROOT / "policy" / "policy.yaml").read_text(encoding="utf-8"))
    docs = [json.loads(line) for line in corpus.read_text(encoding="utf-8").splitlines() if line.strip()]
    blocked = 0
    blocked_by_type: dict[str, int] = {}
    latencies = []
    for doc in docs:
        started = time.perf_counter()
        found = detector.analyze(doc["text"], doc["language"], min_score=policy.min_score,
                                 allow_list=policy.normalised_allow_list(), thresholds=policy.entity_min_scores,
                                 strict_credentials=policy.strict_credentials)
        decision = decide(found, policy)
        latencies.append((time.perf_counter() - started) * 1000)
        if decision.blocked:
            blocked += 1
            for t in decision.entity_counts:
                if policy.action_for(t) == "block":
                    blocked_by_type[t] = blocked_by_type.get(t, 0) + 1
    result = {
        "documents": len(docs),
        "documents_blocked_by_policy": blocked,
        "blocking_rate": round(blocked / len(docs), 4),
        "blocked_documents_by_block_type": dict(sorted(blocked_by_type.items())),
        "latency_ms": {"p50": round(statistics.median(latencies), 2),
                       "p95": round(sorted(latencies)[int(0.95 * (len(latencies) - 1))], 2)},
        "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024), 1),
        "ner_model_enabled": ner is not None,
    }
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

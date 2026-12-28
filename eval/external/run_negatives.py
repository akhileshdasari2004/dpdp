"""Run a detector over the clean negative corpus and report false-positive masking and benign blocks.

Usage: python eval/external/run_negatives.py <negatives.jsonl> <system> <out.json>
Systems that wrap the production detector (gds, gds_strict, product_union, product_union_strict) take their policy
file and detection flags from the policy, as the gateway does: policy/policy.yaml for the standard profile and
policy/policy-strict.yaml for the strict profile. Other systems only report findings.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval" / "external"))

from run_external import (GdsDetector, GdsStrictDetector, Hybrid, HybridUnion, NerOnly, ProductUnion,  # noqa: E402
                          ProductUnionStrict, VanillaPresidio)

SYSTEMS = {"gds": GdsDetector, "presidio": VanillaPresidio, "ner": NerOnly, "hybrid": Hybrid,
           "hybrid_union": HybridUnion, "product_union": ProductUnion,
           "gds_strict": GdsStrictDetector, "product_union_strict": ProductUnionStrict}
POLICY_SYSTEMS = {"gds": "policy.yaml", "product_union": "policy.yaml",
                  "gds_strict": "policy-strict.yaml", "product_union_strict": "policy-strict.yaml"}


def main(corpus: Path, system: str, out: Path) -> None:
    docs = [json.loads(line) for line in corpus.read_text(encoding="utf-8").splitlines() if line.strip()]
    detector = SYSTEMS[system]()
    policy = None
    if system in POLICY_SYSTEMS:
        from gds.policy import decide, parse_policy_yaml
        policy, _ = parse_policy_yaml((ROOT / "policy" / POLICY_SYSTEMS[system]).read_text(encoding="utf-8"))
    flagged, blocked, by_type, by_language = 0, 0, Counter(), Counter()
    flagged_docs = []
    for doc in docs:
        if policy is not None:
            found = detector.detector.analyze(
                doc["text"], doc["language"], min_score=policy.min_score,
                allow_list=policy.normalised_allow_list(), thresholds=policy.entity_min_scores,
                strict_credentials=policy.strict_credentials, uncertain=policy.uncertain_detections)
            decision = decide(found, policy)
            if decision.blocked:
                blocked += 1
        else:
            found = detector.analyze(doc["text"], doc["language"])  # a list of spans with entity_type
        if found:
            flagged += 1
            by_language[doc["language"]] += 1
            for d in found:
                by_type[d.entity_type] += 1
            flagged_docs.append({"uid": doc["uid"], "types": sorted({d.entity_type for d in found})})
    has_policy = policy is not None
    result = {
        "system": system,
        "policy_file": POLICY_SYSTEMS.get(system),
        "documents": len(docs),
        "documents_with_any_supported_finding": flagged,
        "false_positive_masking_rate": round(flagged / len(docs), 4),
        "documents_blocked_by_policy": blocked if has_policy else None,
        "benign_block_rate": round(blocked / len(docs), 4) if has_policy else None,
        "findings_by_type": dict(by_type),
        "documents_flagged_by_language": dict(by_language),
        "flagged_document_ids": flagged_docs,
    }
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(system, "negatives", len(docs), "flagged", flagged, "rate", result["false_positive_masking_rate"],
          "blocked", result["documents_blocked_by_policy"])


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))

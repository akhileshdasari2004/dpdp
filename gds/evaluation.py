"""Evaluation lab: runs detection on the committed synthetic dataset and scores it against gold spans.

Scores are only meaningful for the synthetic dataset named in the run record. The record stores the
dataset hash, seed, policy version and environment. It never stores document text.
"""

from __future__ import annotations

import hashlib
import json
import platform
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from gds.detection import Detector

IOU_THRESHOLD = 0.5
Span = tuple[str, int, int]  # (entity type, start, end)


def _new_counts() -> dict[str, int]:
    return {"gold": 0, "predicted": 0, "tp_exact": 0, "tp_lenient": 0}


def _iou(a: tuple[int, int], b: tuple[int, int]) -> float:
    inter = max(0, min(a[1], b[1]) - max(a[0], b[0]))
    union = (a[1] - a[0]) + (b[1] - b[0]) - inter
    return inter / union if union else 0.0


def _lenient_matches(gold: list[Span], predicted: list[Span]) -> int:
    """One-to-one matching: same type and IoU >= threshold.

    Each gold span takes the still-unmatched prediction with the highest IoU, so one prediction
    can never count for two gold spans. This is greedy, not an optimal assignment.
    """
    left = list(predicted)
    matches = 0
    for g_type, g_start, g_end in gold:
        best_index, best_iou = -1, 0.0
        for index, (p_type, p_start, p_end) in enumerate(left):
            if p_type != g_type:
                continue
            overlap = _iou((g_start, g_end), (p_start, p_end))
            if overlap >= IOU_THRESHOLD and overlap > best_iou:
                best_index, best_iou = index, overlap
        if best_index >= 0:
            matches += 1
            left.pop(best_index)
    return matches


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def _prf(counts: dict[str, int], lenient: bool) -> dict[str, Any]:
    tp = counts["tp_lenient" if lenient else "tp_exact"]
    gold = counts["gold"]
    predicted = counts["predicted"]
    precision = tp / predicted if predicted else None
    recall = tp / gold if gold else None
    if not gold:
        f1 = None  # no gold spans: F1 is undefined and the type is not "supported"
    elif not predicted:
        # Gold spans exist but nothing was predicted: precision is undefined and recall is 0,
        # so F1 is 0. The type must still count toward macro-F1 (it was silently skipped before).
        f1 = 0.0
    elif precision + recall == 0:
        f1 = 0.0
    else:
        f1 = 2 * precision * recall / (precision + recall)
    return {
        "gold": gold,
        "predicted": predicted,
        "true_positive": tp,
        "precision": _round(precision),
        "recall": _round(recall),
        "f1": _round(f1),
    }


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return round(ordered[index], 3)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_dataset(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def run_evaluation(
    detector: Detector,
    dataset_path: Path,
    manifest_path: Path,
    min_score: float,
    allow_list: frozenset[str],
    thresholds: dict[str, float] | None = None,
) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    actual_sha = _sha256_file(dataset_path)
    if actual_sha != manifest["sha256"]:
        raise ValueError("dataset hash does not match MANIFEST.json")

    docs = load_dataset(dataset_path)
    per_type: dict[str, dict[str, int]] = defaultdict(_new_counts)
    per_lang: dict[str, dict[str, int]] = defaultdict(_new_counts)
    latencies: list[float] = []

    for doc in docs:
        language = doc["language"]
        gold: list[Span] = [(s["type"], s["start"], s["end"]) for s in doc["spans"]]
        started = time.perf_counter()
        found = detector.analyze(
            doc["text"], language, min_score=min_score, allow_list=allow_list, thresholds=thresholds
        )
        latencies.append((time.perf_counter() - started) * 1000)
        predicted: list[Span] = [(d.entity_type, d.start, d.end) for d in found]

        for entity in {span[0] for span in gold} | {span[0] for span in predicted}:
            g_type = [s for s in gold if s[0] == entity]
            p_type = [s for s in predicted if s[0] == entity]
            exact = sum((Counter(g_type) & Counter(p_type)).values())
            lenient = _lenient_matches(g_type, p_type)
            for bucket in (per_type[entity], per_lang[language]):
                bucket["gold"] += len(g_type)
                bucket["predicted"] += len(p_type)
                bucket["tp_exact"] += exact
                bucket["tp_lenient"] += lenient
        per_lang[language]  # ensure the language appears even with no spans

    micro = _new_counts()
    for counts in per_type.values():
        for key in micro:
            micro[key] += counts[key]
    supported = [t for t, c in per_type.items() if c["gold"] > 0]
    macro_exact = [f for t in supported if (f := _prf(per_type[t], False)["f1"]) is not None]
    macro_lenient = [f for t in supported if (f := _prf(per_type[t], True)["f1"]) is not None]

    metrics = {
        "exact": {
            "micro": _prf(micro, False),
            "macro_f1": _round(statistics.fmean(macro_exact)) if macro_exact else None,
        },
        "lenient_iou_0_5": {
            "micro": _prf(micro, True),
            "macro_f1": _round(statistics.fmean(macro_lenient)) if macro_lenient else None,
        },
        "per_type": {
            t: {"exact": _prf(c, False), "lenient_iou_0_5": _prf(c, True)} for t, c in sorted(per_type.items())
        },
        "per_language": {
            lang: {"exact": _prf(c, False), "lenient_iou_0_5": _prf(c, True)}
            for lang, c in sorted(per_lang.items())
        },
        "latency_ms": {
            "p50": _percentile(latencies, 50),
            "p95": _percentile(latencies, 95),
            "mean": round(statistics.fmean(latencies), 3) if latencies else None,
            "scope": "detection only (normalise, analyse, map spans); excludes HTTP and provider time",
        },
        "documents": len(docs),
        "gold_spans": micro["gold"],
        "data": "synthetic",
    }
    return {
        "dataset_name": manifest["name"],
        "dataset_sha256": actual_sha,
        "seed": manifest["seed"],
        "metrics": metrics,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "min_score": min_score,
            "entity_min_scores": thresholds or {},
            "allow_list_size": len(allow_list),
        },
    }

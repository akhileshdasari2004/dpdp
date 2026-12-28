"""Hand-computed checks for the evaluation metrics (gds/evaluation.py).

Every expected value below was worked out by hand from the span lists, not taken from a run.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

import pytest

from gds.evaluation import _iou, _lenient_matches, _prf, run_evaluation


def counts(gold, predicted, tp_exact, tp_lenient):
    return {"gold": gold, "predicted": predicted, "tp_exact": tp_exact, "tp_lenient": tp_lenient}


def test_iou_hand_computed():
    assert _iou((0, 10), (0, 10)) == 1.0
    assert _iou((0, 10), (5, 15)) == pytest.approx(5 / 15)  # overlap 5, union 15
    assert _iou((0, 10), (2, 12)) == pytest.approx(8 / 12)  # overlap 8, union 12
    assert _iou((0, 10), (20, 30)) == 0.0
    assert _iou((3, 3), (3, 3)) == 0.0  # empty union must not divide by zero


def test_zero_prediction_type_scores_f1_zero_not_none():
    # 1 gold span, 0 predictions: precision undefined, recall 0, F1 must be 0 (was None and dropped)
    result = _prf(counts(gold=1, predicted=0, tp_exact=0, tp_lenient=0), lenient=False)
    assert result["f1"] == 0.0
    assert result["recall"] == 0.0
    assert result["precision"] is None


def test_no_gold_and_no_prediction_is_undefined():
    assert _prf(counts(0, 0, 0, 0), lenient=False)["f1"] is None


def test_perfect_match_f1_one():
    result = _prf(counts(gold=2, predicted=2, tp_exact=2, tp_lenient=2), lenient=False)
    assert result["precision"] == 1.0 and result["recall"] == 1.0 and result["f1"] == 1.0


def test_hand_computed_precision_recall_f1():
    # gold 4, predicted 2, 1 true positive: P=0.5, R=0.25, F1=2*0.5*0.25/0.75=0.3333
    result = _prf(counts(gold=4, predicted=2, tp_exact=1, tp_lenient=1), lenient=False)
    assert result["precision"] == 0.5
    assert result["recall"] == 0.25
    assert result["f1"] == pytest.approx(0.3333, abs=1e-4)


def test_one_prediction_cannot_match_two_gold_spans():
    gold = [("EMAIL_ADDRESS", 0, 10), ("EMAIL_ADDRESS", 0, 10)]
    predicted = [("EMAIL_ADDRESS", 0, 10)]
    assert _lenient_matches(gold, predicted) == 1


def test_lenient_requires_same_type_and_iou_threshold():
    gold = [("EMAIL_ADDRESS", 0, 10)]
    assert _lenient_matches(gold, [("PHONE_NUMBER", 0, 10)]) == 0  # wrong type
    assert _lenient_matches(gold, [("EMAIL_ADDRESS", 5, 15)]) == 0  # IoU 1/3 < 0.5
    assert _lenient_matches(gold, [("EMAIL_ADDRESS", 2, 12)]) == 1  # IoU 2/3 >= 0.5


@dataclass
class FakeDetection:
    entity_type: str
    start: int
    end: int


class FakeDetector:
    """Returns predictions keyed by document text, so no NLP model is needed."""

    def __init__(self, predictions):
        self.predictions = predictions

    def analyze(self, text, language, min_score, allow_list, thresholds, strict_credentials=False, uncertain=False):
        return [FakeDetection(*p) for p in self.predictions.get(text, [])]


def write_dataset(tmp_path, docs):
    dataset = tmp_path / "dataset.jsonl"
    dataset.write_text("\n".join(json.dumps(d) for d in docs) + "\n", encoding="utf-8")
    manifest = tmp_path / "MANIFEST.json"
    manifest.write_text(
        json.dumps({"name": "unit_fixture", "seed": 0, "sha256": hashlib.sha256(dataset.read_bytes()).hexdigest()}),
        encoding="utf-8",
    )
    return dataset, manifest


def test_run_evaluation_macro_counts_missed_type(tmp_path):
    # EMAIL found exactly; PHONE gold exists but is never predicted. Macro-F1 = (1.0 + 0.0) / 2 = 0.5.
    docs = [
        {"text": "a", "language": "en", "spans": [{"type": "EMAIL_ADDRESS", "start": 0, "end": 10}]},
        {"text": "b", "language": "en", "spans": [{"type": "PHONE_NUMBER", "start": 0, "end": 12}]},
    ]
    dataset, manifest = write_dataset(tmp_path, docs)
    detector = FakeDetector({"a": [("EMAIL_ADDRESS", 0, 10)]})
    report = run_evaluation(detector, dataset, manifest, 0.0, frozenset())
    metrics = report["metrics"]
    assert metrics["exact"]["macro_f1"] == 0.5
    assert metrics["per_type"]["PHONE_NUMBER"]["exact"]["f1"] == 0.0
    assert metrics["exact"]["micro"]["gold"] == 2
    assert metrics["exact"]["micro"]["true_positive"] == 1
    assert metrics["exact"]["micro"]["f1"] == pytest.approx(0.6667, abs=1e-4)


def test_run_evaluation_rejects_dataset_hash_mismatch(tmp_path):
    dataset, manifest = write_dataset(tmp_path, [{"text": "a", "language": "en", "spans": []}])
    manifest.write_text(json.dumps({"name": "x", "seed": 0, "sha256": "0" * 64}), encoding="utf-8")
    with pytest.raises(ValueError, match="does not match"):
        run_evaluation(FakeDetector({}), dataset, manifest, 0.0, frozenset())

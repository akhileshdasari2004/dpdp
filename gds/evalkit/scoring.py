"""Metrics for one engine on one labelled dataset. Definitions are in DEFINITIONS and travel with every report.

Precision, recall and F1 are type-aware and use every finding. Leakage and over-redaction are type-blind and use
only the spans the engine would remove, so an engine is not punished for naming a removed value differently.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from gds.evaluation import _lenient_matches, _prf, _round

DEFINITIONS = {
    "exact": "A finding counts when type, start and end all equal a gold span.",
    "relaxed": "A finding counts when the type matches and the spans overlap with IoU of at least 0.5.",
    "whole_value_leakage": "Share of gold values with no character removed.",
    "partial_leakage": "Share of gold values with some, but not all, non-space characters removed.",
    "any_leakage": "Whole plus partial leakage: share of gold values that survive in any part.",
    "character_leakage": "Share of sensitive non-space characters that are not removed.",
    "over_redaction": "Share of non-sensitive non-space characters that are removed.",
    "false_redactions": "Removed spans that touch no gold value.",
}


def _rate(part: int, whole: int) -> float | None:
    return _round(part / whole) if whole else None


class Tally:
    """Running totals for one slice (the whole set, a language, or the shared entity types)."""

    def __init__(self) -> None:
        self.documents = 0
        self.counts = {"gold": 0, "predicted": 0, "tp_exact": 0, "tp_lenient": 0}
        self.values = self.whole = self.partial = 0
        self.sensitive_chars = self.leaked_chars = 0
        self.other_chars = self.over_chars = 0
        self.false_redactions = self.redactions = 0

    def add(self, text: str, gold: list[tuple[str, int, int]], findings: list) -> None:
        self.documents += 1
        predicted = [(f.type, f.start, f.end) for f in findings]
        self.counts["gold"] += len(gold)
        self.counts["predicted"] += len(predicted)
        for kind in {g[0] for g in gold} | {p[0] for p in predicted}:
            of_gold = [g for g in gold if g[0] == kind]
            of_predicted = [p for p in predicted if p[0] == kind]
            self.counts["tp_exact"] += sum((Counter(of_gold) & Counter(of_predicted)).values())
            self.counts["tp_lenient"] += _lenient_matches(of_gold, of_predicted)

        removed: set[int] = set()
        for f in findings:
            if not f.redacted:
                continue
            self.redactions += 1
            removed.update(range(f.start, f.end))
            if not any(f.start < end and start < f.end for _, start, end in gold):
                self.false_redactions += 1
        sensitive: set[int] = set()
        for _, start, end in gold:
            chars = {i for i in range(start, end) if not text[i].isspace()}
            sensitive |= chars
            self.values += 1
            covered = len(chars & removed)
            if covered == 0:
                self.whole += 1
            elif covered < len(chars):
                self.partial += 1
        visible = {i for i, char in enumerate(text) if not char.isspace()}
        self.sensitive_chars += len(sensitive)
        self.leaked_chars += len(sensitive - removed)
        self.other_chars += len(visible - sensitive)
        self.over_chars += len((visible - sensitive) & removed)

    def result(self) -> dict[str, Any]:
        return {
            "documents": self.documents,
            "gold_values": self.values,
            "exact": _prf(self.counts, False),
            "relaxed": _prf(self.counts, True),
            "leakage": {
                "whole_value_leakage": _rate(self.whole, self.values),
                "partial_leakage": _rate(self.partial, self.values),
                "any_leakage": _rate(self.whole + self.partial, self.values),
                "character_leakage": _rate(self.leaked_chars, self.sensitive_chars),
                "leaked_whole": self.whole,
                "leaked_partial": self.partial,
            },
            "over_redaction": {
                "over_redaction": _rate(self.over_chars, self.other_chars),
                "false_redactions": self.false_redactions,
                "redactions": self.redactions,
            },
        }


class Scorer:
    def __init__(self) -> None:
        self.overall = Tally()
        self.languages: dict[str, Tally] = defaultdict(Tally)
        self.kinds: dict[str, Tally] = defaultdict(Tally)
        self.entity_counts: dict[str, dict[str, int]] = defaultdict(
            lambda: {"gold": 0, "predicted": 0, "tp_exact": 0, "tp_lenient": 0})
        self.entity_leak: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])  # values, whole, partial

    def add(self, doc: dict[str, Any], findings: list) -> None:
        text = doc["text"]
        gold = [(s["type"], s["start"], s["end"]) for s in doc["spans"]]
        self.overall.add(text, gold, findings)
        self.languages[doc["language"]].add(text, gold, findings)
        if doc.get("kind"):
            self.kinds[doc["kind"]].add(text, gold, findings)
        predicted = [(f.type, f.start, f.end) for f in findings]
        for kind in {g[0] for g in gold} | {p[0] for p in predicted}:
            of_gold = [g for g in gold if g[0] == kind]
            of_predicted = [p for p in predicted if p[0] == kind]
            counts = self.entity_counts[kind]
            counts["gold"] += len(of_gold)
            counts["predicted"] += len(of_predicted)
            counts["tp_exact"] += sum((Counter(of_gold) & Counter(of_predicted)).values())
            counts["tp_lenient"] += _lenient_matches(of_gold, of_predicted)
        removed: set[int] = set()
        for f in findings:
            if f.redacted:
                removed.update(range(f.start, f.end))
        for kind, start, end in gold:
            chars = {i for i in range(start, end) if not text[i].isspace()}
            covered = len(chars & removed)
            row = self.entity_leak[kind]
            row[0] += 1
            row[1] += covered == 0
            row[2] += 0 < covered < len(chars)

    def result(self) -> dict[str, Any]:
        entities = {}
        for kind, counts in sorted(self.entity_counts.items()):
            values, whole, partial = self.entity_leak.get(kind, [0, 0, 0])
            entities[kind] = {
                "exact": _prf(counts, False),
                "relaxed": _prf(counts, True),
                "whole_value_leakage": _rate(whole, values),
                "any_leakage": _rate(whole + partial, values),
            }
        return {
            **self.overall.result(),
            "per_language": {name: tally.result() for name, tally in sorted(self.languages.items())},
            "per_kind": {name: tally.result() for name, tally in sorted(self.kinds.items())},
            "per_entity": entities,
        }

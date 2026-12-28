"""Score a detector on the external OpenPII sample (see openpii_acquire.py).

Usage: python eval/external/run_external.py <data-dir> <gds|presidio|ner|hybrid> <dev|eval> <out.json>
The ner and hybrid systems need GDS_NER_MODEL_DIR (a local copy of the alternative model).

Scope and label mapping (fixed before any run; see docs/benchmark-v2.md):
  GIVENNAME + SURNAME (adjacent, whitespace only between)  -> PERSON
  CITY, STREET                                           -> LOCATION
  EMAIL                                                  -> EMAIL_ADDRESS
  TELEPHONENUM                                           -> PHONE_NUMBER
  CREDITCARDNUMBER                                       -> CREDIT_CARD
Every other label is UNSUPPORTED. Its spans are counted and reported, never dropped silently, and they are not
scored as misses (this project does not claim to detect them).

Both systems are restricted to the same five entity types, use the same thresholds as policy/policy.yaml, and
run on the same raw source_text with the document's language as the hint.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import resource
import statistics
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from gds.evaluation import _lenient_matches, _prf  # noqa: E402

SUPPORTED = ("PERSON", "LOCATION", "EMAIL_ADDRESS", "PHONE_NUMBER", "CREDIT_CARD")
LABEL_TO_TYPE = {"EMAIL": "EMAIL_ADDRESS", "TELEPHONENUM": "PHONE_NUMBER", "CITY": "LOCATION",
                 "STREET": "LOCATION", "CREDITCARDNUMBER": "CREDIT_CARD"}
NAME_LABELS = {"GIVENNAME", "SURNAME"}
THRESHOLDS = {"PHONE_NUMBER": 0.4}
MIN_SCORE = 0.5


@dataclass
class Det:
    entity_type: str
    start: int
    end: int


def gold_spans(doc: dict) -> tuple[list[tuple[str, int, int]], Counter]:
    """Return supported gold spans and a Counter of unsupported labels. Name tokens are merged."""
    unsupported: Counter = Counter()
    supported: list[tuple[str, int, int]] = []
    names = sorted([m for m in doc["labels"] if m["label"] in NAME_LABELS], key=lambda m: m["start"])
    merged: list[list[int]] = []
    for m in names:
        if merged and re.fullmatch(r"\s*", doc["text"][merged[-1][1]:m["start"]]) and merged[-1][1] <= m["start"]:
            merged[-1][1] = m["end"]
        else:
            merged.append([m["start"], m["end"]])
    supported.extend(("PERSON", s, e) for s, e in merged)
    for m in doc["labels"]:
        if m["label"] in NAME_LABELS:
            continue
        if m["label"] in LABEL_TO_TYPE:
            supported.append((LABEL_TO_TYPE[m["label"]], m["start"], m["end"]))
        else:
            unsupported[m["label"]] += 1
    return supported, unsupported


class GdsDetector:
    name = "gds"

    def __init__(self) -> None:
        from gds.detection import Detector
        self.detector = Detector(entities=list(SUPPORTED))

    def analyze(self, text, language):
        return [Det(d.entity_type, d.start, d.end) for d in self.detector.analyze(
            text, language, min_score=MIN_SCORE, allow_list=frozenset(), thresholds=THRESHOLDS)]


class GdsStrictDetector:
    """The strict profile's detection: uncertain candidates and strict credential shapes enabled.
    The predictions include UNVALIDATED_* types, which count as predictions in precision and as coverage in leakage."""

    name = "gds_strict"

    def __init__(self, ner_model=None) -> None:
        from gds.detection import Detector
        self.detector = Detector(entities=list(SUPPORTED), ner_model=ner_model)

    def analyze(self, text, language):
        return [Det(d.entity_type, d.start, d.end) for d in self.detector.analyze(
            text, language, min_score=MIN_SCORE, allow_list=frozenset(), thresholds=THRESHOLDS,
            strict_credentials=True, uncertain=True)]


class ProductUnionStrict(GdsStrictDetector):
    """The strict profile's detection with the optional NER union attached (requires GDS_NER_MODEL_DIR)."""

    name = "product_union_strict"

    def __init__(self) -> None:
        from gds.ner_model import NerModel
        super().__init__(ner_model=NerModel(os.environ["GDS_NER_MODEL_DIR"]))


class VanillaPresidio:
    """Presidio default recognizers and the same spaCy models. No project recognizers, no normalisation."""

    name = "presidio"

    def __init__(self) -> None:
        from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        from presidio_analyzer.nlp_engine import NlpEngineProvider
        from gds.detection import SPACY_MODELS
        provider = NlpEngineProvider(nlp_configuration={
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": lang, "model_name": SPACY_MODELS[lang]} for lang in ("en", "de", "fr")],
        })
        engine = provider.create_engine()
        registry = RecognizerRegistry(supported_languages=["en", "de", "fr"])
        registry.load_predefined_recognizers(languages=["en", "de", "fr"], nlp_engine=engine)
        self.analyzer = AnalyzerEngine(nlp_engine=engine, registry=registry, supported_languages=["en", "de", "fr"])

    def analyze(self, text, language):
        results = self.analyzer.analyze(text=text, language=language, entities=list(SUPPORTED),
                                        score_threshold=min(MIN_SCORE, *THRESHOLDS.values()))
        out = []
        for r in results:
            if r.score < THRESHOLDS.get(r.entity_type, MIN_SCORE):
                continue
            out.append(Det(r.entity_type, r.start, r.end))
        return out


NER_LABEL_TO_TYPE = {"PER": "PERSON", "LOC": "LOCATION", "ORG": "ORGANIZATION"}


class NerModel:
    """An alternative multilingual token classifier (Hugging Face). Runs on CPU. Spans are PERSON, LOCATION, ORG.

    The model is loaded from a local directory (GDS_NER_MODEL_DIR), so the evaluation uses a pinned copy.
    """

    def __init__(self, model_dir: str) -> None:
        from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline
        started = time.perf_counter()
        tokenizer = AutoTokenizer.from_pretrained(model_dir)
        model = AutoModelForTokenClassification.from_pretrained(model_dir)
        self.pipe = pipeline("ner", model=model, tokenizer=tokenizer, aggregation_strategy="simple", device=-1)
        self.load_seconds = round(time.perf_counter() - started, 2)

    def spans(self, text: str) -> list[tuple[str, int, int]]:
        from gds.detection import _skip_person_prefix, _trim_model_span
        out = []
        for result in self.pipe(text[:4000]):
            entity = NER_LABEL_TO_TYPE.get(result["entity_group"])
            if entity is None:
                continue
            start, end = int(result["start"]), int(result["end"])
            if entity in ("PERSON", "LOCATION"):
                trimmed = _trim_model_span(text, start, end)  # same edge rules as the production NER path
                if trimmed is None:
                    continue
                start, end = trimmed
                if entity == "PERSON":
                    start = _skip_person_prefix(text, start, end)
                    if start >= end:
                        continue
            out.append((entity, start, end))
        return out


class NerOnly:
    """The alternative model alone. Scores PERSON and LOCATION only (no structured recognizers)."""

    name = "ner"

    def __init__(self) -> None:
        self.model = NerModel(os.environ["GDS_NER_MODEL_DIR"])

    def analyze(self, text, language):
        return [Det(t, s, e) for t, s, e in self.model.spans(text) if t in SUPPORTED]


class Hybrid:
    """Production structured recognizers and policy-driven detection, with names and places from the alternative model.

    Kept from the production detector: every span that is not statistical NER (email, phone, card, IBAN, national
    IDs, key-like strings, pattern-based names and places). Replaced: statistical NER PERSON and LOCATION spans,
    which come from the alternative model instead. Overlaps resolve as in production (structured spans first).
    """

    name = "hybrid"

    def __init__(self) -> None:
        from gds.detection import Detector
        self.detector = Detector(entities=list(SUPPORTED))
        self.model = NerModel(os.environ["GDS_NER_MODEL_DIR"])

    def analyze(self, text, language):
        from gds.detection import Detection, resolve_overlaps
        base = self.detector.analyze(text, language, min_score=MIN_SCORE, allow_list=frozenset(), thresholds=THRESHOLDS)
        kept = [d for d in base if d.source != "spacy"]
        model = [Detection(entity_type=t, start=s, end=e, score=0.8, value=text[s:e], language=language, source="model")
                 for t, s, e in self.model.spans(text) if t in ("PERSON", "LOCATION")]
        return [Det(d.entity_type, d.start, d.end) for d in resolve_overlaps(kept + model)]


class HybridUnion(Hybrid):
    """Production detector unchanged, plus the alternative model's PERSON and LOCATION spans where they do not
    overlap any production span. Trades some precision for coverage. Tested on the development split only."""

    name = "hybrid_union"

    def analyze(self, text, language):
        from gds.detection import Detection, resolve_overlaps
        base = self.detector.analyze(text, language, min_score=MIN_SCORE, allow_list=frozenset(), thresholds=THRESHOLDS)
        extra = []
        for t, st, en in self.model.spans(text):
            if t not in ("PERSON", "LOCATION"):
                continue
            if any(st < d.end and d.start < en for d in base):
                continue
            extra.append(Detection(entity_type=t, start=st, end=en, score=0.8, value=text[st:en],
                                   language=language, source="model"))
        return [Det(d.entity_type, d.start, d.end) for d in resolve_overlaps(base + extra)]


class ProductUnion:
    """The shipped code path: gds.detection.Detector with the optional NER model attached. Used to check that the
    product reproduces the harness numbers; it is not a separate method."""

    name = "product_union"

    def __init__(self) -> None:
        from gds.detection import Detector
        from gds.ner_model import NerModel
        self.model = NerModel(os.environ["GDS_NER_MODEL_DIR"])
        self.detector = Detector(entities=list(SUPPORTED), ner_model=self.model)

    def analyze(self, text, language):
        return [Det(d.entity_type, d.start, d.end) for d in self.detector.analyze(
            text, language, min_score=MIN_SCORE, allow_list=frozenset(), thresholds=THRESHOLDS)]


def unsupported_spans(doc: dict) -> list[tuple[str, int, int]]:
    """Gold spans whose label the detector does not claim to cover, with their positions (for coverage only)."""
    out = []
    for m in doc["labels"]:
        if m["label"] not in NAME_LABELS and m["label"] not in LABEL_TO_TYPE:
            out.append((m["label"], m["start"], m["end"]))
    return out


def covered(gold, predicted):
    return any(p.start <= gold[1] and gold[2] <= p.end for p in predicted)


def overlapped(gold, predicted):
    return any(p.start < gold[2] and gold[1] < p.end for p in predicted)


def run(data_dir: Path, system: str, split: str, out: Path) -> None:
    docs = [json.loads(line) for line in (data_dir / f"openpii_{split}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    detector = {"gds": GdsDetector, "presidio": VanillaPresidio, "ner": NerOnly, "hybrid": Hybrid,
                "hybrid_union": HybridUnion, "product_union": ProductUnion,
                "gds_strict": GdsStrictDetector, "product_union_strict": ProductUnionStrict}[system]()
    per_type = defaultdict(lambda: {"gold": 0, "predicted": 0, "tp_exact": 0, "tp_lenient": 0})
    per_lang = defaultdict(lambda: {"gold": 0, "predicted": 0, "tp_exact": 0, "tp_lenient": 0})
    micro = {"gold": 0, "predicted": 0, "tp_exact": 0, "tp_lenient": 0}
    leak = {"gold": 0, "whole_value_not_covered": 0, "no_overlap": 0, "partial_only": 0}
    per_lang_leak = defaultdict(lambda: {"gold": 0, "not_covered": 0})
    unsupported_total: Counter = Counter()
    unsupported_cover: dict = defaultdict(lambda: {"gold": 0, "covered": 0})
    uncertain_stats = {"predicted": 0, "overlapping_any_gold": 0}
    latencies = []
    mismatch = 0
    for doc in docs:
        language = doc["language"]
        text = doc["text"]
        for m in doc["labels"]:
            if text[m["start"]:m["end"]] != m["value"]:
                mismatch += 1
        gold, unsupported = gold_spans(doc)
        unsupported_total.update(unsupported)
        started = time.perf_counter()
        predicted = detector.analyze(text, language)
        latencies.append((time.perf_counter() - started) * 1000)
        for entity in {g[0] for g in gold} | {p.entity_type for p in predicted}:
            g_type = [g for g in gold if g[0] == entity]
            p_type = [(p.entity_type, p.start, p.end) for p in predicted if p.entity_type == entity]
            exact = sum((Counter(g_type) & Counter(p_type)).values())
            lenient = _lenient_matches(g_type, p_type)
            for bucket in (per_type[entity], per_lang[language], micro):
                bucket["gold"] += len(g_type)
                bucket["predicted"] += len(p_type)
                bucket["tp_exact"] += exact
                bucket["tp_lenient"] += lenient
        for label, u_start, u_end in unsupported_spans(doc):
            unsupported_cover[label]["gold"] += 1
            if any(p.start <= u_end and u_start <= p.end for p in predicted):
                unsupported_cover[label]["covered"] += 1
        all_gold = list(gold) + [(lbl, a, b) for lbl, a, b in unsupported_spans(doc)]
        for p in predicted:
            if p.entity_type.startswith("UNVALIDATED_"):
                uncertain_stats["predicted"] += 1
                if any(p.start < g[2] and g[1] < p.end for g in all_gold):
                    uncertain_stats["overlapping_any_gold"] += 1
        for g in gold:
            leak["gold"] += 1
            per_lang_leak[language]["gold"] += 1
            if not covered(g, predicted):
                leak["whole_value_not_covered"] += 1
                per_lang_leak[language]["not_covered"] += 1
                if overlapped(g, predicted):
                    leak["partial_only"] += 1
                else:
                    leak["no_overlap"] += 1
    supported_types = [t for t in per_type if per_type[t]["gold"] > 0]
    macro = [_prf(per_type[t], False)["f1"] for t in supported_types]
    macro_l = [_prf(per_type[t], True)["f1"] for t in supported_types]
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 * 1024)  # macOS reports bytes
    result = {
        "system": system,
        "split": split,
        "model_load_seconds": getattr(getattr(detector, "model", None), "load_seconds", None),
        "peak_rss_mb_after_run": round(peak_rss_mb, 1),
        "dataset_sha256": hashlib.sha256((data_dir / f"openpii_{split}.jsonl").read_bytes()).hexdigest(),
        "documents": len(docs),
        "languages": sorted({d["language"] for d in docs}),
        "supported_types": list(SUPPORTED),
        "label_mismatches_in_offsets": mismatch,
        "exact_micro": _prf(micro, False),
        "exact_macro_f1": round(statistics.fmean(macro), 4) if macro else None,
        "lenient_iou05_micro": _prf(micro, True),
        "lenient_iou05_macro_f1": round(statistics.fmean(macro_l), 4) if macro_l else None,
        "per_type_exact": {t: _prf(c, False) for t, c in sorted(per_type.items())},
        "per_language_exact": {l: _prf(c, False) for l, c in sorted(per_lang.items())},
        "leakage_supported_spans": {
            **leak,
            "whole_value_leak_rate": round(leak["whole_value_not_covered"] / leak["gold"], 4) if leak["gold"] else None,
            "no_overlap_rate": round(leak["no_overlap"] / leak["gold"], 4) if leak["gold"] else None,
            "per_language_not_covered_rate": {l: round(v["not_covered"] / v["gold"], 4) for l, v in sorted(per_lang_leak.items()) if v["gold"]},
        },
        "unsupported_gold_labels_not_scored": dict(sorted(unsupported_total.items())),
        "unsupported_coverage_by_label": {
            label: {**v, "covered_rate": round(v["covered"] / v["gold"], 4) if v["gold"] else None}
            for label, v in sorted(unsupported_cover.items())
        },
        "uncertain_predictions": {
            **uncertain_stats,
            "useful_rate": round(uncertain_stats["overlapping_any_gold"] / uncertain_stats["predicted"], 4)
            if uncertain_stats["predicted"] else None,
        },
        "latency_ms": {"p50": round(statistics.median(latencies), 2), "p95": round(sorted(latencies)[int(0.95 * (len(latencies) - 1))], 2),
                       "mean": round(statistics.fmean(latencies), 2), "docs_per_second": round(len(latencies) / (sum(latencies) / 1000), 2)},
    }
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    m = result["exact_micro"]
    print(system, split, "exact micro F1", m["f1"], "P", m["precision"], "R", m["recall"],
          "macro", result["exact_macro_f1"], "leak", result["leakage_supported_spans"]["whole_value_leak_rate"])


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4]))

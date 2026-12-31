"""Run several engines over the same labelled documents and build one report.

Reports hold metrics, hashes and configuration only: no document text and no detected values.
"""

from __future__ import annotations

import hashlib
import json
import platform
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from gds.evalkit import fixture
from gds.evalkit.engines import BUILTIN_ENGINES, Engine, EngineUnavailable, Finding, build_engine
from gds.evalkit.scoring import DEFINITIONS, Scorer
from gds.evaluation import _percentile

# Entity types that plain Presidio and this project both claim to detect in all three languages. The shared-types
# view scores every engine on these only, so neither side gains from types the other never set out to find.
SHARED_TYPES = ("PERSON", "LOCATION", "EMAIL_ADDRESS", "PHONE_NUMBER", "IBAN_CODE", "CREDIT_CARD", "IP_ADDRESS")
# Another engine's name for the same thing, used for type-aware scores only. Leakage does not depend on it.
TYPE_ALIASES = {"DATE_TIME": "DATE_OF_BIRTH", "MEDICAL_LICENSE": "MEDICAL_LICENSE"}


def load_dataset(source: str | Path = fixture.NAME) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The built-in comparison fixture by name, or a JSONL file with language, text and spans per line."""
    if str(source) == fixture.NAME:
        docs = fixture.build()
        return docs, {"name": fixture.NAME, "sha256": fixture.sha256(docs), "source": "generated (gds/evalkit/fixture.py)"}
    path = Path(source)
    raw = path.read_bytes()
    docs = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    for doc in docs:
        if not {"language", "text", "spans"} <= set(doc):
            raise ValueError("each dataset line needs language, text and spans")
    return docs, {"name": path.stem, "sha256": hashlib.sha256(raw).hexdigest(), "source": "local file"}


def _environment() -> dict[str, str]:
    return {"python": platform.python_version(), "platform": platform.platform(), "machine": platform.machine()}


def _score(engine: Engine, docs: list[dict[str, Any]]) -> dict[str, Any]:
    scorer, shared = Scorer(), Scorer()
    latencies: list[float] = []
    round_trips = round_trips_ok = 0
    for doc in docs[:5]:  # warm-up, so the first real timing does not include lazy loading
        engine.analyze(doc["text"], doc["language"])
    for doc in docs:
        started = time.perf_counter()
        findings = engine.analyze(doc["text"], doc["language"])
        latencies.append((time.perf_counter() - started) * 1000)
        mapped = [Finding(TYPE_ALIASES.get(f.type, f.type), f.start, f.end, f.redacted) for f in findings]
        scorer.add(doc, mapped)
        shared.add(
            {**doc, "spans": [s for s in doc["spans"] if s["type"] in SHARED_TYPES]},
            [f for f in mapped if f.type in SHARED_TYPES],
        )
        restored = engine.round_trip(doc["text"], findings)
        if restored is not None:
            round_trips += 1
            round_trips_ok += restored
    metrics = scorer.result()
    shared_metrics = shared.result()
    for key in ("per_language", "per_kind", "per_entity"):
        shared_metrics.pop(key)
    metrics["shared_types"] = shared_metrics
    metrics["latency_ms"] = {
        "p50": _percentile(latencies, 50),
        "p95": _percentile(latencies, 95),
        "samples": len(latencies),
        "scope": "detection only, one document at a time, in process",
    }
    metrics["restoration"] = (
        {"documents": round_trips, "exact": round_trips_ok} if round_trips else None
    )
    return metrics


def run_comparison(
    engine_specs: list[str], dataset: str | Path = fixture.NAME, detector=None,
    engines: list[Engine] | None = None,
) -> dict[str, Any]:
    """Score each engine on the same documents. An engine that cannot run is listed as unavailable."""
    docs, info = load_dataset(dataset)
    if not docs:
        raise ValueError("dataset is empty")
    info.update(documents=len(docs), gold_spans=sum(len(d["spans"]) for d in docs), data="synthetic")
    results = []
    for engine in engines or []:
        results.append({"id": engine.id, "label": engine.label, "status": "ok",
                        "config": engine.describe(), "metrics": _score(engine, docs)})
    for spec in engine_specs:
        try:
            engine = build_engine(spec, detector)
        except EngineUnavailable as exc:
            results.append({"id": spec, "label": BUILTIN_ENGINES.get(spec, spec), "status": "unavailable",
                            "reason": str(exc)})
            continue
        results.append({"id": engine.id, "label": engine.label, "status": "ok",
                        "config": engine.describe(), "metrics": _score(engine, docs)})
    return {
        "schema": 1,
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": info,
        "environment": _environment(),
        "shared_types": list(SHARED_TYPES),
        "definitions": DEFINITIONS,
        "engines": results,
    }


def _cell(value: Any) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:.1f}%" if isinstance(value, float) else str(value)


def _table(header: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return lines


def render_markdown(report: dict[str, Any]) -> str:
    data = report["dataset"]
    ran = [e for e in report["engines"] if e["status"] == "ok"]

    def summary(pick) -> list[str]:
        rows = []
        for engine in ran:
            m = pick(engine["metrics"])
            rows.append([
                engine["label"], _cell(m["exact"]["precision"]), _cell(m["exact"]["recall"]), _cell(m["exact"]["f1"]),
                _cell(m["relaxed"]["recall"]), _cell(m["leakage"]["whole_value_leakage"]),
                _cell(m["leakage"]["partial_leakage"]), _cell(m["over_redaction"]["over_redaction"]),
                m["over_redaction"]["false_redactions"],
            ])
        return _table(["Engine", "Precision", "Recall", "F1 (exact)", "Recall (relaxed)", "Whole leak",
                       "Partial leak", "Over-redaction", "False redactions"], rows)

    lines = [
        "# Privacy engine comparison (synthetic data)", "",
        f"Dataset `{data['name']}`, {data['documents']} documents, {data['gold_spans']} labelled values.",
        f"SHA-256 `{data['sha256']}`. Generated {report['generated_utc']} on {report['environment']['platform']}.",
        "", "These figures describe this synthetic set only. They are not a measure of accuracy on real traffic "
        "and not a statement about legal compliance.", "",
        "## All labelled entity types", "", *summary(lambda m: m), "",
        "## Shared entity types only", "", "Types: " + ", ".join(report["shared_types"]) + ".", "",
        *summary(lambda m: m["shared_types"]), "",
    ]
    for title, key in (("Whole-value plus partial leakage by language", "per_language"),
                       ("Whole-value plus partial leakage by entity type", "per_entity")):
        names = sorted({name for e in ran for name in e["metrics"][key]})
        if key == "per_entity":  # types an engine reported that the dataset never labels have no leakage to show
            names = [n for n in names if any(e["metrics"][key].get(n, {}).get("relaxed", {}).get("gold") for e in ran)]
        rows = []
        for name in names:
            row = [name]
            for engine in ran:
                slice_ = engine["metrics"][key].get(name)
                if slice_ is None:
                    row.append("n/a")
                else:
                    row.append(_cell(slice_["leakage"]["any_leakage"] if key == "per_language" else slice_["any_leakage"]))
            rows.append(row)
        lines += [f"## {title}", "", *_table(["", *[e["label"] for e in ran]], rows), ""]
    lines += ["## Latency and restoration", "", *_table(
        ["Engine", "p50 ms", "p95 ms", "Documents", "Exact restorations"],
        [[e["label"], e["metrics"]["latency_ms"]["p50"], e["metrics"]["latency_ms"]["p95"],
          e["metrics"]["latency_ms"]["samples"],
          "not supported" if e["metrics"]["restoration"] is None
          else f"{e['metrics']['restoration']['exact']} of {e['metrics']['restoration']['documents']}"]
         for e in ran]), ""]
    skipped = [e for e in report["engines"] if e["status"] != "ok"]
    if skipped:
        lines += ["## Not run", "", *[f"- {e['label']}: {e['reason']}." for e in skipped], ""]
    lines += ["## Definitions", "", *[f"- **{k}**: {v}" for k, v in report["definitions"].items()], ""]
    return "\n".join(lines)

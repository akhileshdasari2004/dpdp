"""Privacy quality gate: acceptance criteria in YAML, checked against one engine's measured results.

Status is pass, fail or error. An error means the gate could not be evaluated (unreadable criteria, a missing or
mismatched baseline, a metric with no data, an engine that did not run). An error is never a pass.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from gds.evalkit import fixture
from gds.policy import reject_duplicate_keys


class GateError(ValueError):
    """The gate cannot be evaluated."""


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_any_leakage: float | None = Field(default=None, ge=0, le=1)
    max_whole_value_leakage: float | None = Field(default=None, ge=0, le=1)
    max_character_leakage: float | None = Field(default=None, ge=0, le=1)
    max_over_redaction: float | None = Field(default=None, ge=0, le=1)
    min_recall: float | None = Field(default=None, ge=0, le=1)
    min_precision: float | None = Field(default=None, ge=0, le=1)


class EntityLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_any_leakage: float | None = Field(default=None, ge=0, le=1)
    max_whole_value_leakage: float | None = Field(default=None, ge=0, le=1)
    min_recall: float | None = Field(default=None, ge=0, le=1)


class Regression(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file: str
    max_any_leakage_increase: float = Field(default=0.0, ge=0, le=1)
    max_recall_drop: float = Field(default=0.0, ge=0, le=1)
    max_over_redaction_increase: float = Field(default=0.0, ge=0, le=1)


class Criteria(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset: str = fixture.NAME
    overall: Limits = Field(default_factory=Limits)
    entities: dict[str, EntityLimits] = Field(default_factory=dict)
    languages: dict[str, Limits] = Field(default_factory=dict)
    baseline: Regression | None = None


def parse_criteria(text: str) -> Criteria:
    try:
        reject_duplicate_keys(text)
        data = yaml.safe_load(text)
        if not isinstance(data, dict):
            raise GateError("criteria must be a YAML mapping")
        return Criteria.model_validate(data)
    except yaml.YAMLError as exc:
        raise GateError("criteria are not valid YAML") from exc
    except ValidationError as exc:
        fields = ", ".join(".".join(str(p) for p in err["loc"]) or "(root)" for err in exc.errors())
        raise GateError(f"criteria are invalid at: {fields}") from exc
    except (ValueError, KeyError, TypeError) as exc:  # the YAML loader raises these for impossible dates and tags
        raise GateError("criteria are not valid YAML") from exc


def _metric(slice_: dict[str, Any], name: str) -> float | None:
    """`max_x` and `min_x` read metric x. Recall and precision are relaxed (IoU 0.5) scores."""
    metric = name.split("_", 1)[1]
    if metric in ("recall", "precision"):
        return slice_["relaxed"][metric]
    if metric == "over_redaction":
        return slice_["over_redaction"][metric]
    if "leakage" in slice_:
        return slice_["leakage"][metric]
    return slice_.get(metric)  # per-entity slices hold leakage rates at the top level


def _check(scope: str, name: str, value: float | None, limit: float) -> dict[str, Any]:
    if value is None:
        raise GateError(f"{scope}: no data for {name}")
    passed = value <= limit + 1e-9 if name.startswith("max_") else value >= limit - 1e-9
    return {"scope": scope, "criterion": name, "value": value, "limit": limit, "passed": passed}


def evaluate_gate(criteria: Criteria, report: dict[str, Any], base_dir: Path) -> dict[str, Any]:
    """Check the first engine of `report` against `criteria`."""
    engine = report["engines"][0]
    if engine["status"] != "ok":
        raise GateError(f"engine did not run: {engine.get('reason', 'unavailable')}")
    if engine["config"].get("policy_mode") == "monitor":
        raise GateError("the policy is in monitor mode, so the gateway forwards text unchanged and nothing can pass")
    metrics = engine["metrics"]
    checks: list[dict[str, Any]] = []
    for name, limit in criteria.overall.model_dump(exclude_none=True).items():
        checks.append(_check("overall", name, _metric(metrics, name), limit))
    for entity, limits in sorted(criteria.entities.items()):
        slice_ = metrics["per_entity"].get(entity)
        if slice_ is None or not slice_["relaxed"]["gold"]:
            raise GateError(f"entity {entity}: the dataset has no labelled value of this type")
        for name, limit in limits.model_dump(exclude_none=True).items():
            checks.append(_check(f"entity {entity}", name, _metric(slice_, name), limit))
    for language, limits in sorted(criteria.languages.items()):
        slice_ = metrics["per_language"].get(language)
        if slice_ is None:
            raise GateError(f"language {language}: the dataset has no document in this language")
        for name, limit in limits.model_dump(exclude_none=True).items():
            checks.append(_check(f"language {language}", name, _metric(slice_, name), limit))
    if criteria.baseline:
        checks += _regression(criteria.baseline, report, metrics, base_dir)
    if not checks:
        raise GateError("criteria define no check, so nothing would be verified")
    # Recall and precision count values that are detected and then allowed through. Only leakage sees what is sent.
    leakage = any(value is not None for name, value in criteria.overall.model_dump().items() if name.endswith("_leakage"))
    if not leakage and not criteria.baseline:
        raise GateError("criteria need an overall leakage limit or a baseline: recall alone passes a policy that allows everything")
    return {
        "status": "pass" if all(c["passed"] for c in checks) else "fail",
        "checks": checks,
        "failed": sum(1 for c in checks if not c["passed"]),
        "dataset": report["dataset"],
        "engine": {key: engine[key] for key in ("id", "label", "config")},
    }


def _regression(rule: Regression, report: dict[str, Any], metrics: dict[str, Any], base_dir: Path) -> list[dict]:
    path = base_dir / rule.file
    try:
        baseline = json.loads(path.read_text(encoding="utf-8"))
        before = baseline["engines"][0]["metrics"]
        before_sha = baseline["dataset"]["sha256"]
    except (OSError, ValueError, KeyError, IndexError) as exc:
        raise GateError(f"baseline file cannot be read: {rule.file}") from exc
    if before_sha != report["dataset"]["sha256"]:
        raise GateError("baseline was measured on a different dataset")
    out = []
    for name, get, allowed, higher_is_worse in (
        ("any_leakage", lambda m: m["leakage"]["any_leakage"], rule.max_any_leakage_increase, True),
        ("recall", lambda m: m["relaxed"]["recall"], rule.max_recall_drop, False),
        ("over_redaction", lambda m: m["over_redaction"]["over_redaction"], rule.max_over_redaction_increase, True),
    ):
        now, then = get(metrics), get(before)
        if higher_is_worse:
            out.append(_check("regression", f"max_{name}", now, round(then + allowed, 4)))
        else:
            out.append(_check("regression", f"min_{name}", now, round(then - allowed, 4)))
    return out


def render_gate(result: dict[str, Any]) -> str:
    lines = [
        f"Privacy gate: {result['status'].upper()} ({result['engine']['label']}, dataset {result['dataset']['name']}, "
        f"sha256 {result['dataset']['sha256'][:12]}, synthetic)",
    ]
    for c in result["checks"]:
        sign = "<=" if c["criterion"].startswith("max_") else ">="
        lines.append(f"  {'ok  ' if c['passed'] else 'FAIL'} {c['scope']}: {c['criterion']} "
                     f"measured {c['value']:.4f}, required {sign} {c['limit']:.4f}")
    return "\n".join(lines)

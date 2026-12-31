"""Admin routes for engine comparison and the policy quality gate, used by the console.

Requests choose engines and datasets from fixed lists. No request can name a module to import or a file to read.
Stored reports hold metrics, hashes and configuration only.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field

from gds.config import REPO_ROOT, Settings
from gds.evalkit import fixture
from gds.evalkit.engines import BUILTIN_ENGINES, Engine, EngineUnavailable, GdsEngine, build_engine
from gds.evalkit.gate import GateError, evaluate_gate, parse_criteria
from gds.evalkit.runner import render_markdown, run_comparison
from gds.gateway import Gateway, GatewayError, utc_now
from gds.policy import parse_policy_yaml
from gds.store import Store

GATES_DIR = REPO_ROOT / "eval" / "gates"
DEFAULT_CRITERIA = GATES_DIR / "regression.yaml"
RECORDED_COMPARISON = REPO_ROOT / "docs" / "results" / "comparison_synthetic_compare_v1_rev15.json"
_BASELINE_NAME = re.compile(r"[A-Za-z0-9_.-]+\.json")
_log = logging.getLogger("gds.evaluation_api")

EngineId = Literal["gds-active", "gds-standard", "gds-strict", "presidio-configured", "presidio-plain",
                   "litellm-content-filter"]
DatasetId = Literal["synthetic_compare_v1", "synthetic_v1"]


class CompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    engines: list[EngineId] = Field(min_length=1, max_length=5)
    dataset: DatasetId = "synthetic_compare_v1"


class GateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    policy_yaml: str | None = Field(default=None, max_length=50_000, description="Draft to test; omit for the stored policy.")
    criteria_yaml: str | None = Field(default=None, max_length=20_000, description="Omit for eval/gates/regression.yaml.")


def build_router(gateway: Gateway, store: Store, settings: Settings, require_admin_for) -> APIRouter:
    router = APIRouter(include_in_schema=False)
    busy = threading.Lock()  # one evaluation at a time: it is CPU-bound and would starve request handling
    presidio: dict[str, Engine] = {}  # each comparison instance of Presidio is loaded once, on first use

    def guard(route: str) -> list:
        return [Depends(require_admin_for(route))]

    def datasets() -> list[dict[str, Any]]:
        return [
            {"id": fixture.NAME, "available": True, "note": "Built-in synthetic comparison fixture."},
            {"id": "synthetic_v1", "available": settings.eval_dataset_path.is_file(),
             "note": "Development set the detectors were tuned on. Not part of the public repository."},
        ]

    def dataset_source(name: str) -> str | Path:
        if name == fixture.NAME:
            return fixture.NAME
        if not settings.eval_dataset_path.is_file():
            raise GatewayError(409, "evaluation_dataset_withheld")
        return settings.eval_dataset_path

    def policy_engine(yaml_text: str | None) -> GdsEngine:
        if yaml_text is None:
            row = store.current_policy()
            yaml_text = row["yaml_text"]
            label = f"GDPR Shield, stored policy v{row['version']}"
        else:
            label = "GDPR Shield, draft policy"
        try:
            policy, sha = parse_policy_yaml(yaml_text)
        except Exception as exc:  # generic message: YAML errors can echo policy text
            raise GatewayError(422, "policy_invalid", {"reason": type(exc).__name__}) from None
        return GdsEngine("gds-active", label, policy, sha, gateway.detector)

    def engines_for(ids: list[str]) -> tuple[list[Engine], list[dict[str, str]]]:
        ready: list[Engine] = []
        missing: list[dict[str, str]] = []
        for engine_id in dict.fromkeys(ids):
            try:
                if engine_id == "gds-active":
                    ready.append(policy_engine(None))
                elif engine_id.startswith("presidio-"):
                    if engine_id not in presidio:
                        presidio[engine_id] = build_engine(engine_id)
                    ready.append(presidio[engine_id])
                else:
                    ready.append(build_engine(engine_id, gateway.detector))
            except EngineUnavailable as exc:
                missing.append({"id": engine_id, "label": BUILTIN_ENGINES.get(engine_id, engine_id),
                                "status": "unavailable", "reason": str(exc)})
        return ready, missing

    def exclusive(work):
        if not busy.acquire(blocking=False):
            raise GatewayError(409, "evaluation_busy")
        try:
            return work()
        except GatewayError:
            raise
        except Exception as exc:
            _log.warning("evaluation failed: %s", type(exc).__name__)
            raise GatewayError(500, "evaluation_failed") from None
        finally:
            busy.release()

    def save(kind: str, status: str, dataset: dict[str, Any], report: dict[str, Any]) -> int:
        return store.save_report(utc_now(), kind, status, dataset["name"], dataset["sha256"], report)

    @router.get("/admin/evaluation/engines", dependencies=guard("/admin/evaluation/engines"))
    async def list_engines() -> dict:
        engines = [{"id": "gds-active", "label": "GDPR Shield, stored policy", "available": True}]
        for engine_id, label in BUILTIN_ENGINES.items():
            entry: dict[str, Any] = {"id": engine_id, "label": label, "available": True}
            if engine_id == "litellm-content-filter":
                entry.update(available=False, reason="no LiteLLM adapter is included in this build")
            engines.append(entry)
        return {"engines": engines, "datasets": datasets()}

    @router.post("/admin/evaluation/compare", dependencies=guard("/admin/evaluation/compare"))
    def compare(body: CompareRequest) -> dict:  # a plain function: runs in the thread pool, not on the event loop
        source = dataset_source(body.dataset)

        def work() -> dict:
            ready, missing = engines_for(list(body.engines))
            report = run_comparison([], source, engines=ready)
            report["engines"] += missing
            status = "complete" if not missing and ready else "partial"
            return {"id": save("comparison", status, report["dataset"], report), "report": report}

        return exclusive(work)

    @router.get("/admin/evaluation/reports", dependencies=guard("/admin/evaluation/reports"))
    async def reports() -> dict:
        recorded = None
        if RECORDED_COMPARISON.is_file():
            recorded = json.loads(RECORDED_COMPARISON.read_text(encoding="utf-8"))
        return {"reports": store.list_reports(), "recorded": recorded}

    @router.get("/admin/evaluation/reports/{report_id}", dependencies=guard("/admin/evaluation/reports"))
    async def report(report_id: int) -> dict:
        row = store.get_report(report_id)
        if row is None:
            raise GatewayError(404, "report_not_found")
        return row

    @router.get("/admin/evaluation/reports/{report_id}/markdown", dependencies=guard("/admin/evaluation/reports"))
    async def report_markdown(report_id: int) -> PlainTextResponse:
        row = store.get_report(report_id)
        if row is None or row["kind"] != "comparison":
            raise GatewayError(404, "report_not_found")
        return PlainTextResponse(render_markdown(row["report"]), media_type="text/markdown; charset=utf-8")

    @router.get("/admin/policy/gate", dependencies=guard("/admin/policy/gate"))
    async def gate_defaults() -> dict:
        text = DEFAULT_CRITERIA.read_text(encoding="utf-8") if DEFAULT_CRITERIA.is_file() else ""
        return {"criteria_yaml": text, "criteria_file": "eval/gates/regression.yaml"}

    @router.post("/admin/policy/gate", dependencies=guard("/admin/policy/gate"))
    def run_gate(body: GateRequest) -> dict:
        text = body.criteria_yaml
        if text is None:
            if not DEFAULT_CRITERIA.is_file():
                raise GatewayError(409, "criteria_missing")
            text = DEFAULT_CRITERIA.read_text(encoding="utf-8")
        try:
            criteria = parse_criteria(text)
        except GateError as exc:
            raise GatewayError(422, "criteria_invalid", {"reason": str(exc)}) from None
        if criteria.baseline and not _BASELINE_NAME.fullmatch(criteria.baseline.file):
            raise GatewayError(422, "criteria_invalid", {"reason": "baseline.file must be a file name in eval/gates"})
        if criteria.dataset not in (fixture.NAME, "synthetic_v1"):
            raise GatewayError(422, "criteria_invalid", {"reason": "dataset must be a built-in dataset name"})
        source = dataset_source(criteria.dataset)
        engine = policy_engine(body.policy_yaml)

        def work() -> dict:
            run = run_comparison([], source, engines=[engine])
            try:
                result = evaluate_gate(criteria, run, GATES_DIR)
            except GateError as exc:
                result = {"status": "error", "reason": str(exc), "checks": [], "dataset": run["dataset"]}
            report_id = save("gate", result["status"], run["dataset"], result)
            store.insert_audit(request_id=uuid.uuid4().hex, ts_utc=utc_now(), route="/admin/policy/gate", status=200)
            return {"id": report_id, **result}

        return exclusive(work)

    return router

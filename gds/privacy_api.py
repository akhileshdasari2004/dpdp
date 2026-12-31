"""Standalone privacy API: detect, redact, check and batch, with no LLM call.

The same detector and policy engine as the gateway. These routes never call a provider, never make a network
request, never return a placeholder map and offer no way to restore a redacted value.

Privacy rules: the response carries offsets and types, not detected values; the audit row carries counts and
metadata only. Fail closed: a detector or audit failure returns an error and no result.

Offsets are Unicode code points (Python string indices).
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Any, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from gds.config import REPO_ROOT, Settings
from gds.detection import ENTITIES, Detection, detect_language
from gds.gateway import Gateway, GatewayError, utc_now
from gds.policy import Decision, Policy, decide, parse_policy_yaml
from gds.recognizers import LANGUAGES

MAX_TEXT_CHARS = 20_000
MAX_BATCH_ITEMS = 50
MAX_BATCH_CHARS = 100_000
BUILTIN_POLICIES = {"standard": "policy/policy.yaml", "strict": "policy/policy-strict.yaml"}

PolicyName = Literal["active", "standard", "strict"]
LanguageChoice = Literal["en", "de", "fr", "auto"]
DecisionName = Literal["allow", "mask", "block"]
RedactionStyle = Literal["numbered", "label"]
Operation = Literal["detect", "redact", "check"]


# requests ------------------------------------------------------------------------------------------------------
class TextInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS, description="Text to analyse. Never stored or logged.")
    language: LanguageChoice = Field(default="auto", description="en, de, fr, or auto (chosen from stop words).")
    policy: PolicyName = Field(default="active", description="active is the stored policy the gateway enforces.")


class RedactInput(TextInput):
    style: RedactionStyle = Field(default="numbered", description="[EMAIL_ADDRESS_1] or [EMAIL_ADDRESS].")


class BatchItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$", description="Caller's item label.")
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    language: LanguageChoice = "auto"


class BatchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Operation
    items: list[BatchItem] = Field(min_length=1, max_length=MAX_BATCH_ITEMS)
    policy: PolicyName = "active"
    style: RedactionStyle = "numbered"


# responses -----------------------------------------------------------------------------------------------------
class PolicyRef(BaseModel):
    name: PolicyName
    version: int | None = Field(description="Stored version number; null for a built-in profile file.")
    sha256: str
    mode: Literal["enforce", "monitor"]


class Entity(BaseModel):
    type: str
    start: int = Field(description="Start offset in Unicode code points.")
    end: int
    score: float
    source: str = Field(description="spacy (statistical), pattern (rule or validator), model, or uncertain.")
    action: DecisionName


class ItemResult(BaseModel):
    language: Literal["en", "de", "fr"]
    language_source: Literal["request", "auto"]
    decision: DecisionName = Field(description="block if any block rule matched, else mask, else allow.")
    entity_counts: dict[str, int]
    action_counts: dict[str, int]


class Envelope(BaseModel):
    request_id: str
    policy: PolicyRef
    processing_ms: float


class DetectResponse(Envelope, ItemResult):
    entities: list[Entity]


class RedactResponse(Envelope, ItemResult):
    entities: list[Entity]
    redacted_text: str = Field(description="Every mask and block span replaced. Replacements cannot be reversed.")


class CheckResponse(Envelope, ItemResult):
    blocking_types: list[str]
    masking_types: list[str]


class BatchItemResult(ItemResult):
    id: str
    entities: list[Entity] | None = None
    redacted_text: str | None = None
    blocking_types: list[str] | None = None
    masking_types: list[str] | None = None


class BatchResponse(Envelope):
    operation: Operation
    decision: DecisionName = Field(description="The strictest decision of all items.")
    results: list[BatchItemResult]


class Limits(BaseModel):
    max_text_chars: int
    max_batch_items: int
    max_batch_chars: int
    max_body_bytes: int
    rate_limit_per_minute: int


class CapabilitiesResponse(BaseModel):
    languages: list[str]
    entity_types: list[str]
    operations: list[str]
    policies: list[PolicyName]
    redaction_styles: list[str]
    decisions: list[str]
    offsets: str
    reversible: bool
    limits: Limits
    ner_model_attached: bool


class ErrorBody(BaseModel):
    code: str
    fields: list[str] | None = None
    request_id: str | None = None
    retry_after_s: int | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    status: {"model": ErrorResponse, "description": description}
    for status, description in (
        (400, "invalid_request"), (401, "unauthorised"), (403, "forbidden or policy_not_allowed"),
        (411, "length_required"), (413, "request_too_large or batch_too_large"), (415, "unsupported_media_type"),
        (429, "rate_limited"), (503, "detection_unavailable, audit_unavailable or policy_invalid_stored"),
    )
}


# service ------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class ResolvedPolicy:
    name: str
    policy: Policy
    version: int | None
    sha256: str

    def ref(self) -> PolicyRef:
        return PolicyRef(name=self.name, version=self.version, sha256=self.sha256, mode=self.policy.mode)


@dataclass(frozen=True)
class Analysis:
    language: str
    language_source: str
    detections: list[Detection]
    decision: Decision

    @property
    def outcome(self) -> str:
        """What the policy says, in monitor mode too: a caller never receives allow when a block rule matched."""
        if self.decision.action_counts["block"]:
            return "block"
        return "mask" if self.decision.action_counts["mask"] else "allow"


def redact(text: str, decision: Decision, style: str) -> str:
    """Replace every span whose action is mask or block. The mapping is discarded when this returns."""
    numbers: dict[tuple[str, str], int] = {}
    counters: dict[str, int] = {}
    pieces: list[str] = []
    cursor = 0
    for det, action in sorted(decision.actions, key=lambda pair: pair[0].start):
        if action == "allow" or det.start < cursor:
            continue
        if style == "numbered":
            key = (det.entity_type, text[det.start : det.end])
            if key not in numbers:
                counters[det.entity_type] = counters.get(det.entity_type, 0) + 1
                numbers[key] = counters[det.entity_type]
            label = f"[{det.entity_type}_{numbers[key]}]"
        else:
            label = f"[{det.entity_type}]"
        pieces.append(text[cursor : det.start])
        pieces.append(label)
        cursor = det.end
    pieces.append(text[cursor:])
    return "".join(pieces)


class PrivacyService:
    def __init__(self, gateway: Gateway, settings: Settings) -> None:
        self.gateway = gateway
        self.settings = settings
        builtin: dict[str, ResolvedPolicy] = {}
        for name, relative in BUILTIN_POLICIES.items():
            path = REPO_ROOT / relative
            if path.is_file():
                policy, sha = parse_policy_yaml(path.read_text(encoding="utf-8"))
                builtin[name] = ResolvedPolicy(name, policy, None, sha)
        self._builtin = builtin

    def policy_names(self) -> list[str]:
        available = {"active", *self._builtin}
        return [name for name in self.settings.api_policies if name in available]

    def resolve(self, name: str) -> ResolvedPolicy:
        if name not in self.policy_names():
            raise GatewayError(403, "policy_not_allowed")
        if name != "active":
            return self._builtin[name]
        policy, version = self.gateway.current_policy()
        row = self.gateway.store.current_policy()
        return ResolvedPolicy("active", policy, version, row["sha256"])

    def analyse(self, text: str, language: str, resolved: ResolvedPolicy) -> Analysis:
        chosen = detect_language(text, None if language == "auto" else language)
        policy = resolved.policy
        detections = self.gateway.detector.analyze(
            text,
            chosen,
            min_score=policy.min_score,
            allow_list=policy.normalised_allow_list(),
            strict_credentials=policy.strict_credentials,
            uncertain=policy.uncertain_detections,
            thresholds=policy.entity_min_scores,
        )
        return Analysis(chosen, "auto" if language == "auto" else "request", detections, decide(detections, policy))

    def item_fields(self, operation: str, text: str, analysis: Analysis, style: str) -> dict[str, Any]:
        fields: dict[str, Any] = {
            "language": analysis.language,
            "language_source": analysis.language_source,
            "decision": analysis.outcome,
            "entity_counts": analysis.decision.entity_counts,
            "action_counts": analysis.decision.action_counts,
        }
        if operation in ("detect", "redact"):
            fields["entities"] = [
                Entity(type=det.entity_type, start=det.start, end=det.end, score=round(det.score, 3),
                       source=det.source, action=action)
                for det, action in analysis.decision.actions
            ]
        if operation == "redact":
            fields["redacted_text"] = redact(text, analysis.decision, style)
        if operation == "check":
            actions = analysis.decision.actions
            fields["blocking_types"] = sorted({d.entity_type for d, a in actions if a == "block"})
            fields["masking_types"] = sorted({d.entity_type for d, a in actions if a == "mask"})
        return fields

    def run(self, operation: str, route: str, items: list[tuple[str, str]], policy_name: str,
            style: str = "numbered") -> tuple[str, ResolvedPolicy, list[dict[str, Any]], float]:
        """Analyse each (text, language) item, write one audit row, return the fields. All or nothing."""
        request_id = uuid.uuid4().hex
        started = time.perf_counter()
        store = self.gateway.store
        try:
            resolved = self.resolve(policy_name)
        except GatewayError as exc:
            self.gateway.audit_simple(request_id, route, exc.status, exc.code)
            exc.detail["request_id"] = request_id
            raise
        try:
            analyses = [self.analyse(text, language, resolved) for text, language in items]
            results = [self.item_fields(operation, text, analysis, style)
                       for (text, _), analysis in zip(items, analyses)]
        except Exception:  # fail closed, and never chain a message that could quote the input
            self.gateway.audit_simple(request_id, route, 503, "detection_unavailable")
            raise GatewayError(503, "detection_unavailable", {"request_id": request_id}) from None
        elapsed = (time.perf_counter() - started) * 1000
        entity_counts: dict[str, int] = {}
        action_counts = {"allow": 0, "mask": 0, "block": 0}
        for analysis in analyses:
            for key, value in analysis.decision.entity_counts.items():
                entity_counts[key] = entity_counts.get(key, 0) + value
            for key, value in analysis.decision.action_counts.items():
                action_counts[key] += value
        try:
            store.insert_audit(
                request_id=request_id,
                ts_utc=utc_now(),
                route=route,
                status=200,
                policy_version=resolved.version,
                mode=resolved.policy.mode,
                languages=",".join(sorted({a.language for a in analyses})),
                entity_counts=entity_counts,
                action_counts=action_counts,
                latency_ms=elapsed,
            )
        except Exception:  # no record, no result
            raise GatewayError(503, "audit_unavailable", {"request_id": request_id}) from None
        return request_id, resolved, results, round(elapsed, 3)

    def capabilities(self) -> CapabilitiesResponse:
        detector = self.gateway.detector
        types = list(getattr(detector, "entities", ENTITIES)) + ["UNVALIDATED_NUMBER", "UNVALIDATED_PHONE"]
        return CapabilitiesResponse(
            languages=list(LANGUAGES),
            entity_types=types,
            operations=["detect", "redact", "check", "batch"],
            policies=self.policy_names(),
            redaction_styles=["numbered", "label"],
            decisions=["allow", "mask", "block"],
            offsets="unicode_code_points",
            reversible=False,
            limits=Limits(
                max_text_chars=MAX_TEXT_CHARS,
                max_batch_items=MAX_BATCH_ITEMS,
                max_batch_chars=MAX_BATCH_CHARS,
                max_body_bytes=self.settings.max_body_bytes,
                rate_limit_per_minute=self.settings.rate_limit_per_minute,
            ),
            ner_model_attached=getattr(detector, "ner_model", None) is not None,
        )

    def respond(self, operation: Operation, route: str, body: TextInput) -> dict[str, Any]:
        style = getattr(body, "style", "numbered")
        request_id, resolved, results, elapsed = self.run(
            operation, route, [(body.text, body.language)], body.policy, style
        )
        return {"request_id": request_id, "policy": resolved.ref(), "processing_ms": elapsed, **results[0]}

    def respond_batch(self, route: str, body: BatchInput) -> BatchResponse:
        if sum(len(item.text) for item in body.items) > MAX_BATCH_CHARS:
            request_id = uuid.uuid4().hex
            self.gateway.audit_simple(request_id, route, 413, "batch_too_large")
            raise GatewayError(413, "batch_too_large", {"request_id": request_id})
        request_id, resolved, results, elapsed = self.run(
            body.operation, route, [(item.text, item.language) for item in body.items], body.policy, body.style
        )
        order = ("allow", "mask", "block")
        return BatchResponse(
            request_id=request_id,
            policy=resolved.ref(),
            processing_ms=elapsed,
            operation=body.operation,
            decision=max((r["decision"] for r in results), key=order.index),
            results=[BatchItemResult(id=item.id, **fields) for item, fields in zip(body.items, results)],
        )


def build_router(service: PrivacyService, dependency) -> APIRouter:
    """`dependency(route)` is the application's client-key check with rate limiting."""
    router = APIRouter(tags=["privacy"])

    def guard(route: str) -> list:
        return [Depends(dependency(route))]

    def stamp(response: Response, request_id: str) -> None:
        response.headers["X-GDS-Request-Id"] = request_id
        response.headers["Cache-Control"] = "no-store"

    @router.post("/v1/privacy/detect", response_model=DetectResponse, responses=ERROR_RESPONSES,
                 dependencies=guard("/v1/privacy/detect"), summary="Detect personal data")
    async def detect(body: TextInput, response: Response) -> dict:
        out = service.respond("detect", "/v1/privacy/detect", body)
        stamp(response, out["request_id"])
        return out

    @router.post("/v1/privacy/redact", response_model=RedactResponse, responses=ERROR_RESPONSES,
                 dependencies=guard("/v1/privacy/redact"), summary="Redact personal data (not reversible)")
    async def redact_route(body: RedactInput, response: Response) -> dict:
        out = service.respond("redact", "/v1/privacy/redact", body)
        stamp(response, out["request_id"])
        return out

    @router.post("/v1/privacy/check", response_model=CheckResponse, responses=ERROR_RESPONSES,
                 dependencies=guard("/v1/privacy/check"), summary="Decide allow, mask or block")
    async def check(body: TextInput, response: Response) -> dict:
        out = service.respond("check", "/v1/privacy/check", body)
        stamp(response, out["request_id"])
        return out

    @router.post("/v1/privacy/batch", response_model=BatchResponse, response_model_exclude_unset=True,
                 responses=ERROR_RESPONSES, dependencies=guard("/v1/privacy/batch"),
                 summary="Detect, redact or check up to 50 texts")
    async def batch(body: BatchInput, response: Response) -> BatchResponse:
        out = service.respond_batch("/v1/privacy/batch", body)
        stamp(response, out.request_id)
        return out

    @router.get("/v1/privacy/capabilities", response_model=CapabilitiesResponse, responses=ERROR_RESPONSES,
                dependencies=guard("/v1/privacy/capabilities"), summary="Languages, entity types, policies and limits")
    async def capabilities() -> CapabilitiesResponse:
        return service.capabilities()

    return router

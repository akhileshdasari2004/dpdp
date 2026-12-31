"""FastAPI application: OpenAI-compatible gateway, admin API and the static playground."""

from __future__ import annotations

import hmac
import logging
import re
import uuid
from datetime import date, datetime, time as dtime, timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from gds import __version__
from gds.config import ConfigError, Settings
from gds.ratelimit import TokenBucketLimiter
from gds.demo import RunLimiter, is_demo_path_allowed, scenario_by_id, SCENARIOS
from gds.detection import Detector
from gds.evaluation import run_evaluation
from gds.evaluation_api import build_router as build_evaluation_router
from gds.evidence import build_evidence, render_markdown, save_evidence
from gds.gateway import Gateway, GatewayError, utc_now
from gds.metrics import render_prometheus, summarise
from gds.policy import parse_policy_yaml
from gds.privacy_api import BatchInput, PrivacyService, RedactInput, TextInput, build_router
from gds.providers import ChatMessageIn, MockProvider, OllamaProvider
from gds.store import Store

STATIC_DIR = Path(__file__).parent / "static"
MOCK_ROUTE = "/v1/chat/completions"

Lang = Literal["en", "de", "fr"]


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["system", "user", "assistant"]
    content: str = Field(max_length=100_000)


class ChatRequest(BaseModel):
    """Accepted fields only. Unknown fields are rejected so that no text can hide in an unchecked field."""

    model_config = ConfigDict(extra="forbid")
    model: str = Field(min_length=1, max_length=100)
    messages: list[ChatMessage] = Field(min_length=1, max_length=100)
    stream: bool = False
    language: Lang | None = None
    temperature: float | None = Field(default=None, ge=0, le=2)  # accepted, not forwarded
    max_tokens: int | None = Field(default=None, ge=1, le=8192)  # accepted, not forwarded
    top_p: float | None = Field(default=None, ge=0, le=1)  # accepted, not forwarded


class PolicyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    yaml: str = Field(max_length=50_000)


class TextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=20_000)
    language: Lang | None = None
    model: str = Field(default="gds-mock", max_length=100)


class EvidenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: date
    end: date


_log = logging.getLogger("gds.app")


def create_app(settings: Settings, detector: Detector | None = None) -> FastAPI:
    store = Store(settings.db_path)
    profile_text = settings.policy_path.read_text(encoding="utf-8")
    _, profile_sha = parse_policy_yaml(profile_text)
    stored = store.current_policy()
    if stored is None:
        store.save_policy(profile_text, profile_sha, utc_now())
    elif stored["sha256"] != profile_sha:
        # A store keeps the policy it was given. A new default profile reaches it only when an admin replaces the policy.
        _log.warning("stored policy version %s differs from profile %s; the stored policy stays in force until "
                     "replaced with PUT /admin/policy", stored["version"], settings.profile)

    if detector is None:
        ner_model = None
        if settings.ner_model_dir:  # optional; a configured model that cannot load stops startup (fail closed)
            from gds.ner_model import NerModel

            ner_model = NerModel(settings.ner_model_dir)
        detector = Detector(ner_model=ner_model)
    if settings.profile == "ml" and getattr(detector, "ner_model", None) is None:
        # The ML profile promises the model. A detector without it would silently run a weaker profile.
        raise ConfigError("GDS_PROFILE=ml but the optional model is not attached; refusing to start")
    ollama = OllamaProvider(
        settings.ollama_base_url,
        settings.ollama_model,
        settings.provider_timeout_s,
        settings.max_provider_reply_bytes,
    )
    gateway = Gateway(
        settings,
        store,
        detector,
        providers={"mock": MockProvider(), "ollama": ollama},
        model_map={"gds-mock": ("mock", "gds-mock"), "gds-ollama": ("ollama", settings.ollama_model)},
    )

    app = FastAPI(
        title="GDPR Shield MVP",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.gateway = gateway
    app.state.store = store
    client_limiter = TokenBucketLimiter(settings.rate_limit_per_minute)

    # errors ---------------------------------------------------------------------
    @app.exception_handler(GatewayError)
    async def _gateway_error(_: Request, exc: GatewayError) -> JSONResponse:
        # Request id lets a caller correlate a refused request with its audit row. It is never input text.
        headers = {}
        if "request_id" in exc.detail:
            headers["X-GDS-Request-Id"] = str(exc.detail["request_id"])
        if "retry_after_s" in exc.detail:
            headers["Retry-After"] = str(exc.detail["retry_after_s"])
        return JSONResponse(
            status_code=exc.status, content={"error": {"code": exc.code, **exc.detail}}, headers=headers
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Do not echo input values: pydantic errors include them by default.
        # An unknown key is the caller's own text (it could be a value), so it is not repeated either.
        fields = [".".join(str(part) for part in (err["loc"][:-1] + ("unknown_field",)
                                                  if err["type"] == "extra_forbidden" else err["loc"]))
                  for err in exc.errors()]
        return JSONResponse(
            status_code=400, content={"error": {"code": "invalid_request", "fields": fields}}
        )

    @app.middleware("http")
    async def _security_headers(request: Request, call_next):  # noqa: ANN001
        # Real HTTP headers: <meta> cannot carry frame-ancestors, so anti-framing is set here.
        response = await call_next(request)
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        return response

    @app.middleware("http")
    async def _demo_guard(request: Request, call_next):  # noqa: ANN001
        # Restricted demonstration: only the paths in gds/demo.py exist. Everything else is a plain 404, so no
        # privileged or provider route can be reached, whatever credentials are sent.
        if settings.demo_mode and request.url.path in ("/ui", "/ui/", "/ui/index.html"):
            return RedirectResponse("/ui/demo.html", status_code=307)  # the operator console is not served
        if settings.demo_mode and not is_demo_path_allowed(request.url.path):
            return JSONResponse(status_code=404, content={"error": {"code": "unsupported_route"}})
        return await call_next(request)

    @app.middleware("http")
    async def _limit_body(request: Request, call_next):  # noqa: ANN001
        # Framing checks run before anything is read. The size cap depends on one well-formed Content-Length, so
        # anything ambiguous is refused: several Content-Length headers, a value that is not plain digits, or a
        # chunked body (no length at all). An HTTP/1.1 request with neither header has an empty body.
        if request.headers.get("transfer-encoding"):
            return JSONResponse(status_code=411, content={"error": {"code": "length_required"}})
        lengths = request.headers.getlist("content-length")
        if len(lengths) > 1 or (lengths and not re.fullmatch(r"[0-9]{1,12}", lengths[0].strip())):
            return JSONResponse(status_code=400, content={"error": {"code": "bad_framing"}})
        length = lengths[0].strip() if lengths else ""
        if request.method in ("POST", "PUT", "PATCH") and length not in ("", "0"):
            content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
            if content_type != "application/json":
                return JSONResponse(status_code=415, content={"error": {"code": "unsupported_media_type"}})
        if length and int(length) > settings.max_body_bytes:
            store.insert_audit(
                request_id=uuid.uuid4().hex,
                ts_utc=utc_now(),
                route="body_too_large",
                status=413,
                error_code="request_too_large",
            )
            return JSONResponse(status_code=413, content={"error": {"code": "request_too_large"}})
        return await call_next(request)

    # auth -----------------------------------------------------------------------
    def _supplied_key(request: Request) -> str:
        header = request.headers.get("authorization", "")
        if header.startswith("Bearer "):
            return header[len("Bearer ") :].strip()
        return request.headers.get("x-api-key", "").strip()

    def _authorise(request: Request, role: Literal["client", "admin"], route: str) -> None:
        supplied = _supplied_key(request)
        expected = settings.client_api_key if role == "client" else settings.admin_api_key
        other = settings.admin_api_key if role == "client" else settings.client_api_key
        request_id = uuid.uuid4().hex
        if supplied and hmac.compare_digest(supplied, expected):
            return
        if supplied and hmac.compare_digest(supplied, other):
            gateway.audit_simple(request_id, route, 403, "forbidden")
            raise GatewayError(403, "forbidden")
        gateway.audit_simple(request_id, route, 401, "unauthorised")
        raise GatewayError(401, "unauthorised")

    def client_dependency(route: str):
        def check(request: Request) -> None:
            _authorise(request, "client", route)
            # Rate limit after authentication, keyed on a digest of the client key. Refused requests are audited
            # with a fixed code and never reach detection or a provider.
            allowed, retry_after = client_limiter.allow(_supplied_key(request))
            if not allowed:
                gateway.audit_simple(uuid.uuid4().hex, route, 429, "rate_limited")
                raise GatewayError(
                    429, "rate_limited", {"retry_after_s": int(retry_after) + 1}
                )

        return check

    def require_admin_for(route: str):
        def check(request: Request) -> None:
            _authorise(request, "admin", route)

        return check


    # health ----------------------------------------------------------------------
    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    async def ready() -> JSONResponse:
        # Ready means a request could be served: the stored policy parses and the audit store answers.
        try:
            gateway.current_policy()
            ok = store.ready()
        except Exception:
            ok = False
        return JSONResponse(status_code=200 if ok else 503, content={"status": "ready" if ok else "not_ready"})

    # standalone privacy API (no provider call). Registered before the /v1 catch-all. -----
    privacy = PrivacyService(gateway, settings)
    app.state.privacy = privacy
    app.include_router(build_router(privacy, client_dependency))

    # OpenAI-compatible surface --------------------------------------------------------
    @app.get("/v1/models", dependencies=[Depends(client_dependency("/v1/models"))])
    async def list_models() -> dict:
        return {
            "object": "list",
            "data": [
                {"id": name, "object": "model", "owned_by": "gds", "provider": provider}
                for name, (provider, _) in gateway.model_map.items()
            ],
        }

    @app.post("/v1/chat/completions", dependencies=[Depends(client_dependency(MOCK_ROUTE))])
    async def chat_completions(body: ChatRequest) -> JSONResponse:
        request_id = uuid.uuid4().hex
        if body.stream:
            gateway.audit_simple(request_id, MOCK_ROUTE, 400, "streaming_not_supported")
            raise GatewayError(400, "streaming_not_supported")
        messages = [ChatMessageIn(role=m.role, content=m.content) for m in body.messages]
        try:
            result = await gateway.chat(
                request_id=request_id,
                route=MOCK_ROUTE,
                model=body.model,
                messages=messages,
                language_hint=body.language,
            )
        except GatewayError as exc:
            exc.detail["request_id"] = request_id
            raise
        return JSONResponse(content=result.body, headers=result.headers)

    @app.api_route(
        "/v1/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
        include_in_schema=False,
    )
    async def unsupported_route(path: str) -> JSONResponse:  # noqa: ARG001 - path is never recorded
        gateway.audit_simple(uuid.uuid4().hex, "unsupported_v1", 404, "unsupported_route")
        return JSONResponse(status_code=404, content={"error": {"code": "unsupported_route"}})

    # admin: policy --------------------------------------------------------------------
    @app.get("/admin/policy", dependencies=[Depends(require_admin_for("/admin/policy"))])
    async def get_policy() -> dict:
        row = store.current_policy()
        try:
            policy, _ = parse_policy_yaml(row["yaml_text"])
        except Exception:  # stored before a rule that now rejects it; PUT /admin/policy replaces it
            raise GatewayError(503, "policy_invalid_stored") from None
        return {
            "version": row["version"],
            "sha256": row["sha256"],
            "created_utc": row["created_utc"],
            "policy": policy.model_dump(),
            "yaml": row["yaml_text"],
        }

    @app.get("/admin/policy/versions", dependencies=[Depends(require_admin_for("/admin/policy/versions"))])
    async def policy_versions() -> dict:
        return {"versions": store.list_policy_versions()}

    @app.put("/admin/policy", dependencies=[Depends(require_admin_for("/admin/policy"))])
    async def put_policy(body: PolicyUpdate) -> dict:
        try:
            _, sha = parse_policy_yaml(body.yaml)
        except Exception as exc:  # generic message: YAML errors can echo policy text
            raise GatewayError(422, "policy_invalid", {"reason": type(exc).__name__}) from exc
        version = store.save_policy(body.yaml, sha, utc_now())
        store.insert_audit(
            request_id=uuid.uuid4().hex,
            ts_utc=utc_now(),
            route="/admin/policy",
            status=200,
            policy_version=version,
        )
        return {"version": version, "sha256": sha}

    # admin: playground ----------------------------------------------------------------
    @app.post("/admin/playground/analyze", dependencies=[Depends(require_admin_for("/admin/playground/analyze"))])
    async def playground_analyze(body: TextRequest) -> dict:
        # Returns the detected values to the operator who typed them. Not stored anywhere.
        return gateway.analyze_text(body.text, body.language)

    @app.post("/admin/playground/run", dependencies=[Depends(require_admin_for("/admin/playground/run"))])
    async def playground_run(body: TextRequest) -> dict:
        request_id = uuid.uuid4().hex
        try:
            result = await gateway.chat(
                request_id=request_id,
                route="/admin/playground/run",
                model=body.model,
                messages=[ChatMessageIn(role="user", content=body.text)],
                language_hint=body.language,
                trace=True,
            )
        except GatewayError as exc:
            # Same correlation as /v1/chat/completions: the operator can find the audit row by this ID.
            exc.detail["request_id"] = request_id
            raise
        return {
            "request_id": request_id,
            "provider_input": result.forwarded[0] if result.forwarded else "",
            "provider_reply_with_placeholders": result.raw_reply,
            "restored_reply": result.body["choices"][0]["message"]["content"],
        }

    # admin: standalone API from the console, and policy validation ------------------------
    def console_response(operation: str, body: TextInput) -> dict:
        # The console holds the admin key only. Same service and response shape as the /v1/privacy routes.
        out = privacy.respond(operation, "/admin/playground/privacy", body)
        out["policy"] = out["policy"].model_dump()
        if "entities" in out:
            out["entities"] = [entity.model_dump() for entity in out["entities"]]
        return out

    @app.post("/admin/playground/privacy/detect",
              dependencies=[Depends(require_admin_for("/admin/playground/privacy"))])
    async def playground_privacy_detect(body: TextInput) -> dict:
        return console_response("detect", body)

    @app.post("/admin/playground/privacy/redact",
              dependencies=[Depends(require_admin_for("/admin/playground/privacy"))])
    async def playground_privacy_redact(body: RedactInput) -> dict:
        return console_response("redact", body)

    @app.post("/admin/playground/privacy/check",
              dependencies=[Depends(require_admin_for("/admin/playground/privacy"))])
    async def playground_privacy_check(body: TextInput) -> dict:
        return console_response("check", body)

    @app.post("/admin/playground/privacy/batch",
              dependencies=[Depends(require_admin_for("/admin/playground/privacy"))])
    async def playground_privacy_batch(body: BatchInput) -> dict:
        return privacy.respond_batch("/admin/playground/privacy", body).model_dump(exclude_unset=True)

    @app.post("/admin/policy/validate", dependencies=[Depends(require_admin_for("/admin/policy/validate"))])
    async def validate_policy(body: PolicyUpdate) -> dict:
        try:
            policy, sha = parse_policy_yaml(body.yaml)
        except Exception as exc:  # generic message: YAML errors can echo policy text
            raise GatewayError(422, "policy_invalid", {"reason": type(exc).__name__}) from None
        return {"valid": True, "sha256": sha, "policy": policy.model_dump()}

    # admin: metrics (metadata only) --------------------------------------------------------
    @app.get("/admin/metrics", dependencies=[Depends(require_admin_for("/admin/metrics"))])
    async def metrics() -> PlainTextResponse:
        _, version = gateway.current_policy()
        return PlainTextResponse(render_prometheus(summarise(store), version),
                                 media_type="text/plain; version=0.0.4; charset=utf-8")

    @app.get("/admin/metrics/summary", dependencies=[Depends(require_admin_for("/admin/metrics/summary"))])
    async def metrics_summary() -> dict:
        return summarise(store)

    # admin: evaluation ----------------------------------------------------------------
    def evaluation_inputs_present() -> bool:
        # The development dataset and its manifest are withheld from the public release.
        return settings.eval_dataset_path.is_file() and settings.eval_manifest_path.is_file()

    @app.post("/admin/evaluation/run", dependencies=[Depends(require_admin_for("/admin/evaluation/run"))])
    async def evaluation_run() -> dict:
        if not evaluation_inputs_present():
            raise GatewayError(409, "evaluation_dataset_withheld")
        policy, version = gateway.current_policy()
        run = run_evaluation(
            detector,
            settings.eval_dataset_path,
            settings.eval_manifest_path,
            min_score=policy.min_score,
            allow_list=policy.normalised_allow_list(),
            thresholds=policy.entity_min_scores,
        )
        run_id = store.save_eval_run(
            ts_utc=utc_now(),
            dataset_sha256=run["dataset_sha256"],
            dataset_name=run["dataset_name"],
            policy_version=version,
            seed=run["seed"],
            metrics=run["metrics"],
            environment=run["environment"],
        )
        return {"run_id": run_id, **run}

    @app.get("/admin/evaluation/runs", dependencies=[Depends(require_admin_for("/admin/evaluation/runs"))])
    async def evaluation_runs() -> dict:
        return {"runs": store.list_eval_runs(), "dataset_available": evaluation_inputs_present()}

    app.include_router(build_evaluation_router(gateway, store, settings, require_admin_for))

    # admin: evidence and audit -----------------------------------------------------------
    @app.post("/admin/evidence/export", dependencies=[Depends(require_admin_for("/admin/evidence/export"))])
    async def evidence_export(body: EvidenceRequest) -> dict:
        if body.end < body.start:
            raise GatewayError(422, "invalid_range")
        start_utc = datetime.combine(body.start, dtime.min, tzinfo=timezone.utc).isoformat(timespec="seconds")
        end_utc = datetime.combine(body.end, dtime.min, tzinfo=timezone.utc).isoformat(timespec="seconds")
        evidence = build_evidence(store, settings, start_utc, end_utc)
        markdown = render_markdown(evidence)
        try:
            paths = save_evidence(settings.export_dir, body.start, body.end, evidence, markdown)
        except OSError:
            # Fixed code only: the OS error text can contain a file path, which is not returned to the client.
            raise GatewayError(500, "export_write_failed") from None
        return {"evidence": evidence, "markdown": markdown, "files": paths}

    @app.get("/admin/audit", dependencies=[Depends(require_admin_for("/admin/audit"))])
    async def audit(limit: int = 100) -> dict:
        return {"rows": store.query_audit(None, None, limit=max(1, min(limit, 500)))}

    # playground UI (static, no external assets) -------------------------------------------
    # demo mode: predefined synthetic scenarios only (gds/demo.py). Visitors cannot submit text. ----------
    limiter = RunLimiter()

    if settings.demo_mode:  # the /demo routes exist only in the public-demo profile (architecture 3.1 and 10.1)
        @app.get("/demo/scenarios")
        async def demo_scenarios() -> dict:
            return {
                "provider": "mock: simulated responses, no model used",
                "scenarios": [
                    {
                        "id": s.scenario_id, "language": s.language, "title": s.title, "summary": s.summary,
                        "text": s.text, "expected": s.expected,
                    }
                    for s in SCENARIOS
                ],
            }

        @app.post("/demo/scenarios/{scenario_id}/run")
        async def demo_run(scenario_id: str) -> dict:
            # No request body is read. The only input is the scenario ID, which must be in the predefined list.
            scenario = scenario_by_id(scenario_id)
            if scenario is None:
                raise GatewayError(404, "unknown_scenario")
            if not limiter.allow():
                raise GatewayError(429, "rate_limited")
            request_id = uuid.uuid4().hex
            analysis = gateway.analyze_text(scenario.text, scenario.language)
            try:
                result = await gateway.chat(
                    request_id=request_id,
                    route="/demo/run",
                    model="gds-mock",
                    messages=[ChatMessageIn(role="user", content=scenario.text)],
                    language_hint=scenario.language,
                    trace=True,
                )
            except GatewayError as exc:
                # A refusal still shows what was detected and which action applied: that is what the demo is for.
                exc.detail["request_id"] = request_id
                exc.detail["original_text"] = scenario.text
                exc.detail["entities"] = analysis["entities"]
                raise
            return {
                "request_id": request_id,
                "scenario": {"id": scenario.scenario_id, "title": scenario.title, "expected": scenario.expected},
                "original_text": scenario.text,
                "entities": analysis["entities"],
                "policy_version": analysis["policy_version"],
                "provider_input": result.forwarded[0] if result.forwarded else "",
                "provider_reply_with_placeholders": result.raw_reply,
                "restored_reply": result.body["choices"][0]["message"]["content"],
            }

        @app.get("/demo/summary")
        async def demo_summary() -> dict:
            # Metadata only: counts from the audit log. No text, no values.
            rows = [row for row in store.query_audit(None, None, limit=500) if row.get("route") == "/demo/run"]
            return {
                "requests": len(rows),
                "forwarded_masked_or_unchanged": sum(1 for row in rows if row.get("status") == 200),
                "blocked_by_policy": sum(1 for row in rows if row.get("status") == 422),
                "other": sum(1 for row in rows if row.get("status") not in (200, 422)),
                "note": "Counts from the demonstration audit log. Metadata only; no text is stored.",
            }

    if not settings.demo_mode:
        app.mount("/ui", StaticFiles(directory=STATIC_DIR, html=True), name="ui")
    else:
        app.mount("/ui", StaticFiles(directory=STATIC_DIR, html=False), name="ui")
    return app

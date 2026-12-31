"""Synchronous client for a self-hosted GDPR Shield server."""

from __future__ import annotations

import ipaddress
import json
import os
import re
import time
from collections.abc import Callable, Iterable, Mapping
from typing import Any, TypeVar

import httpx

from .errors import (
    APIError,
    AuthenticationError,
    BlockedByPolicyError,
    ConfigurationError,
    GDPRShieldError,
    RateLimitError,
    RequestTimeoutError,
    ResponseError,
    ServiceUnavailableError,
    TransportError,
    ValidationError,
)
from .models import (
    BatchItem,
    BatchItemResult,
    BatchResult,
    Capabilities,
    ChatResult,
    CheckResult,
    DetectResult,
    Entity,
    Limits,
    PolicyRef,
    RedactResult,
)

DEFAULT_BASE_URL = "http://127.0.0.1:8080"
API_KEY_ENV = "GDS_CLIENT_API_KEY"  # pragma: allowlist secret
MAX_RETRY_WAIT_S = 60.0
_DECISIONS = ("allow", "mask", "block")
_CODE = re.compile(r"[a-z0-9_]{1,64}")
_TOKEN = re.compile(r"[A-Za-z0-9._:\[\]-]{1,128}")
T = TypeVar("T")


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _check_base_url(base_url: str, allow_insecure: bool) -> str:
    try:
        url = httpx.URL(base_url)
    except (httpx.InvalidURL, TypeError):
        url = None
    if url is None or url.scheme not in ("http", "https") or not url.host:
        raise ConfigurationError("base_url_invalid")
    if url.userinfo or url.query or url.fragment:
        raise ConfigurationError("base_url_invalid")
    if url.scheme == "http" and not allow_insecure and not _is_loopback(url.host):
        # Request text and the API key would cross the network in clear.
        raise ConfigurationError("insecure_base_url")
    return str(url).rstrip("/")


class GDPRShield:
    """Client for the standalone privacy API and the chat gateway.

    `api_key` defaults to the environment variable GDS_CLIENT_API_KEY. `timeout` applies to privacy calls and
    `chat_timeout` to `chat`. Nothing is retried unless `max_retries` is set above 0, because a retry sends the
    text again. Environment proxy settings are ignored unless `trust_env=True`, and redirects are never followed.

    Pass `http_client` to supply your own `httpx.Client` (its own timeout, proxy and TLS settings then apply).
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        *,
        timeout: float = 10.0,
        chat_timeout: float = 60.0,
        max_retries: int = 0,
        allow_insecure: bool = False,
        trust_env: bool = False,
        http_client: httpx.Client | None = None,
    ) -> None:
        key = api_key if api_key is not None else os.environ.get(API_KEY_ENV, "")
        if not key:
            raise ConfigurationError("api_key_missing")
        if not all("!" <= ch <= "~" for ch in key):  # a bad header value would be quoted in a library error
            raise ConfigurationError("api_key_invalid_characters")
        self._api_key = key
        self.base_url = _check_base_url(base_url, allow_insecure)
        self.max_retries = max(0, int(max_retries))
        self._chat_timeout = chat_timeout
        self._owns_client = http_client is None
        self._http = http_client or httpx.Client(timeout=timeout, trust_env=trust_env)

    def __repr__(self) -> str:
        return f"GDPRShield(base_url={self.base_url!r})"

    def __enter__(self) -> "GDPRShield":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_client:
            self._http.close()

    # privacy API --------------------------------------------------------------------------------------------
    def detect(self, text: str, *, language: str = "auto", policy: str = "active",
               timeout: float | None = None) -> DetectResult:
        body = {"text": text, "language": language, "policy": policy}
        return self._call("POST", "/v1/privacy/detect", body, timeout, lambda d, _: DetectResult(
            **_item(d), **_envelope(d), entities=_entities(d["entities"])))

    def redact(self, text: str, *, language: str = "auto", policy: str = "active", style: str = "numbered",
               timeout: float | None = None) -> RedactResult:
        """Replace every mask and block span. The replacement cannot be reversed."""
        body = {"text": text, "language": language, "policy": policy, "style": style}
        return self._call("POST", "/v1/privacy/redact", body, timeout, lambda d, _: RedactResult(
            **_item(d), **_envelope(d), entities=_entities(d["entities"]),
            redacted_text=_string(d["redacted_text"])))

    def check(self, text: str, *, language: str = "auto", policy: str = "active",
              timeout: float | None = None) -> CheckResult:
        """Ask for the decision only. Call `.raise_if_blocked()` on the result to fail closed."""
        body = {"text": text, "language": language, "policy": policy}
        return self._call("POST", "/v1/privacy/check", body, timeout, lambda d, _: CheckResult(
            **_item(d), **_envelope(d), blocking_types=tuple(d["blocking_types"]),
            masking_types=tuple(d["masking_types"])))

    def batch(self, operation: str, items: Iterable[str | BatchItem | Mapping[str, str]], *,
              policy: str = "active", style: str = "numbered", timeout: float | None = None) -> BatchResult:
        """Run detect, redact or check on several texts. A plain string gets its position as its id."""
        payload: list[Any] = []
        for index, item in enumerate(items):
            if isinstance(item, str):
                payload.append({"id": str(index), "text": item})
            elif isinstance(item, BatchItem):
                payload.append({"id": item.id, "text": item.text, "language": item.language})
            else:
                payload.append(dict(item))
        body = {"operation": operation, "items": payload, "policy": policy, "style": style}
        return self._call("POST", "/v1/privacy/batch", body, timeout, lambda d, _: _batch(d))

    def capabilities(self, *, timeout: float | None = None) -> Capabilities:
        return self._call("GET", "/v1/privacy/capabilities", None, timeout, lambda d, _: Capabilities(
            languages=tuple(d["languages"]),
            entity_types=tuple(d["entity_types"]),
            operations=tuple(d["operations"]),
            policies=tuple(d["policies"]),
            redaction_styles=tuple(d["redaction_styles"]),
            decisions=tuple(d["decisions"]),
            offsets=d["offsets"],
            reversible=d["reversible"],
            limits=Limits(**{name: d["limits"][name] for name in Limits.__dataclass_fields__}),
            ner_model_attached=d["ner_model_attached"],
        ))

    # health ---------------------------------------------------------------------------------------------------
    def health(self, *, timeout: float | None = None) -> bool:
        """True when the process answers. Sends no API key."""
        return self._call("GET", "/health", None, timeout, lambda d, _: d["status"] == "ok", auth=False)

    def ready(self, *, timeout: float | None = None) -> bool:
        """False when the server says it cannot serve a request (503). Connection problems raise."""
        try:
            return self._call("GET", "/ready", None, timeout, lambda d, _: d["status"] == "ready", auth=False)
        except ServiceUnavailableError:
            return False

    # gateway --------------------------------------------------------------------------------------------------
    def chat(self, messages: Iterable[Mapping[str, str]], *, model: str = "gds-mock",
             language: str | None = None, timeout: float | None = None) -> ChatResult:
        """Send an OpenAI-style chat through the gateway. The server masks before calling the provider.

        Raises `BlockedByPolicyError` when the request (422) or the provider reply (502) is blocked.
        `language` is en, de or fr; omit it to let the server choose per message.
        """
        body: dict[str, Any] = {"model": model, "messages": [dict(m) for m in messages]}
        if language is not None:
            body["language"] = language

        def parse(data: dict[str, Any], headers: httpx.Headers) -> ChatResult:
            choice = data["choices"][0]
            version = headers.get("x-gds-policy-version", "")
            return ChatResult(
                id=data["id"],
                model=data["model"],
                content=_string(choice["message"]["content"]),
                finish_reason=choice["finish_reason"],
                request_id=headers.get("x-gds-request-id"),
                provider=headers.get("x-gds-provider"),
                policy_version=int(version) if version.isdigit() else None,
                mode=headers.get("x-gds-mode"),
                entity_counts=_header_counts(headers.get("x-gds-entities", "none")),
            )

        if timeout is None and self._owns_client:
            timeout = self._chat_timeout
        return self._call("POST", "/v1/chat/completions", body, timeout, parse)

    # transport ------------------------------------------------------------------------------------------------
    def _call(self, method: str, path: str, body: dict[str, Any] | None, timeout: float | None,
              parse: Callable[[Any, httpx.Headers], T], *, auth: bool = True) -> T:
        content = None
        if body is not None:
            try:
                content = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")
            except (TypeError, ValueError):  # UnicodeEncodeError carries the whole text, so it must not propagate
                pass
            if content is None:
                raise ValidationError("request_not_encodable")
        attempt = 0
        while True:
            try:
                return self._once(method, path, content, timeout, parse, auth)
            except (RateLimitError, ServiceUnavailableError, TransportError) as exc:
                if attempt >= self.max_retries:
                    raise
                wait = getattr(exc, "retry_after", None)
                wait = 0.5 * 2**attempt if wait is None else wait
                if wait > MAX_RETRY_WAIT_S:
                    raise
            time.sleep(wait)
            attempt += 1

    def _once(self, method: str, path: str, content: bytes | None, timeout: float | None,
              parse: Callable[[Any, httpx.Headers], T], auth: bool) -> T:
        headers = {"Accept": "application/json"}
        if auth:
            headers["Authorization"] = f"Bearer {self._api_key}"
        if content is not None:
            headers["Content-Type"] = "application/json"
        extra: dict[str, Any] = {} if timeout is None else {"timeout": timeout}
        # Raise outside the except blocks: library exceptions hold the request (body and key), and raising
        # inside would keep them reachable through __context__.
        failure: GDPRShieldError | None = None
        response: httpx.Response | None = None
        try:
            response = self._http.request(
                method, self.base_url + path, content=content, headers=headers, follow_redirects=False, **extra
            )
        except httpx.TimeoutException:
            failure = RequestTimeoutError("timeout")
        except (httpx.HTTPError, httpx.InvalidURL):
            failure = TransportError("transport_error")
        if failure is not None or response is None:
            raise failure or TransportError("transport_error")

        request_id = _token(response.headers.get("x-gds-request-id"))
        try:
            data = response.json()
        except ValueError:
            data = None
        if response.status_code != 200:
            raise _api_error(response.status_code, data, response.headers, request_id)
        result: T | None = None
        try:
            result = parse(data, response.headers)
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            failure = ResponseError("invalid_response", status=200, request_id=request_id)
        if failure is not None:
            raise failure
        return result  # type: ignore[return-value]


# parsing ------------------------------------------------------------------------------------------------------
def _string(value: Any) -> str:
    if not isinstance(value, str):
        raise TypeError("expected a string")
    return value


def _decision(value: Any) -> str:
    if value not in _DECISIONS:  # an unknown decision must never be read as allow
        raise ValueError("unknown decision")
    return value


def _envelope(data: Mapping[str, Any]) -> dict[str, Any]:
    policy = data["policy"]
    return {
        "request_id": data["request_id"],
        # batch responses leave out `version` for built-in profiles instead of sending null
        "policy": PolicyRef(policy["name"], policy.get("version"), policy["sha256"], policy["mode"]),
        "processing_ms": data["processing_ms"],
    }


def _item(data: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "language": data["language"],
        "language_source": data["language_source"],
        "decision": _decision(data["decision"]),
        "entity_counts": dict(data["entity_counts"]),
        "action_counts": dict(data["action_counts"]),
    }


def _entities(rows: Iterable[Mapping[str, Any]]) -> tuple[Entity, ...]:
    return tuple(
        Entity(row["type"], row["start"], row["end"], row["score"], row["source"], row["action"]) for row in rows
    )


def _optional(row: Mapping[str, Any], name: str, convert: Callable[[Any], Any]) -> Any:
    value = row.get(name)
    return None if value is None else convert(value)


def _batch(data: Mapping[str, Any]) -> BatchResult:
    if data["operation"] == "redact":
        for row in data["results"]:
            _string(row["redacted_text"])  # a missing redaction must not be read as "nothing to redact"
    results = tuple(
        BatchItemResult(
            id=row["id"],
            **_item(row),
            entities=_optional(row, "entities", _entities),
            redacted_text=_optional(row, "redacted_text", _string),
            blocking_types=_optional(row, "blocking_types", tuple),
            masking_types=_optional(row, "masking_types", tuple),
        )
        for row in data["results"]
    )
    return BatchResult(**_envelope(data), operation=data["operation"], decision=_decision(data["decision"]),
                       results=results)


def _header_counts(value: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for part in value.split(","):
        name, _, number = part.partition(":")
        if number.isdigit():
            counts[name] = int(number)
    return counts


def _token(value: Any) -> str | None:
    return value if isinstance(value, str) and _TOKEN.fullmatch(value) else None


def _api_error(status: int, data: Any, headers: httpx.Headers, request_id: str | None) -> GDPRShieldError:
    """Build an error from fixed identifiers only. Anything that does not look like one is dropped."""
    error = data.get("error") if isinstance(data, dict) else None
    error = error if isinstance(error, dict) else {}
    code = error.get("code")
    code = code if isinstance(code, str) and _CODE.fullmatch(code) else "http_error"
    common: dict[str, Any] = {"status": status, "request_id": _token(error.get("request_id")) or request_id}
    if code in ("blocked_by_policy", "provider_reply_blocked"):
        raw = error.get("entity_counts")
        counts = {k: v for k, v in raw.items() if _token(k) and isinstance(v, int)} if isinstance(raw, dict) else {}
        return BlockedByPolicyError(code, entity_counts=counts, **common)
    if status in (401, 403):
        return AuthenticationError(code, **common)
    if status == 429:
        wait = error.get("retry_after_s", headers.get("retry-after"))
        try:
            retry_after = None if wait is None else max(0.0, float(wait))
        except (TypeError, ValueError):
            retry_after = None
        return RateLimitError(code, retry_after=retry_after, **common)
    if status in (502, 503, 504):
        return ServiceUnavailableError(code, **common)
    if status in (400, 411, 413, 415, 422):
        raw = error.get("fields")
        fields = tuple(f for f in raw if _token(f)) if isinstance(raw, list) else ()
        return ValidationError(code, fields=fields, **common)
    return APIError(code, **common)

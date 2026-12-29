"""Request pipeline:

detect -> decide -> audit (pending) -> mask -> provider -> scan reply -> restore authorised placeholders -> audit (final)

Fail closed at every step: detection error, audit write failure, masking error, provider error, reply-scan
error or a blocked value in the reply all stop the request before anything is returned to the caller.
The request-scoped placeholder map is closed in `finally`, on success and on every failure path.

Error messages and audit rows never contain input text, provider text or detected values. Exceptions from
the detector or provider are replaced with fixed codes and raised `from None`, so their messages are not
chained into tracebacks.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from gds.config import Settings
from gds.detection import Detection, Detector, detect_language
from gds.masking import RequestMap
from gds.policy import Policy, decide, parse_policy_yaml
from gds.providers import ChatMessageIn, MockProvider, Provider, ProviderError
from gds.store import Store


class GatewayError(Exception):
    def __init__(self, status: int, code: str, detail: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.detail = detail or {}


# Name, place and organisation spans come from statistical NER. In provider replies they produce false
# positives on ordinary words ("die", "Ihre"), so the standard profile does not scan them in replies.
# Structured identifiers (email, phone, IBAN, card, national IDs, IP, key-like strings) are always scanned.
# The strict profile sets policy `reply_scan_ner_types: true` and scans these types as well.
REPLY_UNSCANNED_TYPES = frozenset({"PERSON", "LOCATION", "ORGANIZATION"})


@dataclass
class ChatResult:
    body: dict[str, Any]
    headers: dict[str, str]
    forwarded: list[str] = field(default_factory=list)  # masked texts sent to the provider (playground only)
    raw_reply: str = ""  # provider reply before scanning and restoration (playground only)


@dataclass(frozen=True)
class ReplyStats:
    unresolved: int  # placeholder-shaped tokens not issued by this request (replaced by a marker)
    restored: int  # placeholders restored from this request's map
    redacted: int  # new sensitive values found in the reply and replaced (not restorable)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Gateway:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        detector: Detector,
        providers: dict[str, Provider],
        model_map: dict[str, tuple[str, str]],
    ) -> None:
        self.settings = settings
        self.store = store
        self.detector = detector
        self.providers = providers
        self.model_map = model_map

    # policy -------------------------------------------------------------------
    def current_policy(self) -> tuple[Policy, int]:
        row = self.store.current_policy()
        if row is None:
            raise GatewayError(503, "policy_missing")
        try:
            policy, _ = parse_policy_yaml(row["yaml_text"])
        except Exception as exc:  # a stored policy that no longer validates must stop all traffic
            raise GatewayError(503, "policy_invalid_stored") from None
        return policy, int(row["version"])

    # audit helpers ------------------------------------------------------------
    def audit_simple(self, request_id: str, route: str, status: int, error_code: str | None) -> None:
        self.store.insert_audit(
            request_id=request_id,
            ts_utc=utc_now(),
            route=route,
            status=status,
            error_code=error_code,
        )

    def _finish_error(self, request_id: str, started: float, status: int, code: str) -> None:
        self.store.update_audit(
            request_id,
            status=status,
            error_code=code,
            latency_ms=(time.perf_counter() - started) * 1000,
        )

    # masking ------------------------------------------------------------------
    @staticmethod
    def _mask_messages(
        per_message: list[tuple[ChatMessageIn, str, list[Detection]]],
        decisions: list[Any],
        policy: Policy,
        request_map: RequestMap,
    ) -> list[ChatMessageIn]:
        forwarded: list[ChatMessageIn] = []
        for (message, _, _), decision in zip(per_message, decisions):
            if policy.mode == "enforce":
                to_mask = [det for det, action in decision.actions if action == "mask"]
                text = request_map.mask(message.content, to_mask)
            else:  # monitor mode records decisions but forwards the original text
                text = message.content
            forwarded.append(ChatMessageIn(role=message.role, content=text))
        return forwarded

    # reply scanning -------------------------------------------------------------
    def _scan_and_restore_reply(
        self,
        reply_text: str,
        request_map: RequestMap,
        policy: Policy,
        language: str,
        allow: frozenset[str],
        echoed: bool = False,
    ) -> tuple[str, ReplyStats]:
        """Scan the provider reply before any restoration.

        1. Placeholder-shaped tokens not issued by this request are replaced with UNRESOLVED_MARKER.
        2. The reply is analysed for structured sensitive values (NER-only types are excluded, see
           REPLY_UNSCANNED_TYPES). Spans that are this request's own placeholders are ignored.
        3. A new value whose policy action is block stops the response (502). A new value whose action is mask
           is replaced with a non-restorable redaction marker. Monitor mode only counts, it does not alter text.
        4. Only placeholders issued by this request's map are restored, in a single pass.

        `echoed` means the reply is the built-in mock's label followed by the last user message exactly as it was
        sent. It holds no new name, place or organisation, so those types are not redacted; structured identifiers
        still are.
        """
        text, unresolved = request_map.neutralise_unknown(reply_text)
        detections = self.detector.analyze(
            text,
            language,
            min_score=policy.min_score,
            allow_list=allow,
            strict_credentials=policy.strict_credentials,
            uncertain=policy.uncertain_detections,
            thresholds=policy.entity_min_scores,
        )
        protected = request_map.issued_spans(text)
        skipped_types = frozenset() if policy.reply_scan_ner_types and not echoed else REPLY_UNSCANNED_TYPES
        new_values = [
            det
            for det in detections
            if det.entity_type not in skipped_types
            and not any(det.start < end and start < det.end for start, end in protected)
        ]
        decision = decide(new_values, policy)
        if decision.blocked:
            raise GatewayError(502, "provider_reply_blocked", {"entity_counts": decision.entity_counts})

        redacted = 0
        if policy.mode == "enforce":
            pieces: list[str] = []
            cursor = 0
            for det, action in sorted(decision.actions, key=lambda pair: pair[0].start):
                if action != "mask":
                    continue
                pieces.append(text[cursor : det.start])
                pieces.append(f"[REDACTED:{det.entity_type}]")
                cursor = det.end
                redacted += 1
            pieces.append(text[cursor:])
            text = "".join(pieces)

        restored, restored_count, unresolved_after = request_map.restore(text)
        stats = ReplyStats(
            unresolved=unresolved + unresolved_after,
            restored=restored_count,
            redacted=redacted,
        )
        return restored, stats

    # chat ----------------------------------------------------------------------
    async def chat(
        self,
        *,
        request_id: str,
        route: str,
        model: str,
        messages: list[ChatMessageIn],
        language_hint: str | None,
        trace: bool = False,
    ) -> ChatResult:
        started = time.perf_counter()
        if model not in self.model_map:
            self.audit_simple(request_id, route, 400, "model_not_found")
            raise GatewayError(400, "model_not_found")
        provider_name, provider_model = self.model_map[model]
        provider = self.providers[provider_name]
        policy, policy_version = self.current_policy()
        allow = policy.normalised_allow_list()

        # 1. detect ------------------------------------------------------------
        per_message: list[tuple[ChatMessageIn, str, list[Detection]]] = []
        try:
            for message in messages:
                language = detect_language(message.content, language_hint)
                detections = self.detector.analyze(
                    message.content,
                    language,
                    min_score=policy.min_score,
                    allow_list=allow,
                    strict_credentials=policy.strict_credentials,
                    uncertain=policy.uncertain_detections,
                    thresholds=policy.entity_min_scores,
                )
                per_message.append((message, language, detections))
        except Exception:  # detector failure must never forward raw text
            self.audit_simple(request_id, route, 503, "detection_unavailable")
            raise GatewayError(503, "detection_unavailable") from None

        # 2. decide ------------------------------------------------------------
        decisions = [decide(dets, policy) for _, _, dets in per_message]
        entity_counts: dict[str, int] = {}
        action_counts: dict[str, int] = {"allow": 0, "mask": 0, "block": 0}
        for decision in decisions:
            for key, value in decision.entity_counts.items():
                entity_counts[key] = entity_counts.get(key, 0) + value
            for key, value in decision.action_counts.items():
                action_counts[key] += value
        languages = ",".join(sorted({lang for _, lang, _ in per_message}))
        reply_language = per_message[-1][1] if per_message else "en"

        if any(d.blocked for d in decisions):
            try:
                self.store.insert_audit(
                    request_id=request_id,
                    ts_utc=utc_now(),
                    route=route,
                    status=422,
                    provider=provider_name,
                    model=model,
                    policy_version=policy_version,
                    mode=policy.mode,
                    languages=languages,
                    entity_counts=entity_counts,
                    action_counts=action_counts,
                    latency_ms=(time.perf_counter() - started) * 1000,
                    error_code="blocked_by_policy",
                )
            except Exception:
                # Nothing was forwarded, but the refusal must still be recorded. Report that the audit failed.
                raise GatewayError(503, "audit_unavailable") from None
            raise GatewayError(422, "blocked_by_policy", {"entity_counts": entity_counts})

        # 3. audit before forwarding (pending row; a failure here means nothing is sent) -----
        try:
            self.store.insert_audit(
                request_id=request_id,
                ts_utc=utc_now(),
                route=route,
                status=None,
                provider=provider_name,
                model=model,
                policy_version=policy_version,
                mode=policy.mode,
                languages=languages,
                entity_counts=entity_counts,
                action_counts=action_counts,
            )
        except Exception as exc:
            raise GatewayError(503, "audit_unavailable") from None

        # 4. mask, forward, scan reply, restore ------------------------------------
        request_map = RequestMap()
        try:
            try:
                forwarded = self._mask_messages(per_message, decisions, policy, request_map)
            except Exception:
                self._finish_error(request_id, started, 503, "masking_failed")
                raise GatewayError(503, "masking_failed") from None

            try:
                reply = await provider.chat(forwarded, provider_model)
            except ProviderError as exc:
                status = 504 if exc.code == "provider_timeout" else 502
                self._finish_error(request_id, started, status, exc.code)
                raise GatewayError(status, exc.code) from None
            except Exception:  # any other adapter failure: fixed code, no message, no chained traceback
                self._finish_error(request_id, started, 502, "provider_error")
                raise GatewayError(502, "provider_error") from None

            try:
                # Only the built-in mock, and only its exact synthetic echo. No real provider can qualify, whatever it says.
                echoed = type(provider) is MockProvider and reply.text == MockProvider.expected_reply(forwarded)
                restored, stats = self._scan_and_restore_reply(
                    reply.text, request_map, policy, reply_language, allow, echoed
                )
            except GatewayError as exc:
                self._finish_error(request_id, started, exc.status, exc.code)
                raise
            except Exception:  # privacy engine failure on the reply: fail closed
                self._finish_error(request_id, started, 503, "reply_scan_unavailable")
                raise GatewayError(503, "reply_scan_unavailable") from None
        finally:
            request_map.clear()

        latency_ms = (time.perf_counter() - started) * 1000
        try:
            self.store.update_audit(
                request_id,
                status=200,
                restored_count=stats.restored,
                unrestored_count=stats.unresolved,
                reply_redacted_count=stats.redacted,
                latency_ms=latency_ms,
            )
        except Exception:
            # The masked request was forwarded, but the completed-request record could not be written. The reply
            # is withheld rather than returned without a record. The audit row stays pending for reconciliation.
            raise GatewayError(503, "audit_unavailable") from None
        body = {
            "id": f"chatcmpl-{request_id}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": restored},
                    "finish_reason": "stop",
                }
            ],
        }
        headers = {
            "X-GDS-Request-Id": request_id,
            "X-GDS-Provider": provider_name,
            "X-GDS-Policy-Version": str(policy_version),
            "X-GDS-Mode": policy.mode,
            "X-GDS-Entities": _compact_counts(entity_counts),
        }
        return ChatResult(
            body=body,
            headers=headers,
            forwarded=[m.content for m in forwarded] if trace else [],
            raw_reply=reply.text if trace else "",
        )

    # playground helper: analysis only, no provider call -----------------------
    def analyze_text(self, text: str, language_hint: str | None) -> dict[str, Any]:
        policy, policy_version = self.current_policy()
        language = detect_language(text, language_hint)
        detections = self.detector.analyze(
            text,
            language,
            min_score=policy.min_score,
            allow_list=policy.normalised_allow_list(),
            strict_credentials=policy.strict_credentials,
            uncertain=policy.uncertain_detections,
            thresholds=policy.entity_min_scores,
        )
        decision = decide(detections, policy)
        request_map = RequestMap()
        try:
            masked = request_map.mask(
                text, [det for det, action in decision.actions if action == "mask"]
            ) if policy.mode == "enforce" else text
        finally:
            request_map.clear()
        return {
            "language": language,
            "policy_version": policy_version,
            "mode": policy.mode,
            "entities": [
                {
                    "type": det.entity_type,
                    "start": det.start,
                    "end": det.end,
                    "score": round(det.score, 3),
                    "value": det.value,
                    "action": action,
                }
                for det, action in decision.actions
            ],
            "blocked": decision.blocked,
            "entity_counts": decision.entity_counts,
            "action_counts": decision.action_counts,
            "masked_text": masked,
        }


def _compact_counts(counts: dict[str, int]) -> str:
    return ",".join(f"{k}:{v}" for k, v in sorted(counts.items())) or "none"

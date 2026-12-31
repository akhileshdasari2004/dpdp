"""Engine adapters for the cross-engine evaluation.

An adapter answers one question for a text: which spans does this engine find, and which of them would it
remove? To add an engine, subclass `Engine`, implement `analyze`, and pass it as `module.path:ClassName` to
`gdpr-shield compare --engine` (command line only: the HTTP API never imports code named by a request).
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from importlib import metadata
from typing import Any

from gds.config import REPO_ROOT
from gds.policy import Policy, decide, parse_policy_yaml
from gds.recognizers import LANGUAGES


@dataclass(frozen=True)
class Finding:
    type: str
    start: int
    end: int
    redacted: bool = True


class EngineUnavailable(RuntimeError):
    """The engine cannot run here. It is reported as unavailable, never as a score."""


class Engine:
    id = "engine"
    label = "Engine"
    reversible = False  # True when the engine can restore what it masked inside one request

    def describe(self) -> dict[str, Any]:
        return {}

    def analyze(self, text: str, language: str) -> list[Finding]:
        raise NotImplementedError

    def round_trip(self, text: str, findings: list[Finding]) -> bool | None:
        """Mask then restore; True when the original text comes back. None when the engine cannot restore."""
        return None


def _version(package: str) -> str:
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return "not installed"


class GdsEngine(Engine):
    """This project's detector with a policy applied, as the gateway and the privacy API apply it."""

    reversible = True

    def __init__(self, engine_id: str, label: str, policy: Policy, policy_sha256: str, detector=None) -> None:
        self.id = engine_id
        self.label = label
        self.policy = policy
        self.policy_sha256 = policy_sha256
        if detector is None:
            from gds.detection import Detector

            detector = Detector()
        self.detector = detector

    def describe(self) -> dict[str, Any]:
        return {
            "policy_sha256": self.policy_sha256,
            "min_score": self.policy.min_score,
            "policy_mode": self.policy.mode,
            "presidio_analyzer": _version("presidio-analyzer"),
            "spacy": _version("spacy"),
            "ner_model_attached": getattr(self.detector, "ner_model", None) is not None,
            "removes": "spans whose policy action is mask or block",
        }

    def analyze(self, text: str, language: str) -> list[Finding]:
        policy = self.policy
        detections = self.detector.analyze(
            text,
            language,
            min_score=policy.min_score,
            allow_list=policy.normalised_allow_list(),
            strict_credentials=policy.strict_credentials,
            uncertain=policy.uncertain_detections,
            thresholds=policy.entity_min_scores,
        )
        return [Finding(det.entity_type, det.start, det.end, action != "allow")
                for det, action in decide(detections, policy).actions]

    def round_trip(self, text: str, findings: list[Finding]) -> bool:
        from gds.detection import Detection
        from gds.masking import RequestMap

        spans = [Detection(f.type, f.start, f.end, 1.0, text[f.start : f.end], "en") for f in findings if f.redacted]
        request_map = RequestMap()
        try:
            restored, _, unresolved = request_map.restore(request_map.mask(text, spans))
        finally:
            request_map.clear()
        return restored == text and unresolved == 0


def _outermost(results: list[Any]) -> list[Any]:
    """Drop spans contained in another span; return the rest in text order."""
    kept: list[Any] = []
    for result in sorted(results, key=lambda r: (-(r.end - r.start), -r.score, r.start)):
        if not any(other.start <= result.start and result.end <= other.end for other in kept):
            kept.append(result)
    return sorted(kept, key=lambda r: r.start)


class PlainPresidioEngine(Engine):
    """Microsoft Presidio as it comes: default recognizers, no score threshold, the same spaCy md models.

    No custom recognizers, no text normalisation, no policy. Everything it reports is treated as removed.
    """

    id = "presidio-plain"
    label = "Plain Microsoft Presidio"

    def __init__(self) -> None:
        try:
            from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
            from presidio_analyzer.nlp_engine import NlpEngineProvider

            from gds.detection import SPACY_MODELS

            nlp_engine = NlpEngineProvider(
                nlp_configuration={
                    "nlp_engine_name": "spacy",
                    "models": [{"lang_code": lang, "model_name": SPACY_MODELS[lang]} for lang in LANGUAGES],
                }
            ).create_engine()
            registry = RecognizerRegistry(supported_languages=list(LANGUAGES))
            registry.load_predefined_recognizers(languages=list(LANGUAGES), nlp_engine=nlp_engine)
            self.analyzer = AnalyzerEngine(
                nlp_engine=nlp_engine, registry=registry, supported_languages=list(LANGUAGES)
            )
        except (ImportError, OSError) as exc:
            raise EngineUnavailable(f"Presidio could not be loaded ({type(exc).__name__})") from exc

    def describe(self) -> dict[str, Any]:
        return {
            "presidio_analyzer": _version("presidio-analyzer"),
            "spacy": _version("spacy"),
            "recognizers": "Presidio predefined defaults for en, de, fr",
            "score_threshold": 0.0,
            "removes": "every span reported; spans contained in another span are dropped",
        }

    def analyze(self, text: str, language: str) -> list[Finding]:
        results = self.analyzer.analyze(text=text, language=language)
        return [Finding(r.entity_type, r.start, r.end) for r in _outermost(results)]


# Recognizers that ship with Presidio but are not loaded for every language by default.
CONFIGURED_RECOGNIZERS = (
    "CreditCardRecognizer", "DeTaxIdRecognizer", "DePassportRecognizer", "EsNifRecognizer", "EsNieRecognizer",
    "ItFiscalCodeRecognizer", "ItPassportRecognizer", "UkNinoRecognizer", "UkPassportRecognizer",
    "UsPassportRecognizer",
)
# The types the built-in comparison set labels, under Presidio's names. Anything else is not asked for, so Presidio
# is not charged with over-redacting types the labels do not cover.
CONFIGURED_ENTITIES = (
    "PERSON", "LOCATION", "ORGANIZATION", "EMAIL_ADDRESS", "PHONE_NUMBER", "IBAN_CODE", "CREDIT_CARD",
    "IP_ADDRESS", "DATE_TIME", "DE_TAX_ID", "DE_PASSPORT", "ES_NIF", "ES_NIE", "IT_FISCAL_CODE", "IT_PASSPORT",
    "UK_NINO", "UK_PASSPORT", "US_PASSPORT",
)
CONFIGURED_ALIASES = {
    "ES_NIF": "ES_DNI", "DE_PASSPORT": "PASSPORT_NUMBER", "IT_PASSPORT": "PASSPORT_NUMBER",
    "UK_PASSPORT": "PASSPORT_NUMBER", "US_PASSPORT": "PASSPORT_NUMBER",
}


class ConfiguredPresidioEngine(PlainPresidioEngine):
    """Presidio set up for this task: its own built-in recognizers, registered for all three languages.

    Still no GDPR Shield recognizers, no text normalisation, no policy and no tuning.
    """

    id = "presidio-configured"
    label = "Presidio, built-in recognizers for en/de/fr"

    def __init__(self) -> None:
        super().__init__()
        import presidio_analyzer.predefined_recognizers as predefined

        registry = self.analyzer.registry
        for language in LANGUAGES:
            loaded = {r.name for r in registry.get_recognizers(language=language, all_fields=True)}
            for name in CONFIGURED_RECOGNIZERS:
                if name not in loaded:
                    registry.add_recognizer(getattr(predefined, name)(supported_language=language))

    def describe(self) -> dict[str, Any]:
        return {
            **super().describe(),
            "recognizers": "Presidio defaults plus its built-in " + ", ".join(CONFIGURED_RECOGNIZERS) + " for en, de, fr",
            "entities": list(CONFIGURED_ENTITIES),
        }

    def analyze(self, text: str, language: str) -> list[Finding]:
        results = self.analyzer.analyze(text=text, language=language, entities=list(CONFIGURED_ENTITIES))
        return [Finding(CONFIGURED_ALIASES.get(r.entity_type, r.entity_type), r.start, r.end) for r in _outermost(results)]


def gds_engine_from_file(profile: str, detector=None) -> GdsEngine:
    filename = {"standard": "policy/policy.yaml", "strict": "policy/policy-strict.yaml"}[profile]
    policy, sha = parse_policy_yaml((REPO_ROOT / filename).read_text(encoding="utf-8"))
    return GdsEngine(f"gds-{profile}", f"GDPR Shield {profile}", policy, sha, detector)


BUILTIN_ENGINES = {
    "gds-standard": "GDPR Shield standard",
    "gds-strict": "GDPR Shield strict",
    "presidio-configured": "Presidio, built-in recognizers for en/de/fr",
    "presidio-plain": "Plain Microsoft Presidio",
    "litellm-content-filter": "LiteLLM content filter",
}


def build_engine(spec: str, detector=None) -> Engine:
    """Build a built-in engine by id, or an external adapter from `module.path:ClassName`."""
    if spec == "gds-standard":
        return gds_engine_from_file("standard", detector)
    if spec == "gds-strict":
        return gds_engine_from_file("strict", detector)
    if spec == "presidio-configured":
        return ConfiguredPresidioEngine()
    if spec == "presidio-plain":
        return PlainPresidioEngine()
    if spec == "litellm-content-filter":
        raise EngineUnavailable("no LiteLLM adapter is included in this build")
    if ":" in spec:
        module_name, _, class_name = spec.partition(":")
        try:
            engine = getattr(importlib.import_module(module_name), class_name)()
        except EngineUnavailable:
            raise
        except Exception as exc:
            raise EngineUnavailable(f"adapter {spec} could not be loaded ({type(exc).__name__})") from exc
        return engine
    raise ValueError(f"unknown engine: {spec}")

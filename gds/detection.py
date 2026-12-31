"""Detection: Presidio analyzer for EN, DE and FR, with EU recognizers and normalisation."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, replace

import phonenumbers
from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_analyzer.predefined_recognizers import CreditCardRecognizer
from spacy.lang.de.stop_words import STOP_WORDS as DE_STOP_WORDS
from spacy.lang.en.stop_words import STOP_WORDS as EN_STOP_WORDS
from spacy.lang.fr.stop_words import STOP_WORDS as FR_STOP_WORDS

from gds.normalise import normalise_with_map, to_original_span
from gds.recognizers import LANGUAGES, build_custom_recognizers, luhn_valid

# Presidio's DEBUG messages quote words from the analysed text (for example its context list). Request text must not
# reach a log, so these two loggers stay at WARNING even when the operator turns debug logging on.
for _name in ("presidio-analyzer", "presidio-anonymizer"):
    logging.getLogger(_name).setLevel(logging.WARNING)

# Only these entity types are reported. Presidio returns others (URL, DATE_TIME, ...) which we ignore.
ENTITIES = [
    "PERSON",
    "LOCATION",
    "ORGANIZATION",
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "IBAN_CODE",
    "CREDIT_CARD",
    "IP_ADDRESS",
    "DATE_OF_BIRTH",
    "DE_TAX_ID",
    "FR_NIR",
    "FR_SIREN",
    "FR_SIRET",
    "API_KEY_LIKE",
    "NL_BSN",
    "ES_DNI",
    "ES_NIE",
    "IT_FISCAL_CODE",
    "UK_NINO",
    "PASSPORT_NUMBER",
    "BIC_CODE",
]

SPACY_MODELS = {
    "en": "en_core_web_md",
    "de": "de_core_news_md",
    "fr": "fr_core_news_md",
}

# Stop words used only to choose a language when the caller gives no hint. They are spaCy's own lists, keeping the
# words that belong to one language only, so a word such as "die" or "on" does not count for two of them.
_SPACY_STOP_WORDS = {"en": EN_STOP_WORDS, "de": DE_STOP_WORDS, "fr": FR_STOP_WORDS}
STOPWORDS = {
    language: frozenset(words).difference(*(other for name, other in _SPACY_STOP_WORDS.items() if name != language))
    for language, words in _SPACY_STOP_WORDS.items()
}
_WORD = re.compile(r"[\wÀ-ÿ]+")


@dataclass(frozen=True)
class Detection:
    """One detected span. `value` is the original text slice: it must never be logged or stored."""

    entity_type: str
    start: int
    end: int
    score: float
    value: str
    language: str
    # Where the span came from: "spacy" (statistical NER), "pattern" (a rule or validator), or "model" (an
    # alternative NER model in an evaluation). Used only for analysis; it does not change decisions.
    source: str = "pattern"


def detect_language(text: str, hint: str | None = None) -> str:
    if hint in LANGUAGES:
        return hint
    words = [w.lower() for w in _WORD.findall(text)]
    scores = {lang: sum(1 for w in words if w in stop) for lang, stop in STOPWORDS.items()}
    best = max(scores, key=lambda lang: (scores[lang], lang == "en"))
    return best if scores[best] > 0 else "en"


NER_TYPES = frozenset({"PERSON", "LOCATION", "ORGANIZATION"})
# Identifiers that are matched with a context word or a format-plus-key rule. A 14-digit Luhn-valid SIRET also
# looks like a card number to Presidio (score 1.0), so these win overlaps over CREDIT_CARD and other generic hits.
ANCHORED_TYPES = frozenset({
    "FR_SIRET", "FR_SIREN", "FR_NIR", "DE_TAX_ID", "NL_BSN", "ES_DNI", "ES_NIE", "PASSPORT_NUMBER", "BIC_CODE",
    "DATE_OF_BIRTH", "API_KEY_LIKE",
})


# Honorifics and greetings are not part of a person's name in the gold labels (for example "Dr Sofce Manzanares",
# "Hallo Guglielmina"). They are removed from the start of a PERSON span only.
PERSON_PREFIX = re.compile(
    r"^(?:(?:mr|mrs|ms|dr|prof|fr|sen|bgm|herr|frau|hallo|hi|hello|dear|sehr|geehrte[rn]?|liebe[rn]?|guten|"
    r"tag|morgen|meister|sir|madam|madame|mme|mlle|monsieur|sr|mag|ing|bonjour|salut|cher|chère|gentile|signor)"
    r"\.?\s+)+",
    re.IGNORECASE,
)


def _trim_model_span(text: str, start: int, end: int) -> tuple[int, int] | None:
    """Trim whitespace-separated tokens that contain digits from both ends of a spaCy span.

    A model often joins a place or name to a house number ("Pfifenrain 5"). The digits are not part of the
    name, so they are dropped. A digit inside the span, between letters, marks an identifier, so the span
    is rejected. Returns None when no letters remain.
    """
    tokens = [(m.start() + start, m.end() + start) for m in re.finditer(r"\S+", text[start:end])]
    while tokens and any(c.isdigit() for c in text[tokens[0][0]:tokens[0][1]]):
        tokens.pop(0)
    while tokens and any(c.isdigit() for c in text[tokens[-1][0]:tokens[-1][1]]):
        tokens.pop()
    if not tokens:
        return None
    if any(any(c.isdigit() for c in text[a:b]) for a, b in tokens):
        return None
    if not any(c.isalpha() for c in text[tokens[0][0]:tokens[-1][1]]):
        return None
    return tokens[0][0], tokens[-1][1]


# Field labels that the statistical model reports as an organisation or a place ("IBAN DE89...", "Card 4111...").
# A span that is nothing but one of these words holds no personal data. PERSON is deliberately not filtered:
# several of these words are also surnames, and dropping a name would leak it.
FIELD_LABELS = frozenset({
    "iban", "bic", "swift", "card", "e-mail", "email", "phone", "tel", "telefon", "téléphone", "api", "ip",
})


def _is_field_label(entity_type: str, value: str) -> bool:
    return entity_type in ("ORGANIZATION", "LOCATION") and value.strip(" :.#-").casefold() in FIELD_LABELS


def _skip_person_prefix(text: str, start: int, end: int) -> int:
    match = PERSON_PREFIX.match(text[start:end])
    if not match:
        return start
    return start + match.end()


def merge_card_spans(detections: list[Detection], text: str) -> list[Detection]:
    """Join overlapping card matches, so that choosing one of them never leaves part of another in the text."""
    cards = sorted((d for d in detections if d.entity_type == "CREDIT_CARD"), key=lambda d: (d.start, d.end))
    merged: list[Detection] = []
    for card in cards:
        last = merged[-1] if merged else None
        if last is not None and card.start < last.end:
            end = max(last.end, card.end)
            merged[-1] = replace(last, end=end, score=max(last.score, card.score), value=text[last.start:end])
        else:
            merged.append(card)
    return [d for d in detections if d.entity_type != "CREDIT_CARD"] + merged


def _uncovered(det: Detection, clashes: list[Detection], counts) -> list[Detection]:
    """The parts of `det` outside `clashes`, each trimmed to start and end on a character that `counts`."""
    pieces: list[Detection] = []
    at = det.start
    for start, end in [*sorted((o.start, o.end) for o in clashes), (det.end, det.end)]:
        stop = min(start, det.end)
        inside = [i for i in range(at, stop) if counts(det.value[i - det.start])]
        if inside:
            first, last = inside[0], inside[-1] + 1
            pieces.append(replace(det, start=first, end=last, value=det.value[first - det.start:last - det.start]))
        at = max(at, end)
    return pieces


def resolve_overlaps(detections: list[Detection]) -> list[Detection]:
    """Keep one span per region. Anchored identifiers beat NER and generic hits; then score, then length.

    Statistical NER can label digits or key-like tokens as ORGANIZATION; a validated identifier must win.
    """
    kept: list[Detection] = []
    ranked = sorted(
        detections,
        key=lambda d: (
            d.entity_type in NER_TYPES,
            d.entity_type not in ANCHORED_TYPES,
            -d.score,
            -(d.end - d.start),
            d.start,
        ),
    )
    for det in ranked:
        clashes = [other for other in kept if det.start < other.end and other.start < det.end]
        if not clashes:
            kept.append(det)
        elif det.entity_type == "CREDIT_CARD":
            # A card that loses part of itself to a neighbour (a date, an IBAN, an e-mail) must not vanish.
            kept.extend(p for p in _uncovered(det, clashes, str.isdigit) if sum(c.isdigit() for c in p.value) >= 13)
        elif det.entity_type not in NER_TYPES and any(other.entity_type == "CREDIT_CARD" for other in clashes):
            kept.extend(_uncovered(det, clashes, str.isalnum))  # a card must not uncover the value beside it
    return sorted(kept, key=lambda d: d.start)


# Strict credential matching (policy strict_credentials). These do not check entropy: a key such as
# sk_test_0000... is still a credential shape. Prefix forms and key=value forms only.
STRICT_PREFIX_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:sk[-_](?:live|test|proj)[-_][A-Za-z0-9_\-]{6,}|sk-[A-Za-z0-9_\-]{8,}"
    r"|ghp_[A-Za-z0-9]{6,}|github_pat_[A-Za-z0-9_]{6,}|AKIA[0-9A-Z]{8,}|xox[baprs]-[0-9A-Za-z\-]{6,}"
    r"|glpat-[A-Za-z0-9_\-]{6,})(?![A-Za-z0-9])"
)
STRICT_KV_RE = re.compile(
    r"(?i:\b(?:api[ _-]?key|api[ _-]?token|access[ _-]?token|secret|token))\s*(?:is|=|:)\s*[\"']?"
    r"(?P<value>[A-Za-z0-9_\-]{8,})(?![A-Za-z0-9_\-])"
)


def strict_credential_spans(normalised: str) -> list[tuple[int, int]]:
    spans = [m.span() for m in STRICT_PREFIX_RE.finditer(normalised)]
    spans += [m.span("value") for m in STRICT_KV_RE.finditer(normalised)]
    return spans


# Uncertain detections (policy uncertain_detections, strict profile only). These are candidates that a validator
# rejects: a digit run of card length that fails the Luhn check, and a phone-shaped run that the phone library does
# not accept for the language's region. They are masked, never blocked, so that an ordinary number cannot refuse a
# request. They score below every validated detection, so an identified value always keeps its own type.
UNVALIDATED_NUMBER = "UNVALIDATED_NUMBER"
UNVALIDATED_PHONE = "UNVALIDATED_PHONE"
UNCERTAIN_SCORE = 0.5
CARD_LIKE_RE = re.compile(r"(?<![\w+])(?:\d[ \-]?){12,18}\d(?![\w])")
PHONE_LIKE_RE = re.compile(r"(?<![\w+])\+?\d(?:[ .\-/()]?\d){6,17}(?![\w])")
DATE_LIKE_RE = re.compile(r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[./]\d{1,2}[./]\d{2,4}")
REGION_BY_LANGUAGE = {"en": "GB", "de": "DE", "fr": "FR"}


def _phone_is_valid(raw: str, language: str) -> bool:
    digits = re.sub(r"\D", "", raw)
    if not 8 <= len(digits) <= 15:
        return False
    try:
        number = phonenumbers.parse(raw, None if raw.lstrip().startswith("+") else REGION_BY_LANGUAGE.get(language, "GB"))
    except phonenumbers.NumberParseException:
        return False
    return phonenumbers.is_valid_number(number)


def uncertain_candidates(normalised: str, language: str) -> list[tuple[str, int, int]]:
    """Return (type, start, end) for card-length digit runs that fail Luhn and phone-shaped runs that fail validation."""
    out: list[tuple[str, int, int]] = []
    for m in CARD_LIKE_RE.finditer(normalised):
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and not luhn_valid(digits):
            out.append((UNVALIDATED_NUMBER, m.start(), m.end()))
    for m in PHONE_LIKE_RE.finditer(normalised):
        raw = m.group(0)
        if DATE_LIKE_RE.fullmatch(raw) or _phone_is_valid(raw, language):
            continue
        out.append((UNVALIDATED_PHONE, m.start(), m.end()))
    return out


class Detector:
    def __init__(self, entities: list[str] | None = None, ner_model=None) -> None:
        self.entities = list(entities or ENTITIES)
        # Optional alternative NER model (gds/ner_model.py). None means the production detector only.
        self.ner_model = ner_model
        provider = NlpEngineProvider(
            nlp_configuration={
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": lang, "model_name": SPACY_MODELS[lang]} for lang in LANGUAGES],
            }
        )
        nlp_engine = provider.create_engine()
        registry = RecognizerRegistry(supported_languages=list(LANGUAGES))
        registry.load_predefined_recognizers(languages=list(LANGUAGES), nlp_engine=nlp_engine)
        # Presidio registers CREDIT_CARD for English only; add it for DE and FR (same rules, same checksum).
        for language in ("de", "fr"):
            registry.add_recognizer(CreditCardRecognizer(supported_language=language))
        for recognizer in build_custom_recognizers():
            registry.add_recognizer(recognizer)
        self.analyzer = AnalyzerEngine(
            nlp_engine=nlp_engine,
            registry=registry,
            supported_languages=list(LANGUAGES),
        )

    def analyze(
        self,
        text: str,
        language: str,
        min_score: float = 0.0,
        allow_list: frozenset[str] = frozenset(),
        thresholds: dict[str, float] | None = None,
        strict_credentials: bool = False,
        uncertain: bool = False,
    ) -> list[Detection]:
        """`thresholds` overrides `min_score` per entity type (for example, phone numbers without context)."""
        thresholds = thresholds or {}
        normalised, origin = normalise_with_map(text)
        if not normalised.strip():
            return []
        lowest = min([min_score, *thresholds.values()])
        raw = self.analyzer.analyze(
            text=normalised,
            language=language,
            entities=self.entities,
            score_threshold=lowest,
        )
        detections: list[Detection] = []
        for result in raw:
            if result.score < thresholds.get(result.entity_type, min_score):
                continue
            ner_start = result.start
            from_model = str((result.recognition_metadata or {}).get("recognizer_name", "")).startswith("Spacy")
            ner_end = result.end
            if from_model and result.entity_type in NER_TYPES:
                trimmed = _trim_model_span(normalised, result.start, result.end)
                if trimmed is None:
                    continue  # no letters, or a digit inside the name: an identifier, not a name
                ner_start, ner_end = trimmed
                if _is_field_label(result.entity_type, normalised[ner_start:ner_end]):
                    continue
                if result.entity_type == "PERSON":
                    ner_start = _skip_person_prefix(normalised, ner_start, ner_end)
                    if ner_start >= ner_end:
                        continue
            start, end = to_original_span(origin, ner_start, ner_end)
            value = text[start:end]
            if value.strip().lower() in allow_list:
                continue
            detections.append(
                Detection(
                    entity_type=result.entity_type,
                    start=start,
                    end=end,
                    score=float(result.score),
                    value=value,
                    language=language,
                    source="spacy" if from_model else "pattern",
                )
            )
        if self.ner_model is not None:
            # Union: model PERSON and LOCATION spans are added only where no production span overlaps them.
            for n_type, n_start, n_end in self.ner_model.spans(text):
                if n_type not in ("PERSON", "LOCATION"):
                    continue  # the model only adds names and places; identifier and other types stay production-only
                trimmed = _trim_model_span(text, n_start, n_end)  # same digit and edge rules as the production NER path
                if trimmed is None:
                    continue
                n_start, n_end = trimmed
                if n_type == "PERSON":
                    n_start = _skip_person_prefix(text, n_start, n_end)
                    if n_start >= n_end:
                        continue
                if any(n_start < d.end and d.start < n_end for d in detections):
                    continue
                value = text[n_start:n_end]
                if value.strip().lower() in allow_list:
                    continue
                detections.append(Detection(entity_type=n_type, start=n_start, end=n_end, score=0.8, value=value,
                                            language=language, source="model"))
        if strict_credentials:
            for n_start, n_end in strict_credential_spans(normalised):
                start, end = to_original_span(origin, n_start, n_end)
                value = text[start:end]
                if value.strip().lower() in allow_list:
                    continue
                detections.append(
                    Detection(
                        entity_type="API_KEY_LIKE",
                        start=start,
                        end=end,
                        score=0.95,
                        value=value,
                        language=language,
                    )
                )
        if uncertain:
            for kind, n_start, n_end in uncertain_candidates(normalised, language):
                start, end = to_original_span(origin, n_start, n_end)
                value = text[start:end]
                if value.strip().lower() in allow_list:
                    continue
                if any(start < d.end and d.start < end for d in detections):
                    continue  # a validated or model detection keeps its own type; uncertain candidates only fill gaps
                detections.append(
                    Detection(entity_type=kind, start=start, end=end, score=UNCERTAIN_SCORE, value=value,
                              language=language, source="uncertain")
                )
        return resolve_overlaps(merge_card_spans(detections, text))

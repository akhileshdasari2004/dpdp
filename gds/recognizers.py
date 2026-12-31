"""Custom recognizers for EU identifiers, company identifiers, dates of birth and API-key-like strings.

Checksum algorithms are implemented from public descriptions: Luhn (cards, SIREN, SIRET), French NIR key,
ISO 7064 MOD 11,10 for the German tax ID, 11-proof for the Dutch BSN, the ISO 7064 MOD 23 letter for the
Spanish DNI and NIE, the odd/even table for the Italian codice fiscale, and the NIN prefix rules for the
UK National Insurance number. These are checked against self-generated examples only, not official test
vectors. Do not rely on them for legal or production decisions.

Coverage is deliberately limited:
- Identifiers with a checksum are matched by format and then validated. Without a valid checksum they are not
  reported.
- Passports have no reliable public checksum for most countries. PASSPORT_NUMBER is matched only after a
  passport context word, so it is not a comprehensive passport detector.
- Context words are listed explicitly. Identifiers written without context are not reported where a
  bare number would be too ambiguous (for example a 9-digit BSN).
- BIC/SWIFT codes and company registration numbers (SIREN, SIRET) are business identifiers. They are
  recognised, but the default policy does not mask them; a sole trader's SIRET may be personal data, and
  the policy can change that.
"""

from __future__ import annotations

import datetime
import re

import phonenumbers
from collections.abc import Callable

from presidio_analyzer import EntityRecognizer, RecognizerResult

LANGUAGES = ("en", "de", "fr")

EU_BIC_COUNTRIES = {
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT",
    "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE", "IS", "LI", "NO", "CH", "GB",
}
ES_LETTERS = "TRWAGMYFPDXBNJZSQVHLCKE"
IT_ODD = {
    **{str(d): v for d, v in zip(range(10), [1, 0, 5, 7, 9, 13, 15, 17, 19, 21])},
    **{chr(65 + i): v for i, v in enumerate(
        [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23])},
}
UK_NINO_EXCLUDED_PREFIXES = {"BG", "GB", "NK", "KN", "TN", "NT", "ZZ"}


def _strip(value: str, separators: str = " .-\u00a0\u2009") -> str:
    return "".join(ch for ch in value if ch not in separators)


def luhn_valid(digits: str) -> bool:
    if not digits.isdigit():
        return False
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def de_tax_id_valid(value: str) -> bool:
    """11 digits, first digit non-zero, check digit per the ISO 7064 MOD 11,10 style used for the Steuer-IdNr."""
    digits = _strip(value)
    if len(digits) != 11 or not digits.isdigit() or digits[0] == "0":
        return False
    product = 10
    for char in digits[:10]:
        total = (int(char) + product) % 10
        if total == 0:
            total = 10
        product = (total * 2) % 11
    check = 11 - product
    if check == 10:
        check = 0
    return check == int(digits[10])


def fr_nir_valid(value: str) -> bool:
    """French social security number: 13 digits plus a 2-digit key, key = 97 - (body mod 97)."""
    compact = value.replace(" ", "").upper()
    if len(compact) != 15 or compact[0] not in "12378" or not compact[13:].isdigit():
        return False
    body = compact[:13]
    # Corsica departments 2A and 2B are replaced by 19 and 18 for the key computation.
    body = body[:5] + body[5:7].replace("2A", "19").replace("2B", "18") + body[7:]
    if not body.isdigit():
        return False
    return 97 - (int(body) % 97) == int(compact[13:])


def fr_siren_valid(value: str) -> bool:
    digits = _strip(value)
    return len(digits) == 9 and luhn_valid(digits)


def fr_siret_valid(value: str) -> bool:
    digits = _strip(value)
    return len(digits) == 14 and luhn_valid(digits)


def nl_bsn_valid(value: str) -> bool:
    """Dutch BSN: 9 digits, weights 9..2 then -1 for the last digit, sum divisible by 11 (11-proof)."""
    digits = _strip(value)
    if len(digits) != 9 or not digits.isdigit() or digits == "0" * 9:
        return False
    total = sum(int(d) * w for d, w in zip(digits, [9, 8, 7, 6, 5, 4, 3, 2, -1]))
    return total % 11 == 0


def es_dni_valid(value: str) -> bool:
    """Spanish DNI: 8 digits and a control letter, letter = TRWAGMYFPDXBNJZSQVHLCKE[number mod 23]."""
    compact = _strip(value).upper()
    return len(compact) == 9 and compact[:8].isdigit() and compact[8] == ES_LETTERS[int(compact[:8]) % 23]


def es_nie_valid(value: str) -> bool:
    """Spanish NIE: X, Y or Z, 7 digits and a control letter. X=0, Y=1, Z=2 are replaced before the mod 23 step."""
    compact = _strip(value).upper()
    if len(compact) != 9 or compact[0] not in "XYZ" or not compact[1:8].isdigit():
        return False
    number = int({"X": "0", "Y": "1", "Z": "2"}[compact[0]] + compact[1:8])
    return compact[8] == ES_LETTERS[number % 23]


def it_codice_fiscale_valid(value: str) -> bool:
    """Italian codice fiscale: 15 characters plus a check letter. Odd and even position tables, sum mod 26."""
    compact = value.upper()
    if len(compact) != 16:
        return False
    total = 0
    for position, char in enumerate(compact[:15], start=1):
        if position % 2 == 1:
            total += IT_ODD.get(char, -10_000)
        else:
            total += int(char) if char.isdigit() else ord(char) - 65
    if total < 0:
        return False
    return chr(65 + total % 26) == compact[15]


def uk_nino_valid(value: str) -> bool:
    compact = _strip(value).upper()
    if len(compact) != 9 or compact[:2] in UK_NINO_EXCLUDED_PREFIXES:
        return False
    return compact[0] not in "DFIQUV" and compact[1] not in "DFIOQUV" and compact[8] in "ABCD"


def bic_valid(value: str) -> bool:
    compact = value.upper()
    return len(compact) in (8, 11) and compact[4:6] in EU_BIC_COUNTRIES


def passport_shape_valid(value: str) -> bool:
    """Passport-like value: 8 or 9 upper-case letters or digits, containing at least one digit and one letter."""
    return 8 <= len(value) <= 9 and any(c.isdigit() for c in value) and any(c.isalpha() for c in value)


def key_shape_valid(value: str) -> bool:
    """Reject placeholders such as 'sk-proj-XXXXXXXX': need digits, mixed case or both, and varied characters."""
    body = re.sub(r"^(?:sk-proj-|sk_live_|sk_test_|ghp_|gho_|ghu_|ghs_|ghr_|github_pat_|AKIA|xox[baprs]-|glpat-)", "", value)
    if len(set(body)) < 8:
        return False
    if not any(c.isdigit() for c in body):
        return False
    return not body.upper() == body.lower()


def generic_key_valid(value: str) -> bool:
    return len(value) >= 24 and any(c.isdigit() for c in value) and any(c.isalpha() for c in value) \
        and len(set(value)) >= 10


class SpanRegexRecognizer(EntityRecognizer):
    """Regex recognizer that reports only the named group `value` as the entity span.

    Used where a context word must be present but must not be part of the entity.
    """

    def __init__(
        self,
        entity: str,
        pattern: str,
        score: float,
        language: str,
        validator: Callable[[str], bool] | None = None,
        flags: int = 0,
    ) -> None:
        super().__init__(
            supported_entities=[entity],
            supported_language=language,
            name=f"{entity}_{language}_recognizer",
        )
        self.entity = entity
        self.regex = re.compile(pattern, flags)
        self.score = score
        self.validator = validator

    def load(self) -> None:  # no model to load
        return None

    def analyze(self, text, entities, nlp_artifacts=None):  # noqa: ANN001 - Presidio signature
        if self.entity not in entities:
            return []
        results: list[RecognizerResult] = []
        for match in self.regex.finditer(text):
            start, end = match.span("value")
            if self.validator and not self.validator(text[start:end]):
                continue
            results.append(
                RecognizerResult(entity_type=self.entity, start=start, end=end, score=self.score)
            )
        return results


LINK = r"(?:\s*(?i:is|es|ist|est|nr\.?|nummer|number|no\.?)?\s*[:#.=]?\s*)"
SEP = r"[ .\-\u00a0]?"  # optional separator between digit groups (NBSP is also folded by normalisation)

# Context words are matched case-insensitively; the value part stays case-sensitive where it matters.
DOB_CONTEXT = (
    r"(?i:date\s+of\s+birth|date\s+de\s+naissance|geburtsdatum|geb\.?-?\s*datum|geboren\s+am|geb\.?\s*am|geb\.|born\s+on|born|"
    r"n[ée]e?\s+le|dob|d\.o\.b\.?|geboortedatum|fecha\s+de\s+nacimiento)"
)
TAX_CONTEXT = (
    r"(?i:steuer[- ]?(?:id|identifikationsnummer|idnr\.?|id-?nummer)|steuerliche\s+identifikationsnummer|"
    r"tax\s+(?:id|identification\s+number|ref|reference)|numéro\s+d'identification\s+fiscal)"
)


# Card numbers of 13 to 19 digits, plain or in groups separated by at most one space, tab, line break, hyphen,
# NBSP or Unicode dash. Presidio's CreditCardRecognizer misses 17 to 19 digit numbers and some split forms, and a
# missed card is forwarded, so this recognizer closes that gap (Phase 5 finding; see docs/phase5-decisions.md).
# Luhn is checked. Other separators (dots, slashes, repeated spaces) are not covered.
CARD_DASH = r"\-\u2011\u2013\u2014\u2015\u2212"
CARD_NUMBER = r"(?<!\d)(?P<value>\d(?:[ \t\r\n\u00a0" + CARD_DASH + r"]?\d){12,18})(?!\d)"

# The pattern above takes the longest digit run, so a quantity or expiry date beside a card spoils the checksum.
# An unbroken number and the printed layouts are therefore also tried on their own, including with a spaced dash.
# Layouts are limited to the prefixes of the issuers that print them, so that other number tables are not tried.
CARD_UNBROKEN = r"(?<!\d)(?P<value>\d{13,19})(?!\d)"
_CARD_GAP = r"(?:[ \u00a0]?[" + CARD_DASH + r"][ \u00a0]?|[ \t\r\n\u00a0])"
_LEAD_SIXTEEN = (r"(?:4\d{3}|5[1-5]\d\d|222[1-9]|22[3-9]\d|2[3-6]\d\d|27[01]\d|2720"
                 r"|35\d\d|62\d\d|6011|64[4-9]\d|65\d\d)")
CARD_LAYOUTS = tuple(
    r"(?<!\d)(?=(?P<value>" + lead + "".join(_CARD_GAP + r"\d{%d}" % size for size in sizes) + r")(?!\d))"
    for lead, sizes in (
        (_LEAD_SIXTEEN, (4, 4, 4)),
        (_LEAD_SIXTEEN, (4, 4, 4, 3)),
        (r"3[47]\d\d", (6, 5)),
        (r"(?:30[0-5]\d|3[68]\d\d)", (6, 4)),
    )
)


def card_number_valid(value: str) -> bool:
    digits = re.sub(r"\D", "", value)
    return 13 <= len(digits) <= 19 and luhn_valid(digits)


# ---- Phase 6: IBAN with any grouping, addresses, written dates of birth, city gazetteer --------------------

IBAN_SEPARATORS = " .-\u00a0\u2009\u202f\u2010\u2011"
MONTHS = (
    r"(?:januar|februar|märz|maerz|april|mai|juni|juli|august|september|oktober|november|dezember|"
    r"janvier|février|fevrier|mars|avril|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre|"
    r"january|february|march|may|june|july|october|december)"
)


def iban_valid(compact: str) -> bool:
    """ISO 13616 check: length 15 to 34, two letters, two check digits, mod-97 remainder 1."""
    if not 15 <= len(compact) <= 34 or not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]+", compact):
        return False
    rearranged = compact[4:] + compact[:4]
    return int("".join(str(int(ch, 36)) for ch in rearranged)) % 97 == 1


class GroupedIbanRecognizer(EntityRecognizer):
    """Finds IBANs written with any separator grouping. A regex cannot do this reliably: a greedy match that
    fails the checksum would hide a shorter valid IBAN. This tries each length from 15 to 34 instead."""

    def __init__(self, language: str) -> None:
        super().__init__(supported_entities=["IBAN_CODE"], supported_language=language, name=f"iban_{language}")

    def load(self) -> None:
        return None

    def analyze(self, text, entities, nlp_artifacts=None):  # noqa: ANN001 - Presidio signature
        if "IBAN_CODE" not in entities:
            return []
        results: list[RecognizerResult] = []
        n = len(text)
        for start in range(n - 3):
            if not (text[start].isascii() and text[start].isalpha() and text[start].isupper()):
                continue
            if start and (text[start - 1].isalnum()):
                continue
            if not (text[start + 1].isascii() and text[start + 1].isupper() and text[start + 1].isalpha()):
                continue
            compact = ""
            last_end = start
            for pos in range(start, n):
                ch = text[pos]
                if ch.isascii() and (ch.isupper() or ch.isdigit()):
                    compact += ch
                    last_end = pos + 1
                    if len(compact) > 34:
                        break
                    if len(compact) >= 15 and iban_valid(compact):
                        after = text[last_end] if last_end < n else ""
                        if not (after and after.isalnum()):
                            results.append(RecognizerResult("IBAN_CODE", start, last_end, 0.95))
                        break
                elif ch in IBAN_SEPARATORS:
                    continue
                else:
                    break
        # Keep the longest match at each start only (the loop above stops at the first valid length).
        return results


# Address parts. A house number without its street, or a postcode without its city, leaks location data.
STREET_DE = (
    r"\b(?P<value>[A-ZÄÖÜ][A-Za-zÄÖÜäöüß\-]*(?:straße|strasse|str\.|weg|platz|gasse|allee|ring|damm|ufer)"
    r"\s?\d{1,4}[a-zA-Z]?(?:\s?[-/]\s?\d{1,4}[a-zA-Z]?)?)(?![\wÄÖÜäöüß])"
)
STREET_FR = (
    r"\b(?P<value>\d{1,4}(?:\s?(?:bis|ter))?,?\s+(?i:rue|avenue|av\.|boulevard|bd|chemin|allée|impasse|place|"
    r"route|quai)\s+[A-Za-zÀ-ÿ'\-]+(?:\s+(?:de|du|des|la|le|les|d'|l')?\s*[A-Za-zÀ-ÿ'\-]+){0,3})\b"
)
STREET_EN = (
    r"\b(?P<value>\d{1,4}[A-Za-z]?\s+(?:[A-Z][a-zA-Z'\-]+\s+){1,3}(?:Street|St\.?|Road|Rd\.?|Avenue|Ave\.?|Lane|"
    r"Ln\.?|Way|Place|Drive|Close|Square|Terrace|Crescent))\b"
)
POSTCODE_CITY_DE_FR = (
    r"\b(?P<value>\d{5}\s+(?!(?:Euro|EUR|USD|Dollar|Franken|Prozent|Uhr|Stück|Mal|Tage|Jahre)\b)"
    r"[A-ZÄÖÜÀ-Ý][A-Za-zÀ-ÿäöüß\-]+(?:\s[A-ZÄÖÜÀ-Ý][A-Za-zÀ-ÿäöüß\-]+)?)\b"
)
# Four-digit postcodes (Switzerland, Austria, Belgium) followed by a locality. Only the locality is the span.
POSTCODE4_CITY = (
    r"(?<![\d.,])\d{4}\s+(?P<value>[A-ZÄÖÜÀ-Ý][A-Za-zÀ-ÿäöüß\-]+(?:\s[A-ZÄÖÜÀ-Ý][A-Za-zÀ-ÿäöüß\-]+)?)(?![\wÀ-ÿ])"
)
UK_POSTCODE = r"\b(?P<value>[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2})\b"

# Major European cities. Used only as a LOCATION hint; a city written in a sentence that NER labels as an
# organisation would otherwise pass the default policy (ORGANIZATION: allow).
CITY_GAZETTEER = (
    "Berlin|München|Muenchen|Hamburg|Köln|Koeln|Frankfurt|Stuttgart|Düsseldorf|Dresden|Leipzig|Hannover|"
    "Bremen|Nürnberg|Wien|Zürich|Genf|Basel|Paris|Lyon|Marseille|Toulouse|Bordeaux|Lille|Nantes|Strasbourg|"
    "Straßburg|Rennes|Montpellier|Grenoble|Amsterdam|Rotterdam|Utrecht|Eindhoven|Brussels|Bruxelles|Antwerpen|"
    "Madrid|Barcelona|Valencia|Sevilla|Rom|Roma|Milano|Mailand|Turin|Torino|Napoli|London|Manchester|"
    "Birmingham|Edinburgh|Glasgow|Dublin|Lisbon|Lissabon|Porto|Warschau|Warsaw|Kraków|Krakow|Prague|Prag|"
    "Budapest|Wrocław|Athens|Stockholm|Oslo|Kopenhagen|Copenhagen|Helsinki|Tallinn|Riga|Vilnius"
)
GAZETTEER = r"(?<![\wÀ-ÿ])(?P<value>" + CITY_GAZETTEER + r")(?![\wÀ-ÿ])"

# Written dates of birth ("geboren am 14. März 1985", "né le 14 mars 1985", "born on 14 March 1985").
WRITTEN_DOB = (
    r"\s*[:=]?\s*(?:(?i:le|am|on|le\s+jour)\s+)?(?P<value>\d{1,2}(?:er)?\.?\s+" + MONTHS + r"\s+\d{4}|" + MONTHS + r"\s+\d{1,2},?\s+\d{4})\b"
)
# Numeric dates after a DOB context word: 07/09/1992, 17.02.1988, 17-02-1988, 1992-09-07. The context word is
# required. A bare numeric date is not a date of birth.
NUMERIC_DATE = r"(?P<value>\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{4}-\d{2}-\d{2})(?!\d)"
NUMERIC_DOB = r"\s*(?:(?i:is|ist|est)\s+)?[:=]?\s*(?:(?i:le)\s+)?" + NUMERIC_DATE
WRITTEN_DOB_SUFFIX = (
    r"(?P<value>\d{1,2}(?:er)?\.?\s+" + MONTHS + r"\s+\d{4})\s+(?i:geboren|né|née|born)\b"
)


# ---- v2 additions: reserved-domain e-mail, + phone candidates, context-anchored person names -----------------
# Presidio's e-mail check rejects RFC 2606 reserved TLDs (.test, .example, .invalid, .localhost), so addresses
# written with them were forwarded. The pattern is syntactic: it does not look up DNS or match listed addresses.
EMAIL_RESERVED_TLD = (
    r"(?<![\w.+\-])(?P<value>[A-Za-z0-9._%+\-]+@(?:[A-Za-z0-9\-]+\.)+(?:test|example|invalid|localhost))(?![\w\-])"
)
# A phone label followed by an international number. The label makes the candidate conservative, so no
# plausibility test is needed beyond the digit count.
PHONE_LABELLED_PLUS = (
    r"(?i:phone|telefon|tel\.?|t[ée]l[ée]phone|mobile|handy|portable)\s*[:#.]?\s*"
    r"(?P<value>\+\d[\d \u00a0\u2009.\-()]{6,22}\d)"
)
# An international number with no label. It must also pass libphonenumber's "possible" check, which accepts
# numbers in a valid national range even when they are not assigned (for example the UK drama range 7700 900xxx).
PHONE_PLUS_UNLABELLED = r"(?<![\w+])(?P<value>\+\d{1,3}(?:[ \u00a0\u2009.\-]?\d{1,5}){2,6})(?!\d)"


def phone_digit_count_ok(value: str) -> bool:
    return 8 <= len(re.sub(r"\D", "", value)) <= 15


def phone_plus_possible(value: str) -> bool:
    if not phone_digit_count_ok(value):
        return False
    try:
        number = phonenumbers.parse(value, None)
    except phonenumbers.NumberParseException:
        return False
    return phonenumbers.is_possible_number(number)


# Context words in EN, DE and FR, followed by an optional label and one to three capitalised words. Only the
# context-free shape of a name is used; no names are listed. The span covers only the name.
PERSON_CONTEXT = (
    r"(?i:customer|client|kunde|kundin|candidate|candidat|applicant|bewerber|bewerberin|le\s+client|"
    r"der\s+kunde|la\s+cliente|cliente)"
)
PERSON_NAME = r"(?P<value>[A-ZÄÖÜÀ-Ý][\w'’\-]+(?:\s+[A-ZÄÖÜÀ-Ý][\w'’\-]+){1,2})"
PERSON_ANCHORED = PERSON_CONTEXT + r"(?:\s+(?i:name|heißt|heisst|s'appelle|is|ist|est))?\s*[:,]?\s*" + PERSON_NAME


def numeric_dob_valid(value: str) -> bool:
    """Accept only dates that exist: day 1 to 31, month 1 to 12, and a year from 1900 to 2100."""
    parts = re.split(r"[./-]", value)
    if len(parts) != 3:
        return False
    if len(parts[0]) == 4:  # yyyy-mm-dd
        year, month, day = parts
    else:  # dd?mm?yyyy
        day, month, year = parts
    if len(year) == 2:  # two-digit years: check day and month only
        return 1 <= int(day) <= 31 and 1 <= int(month) <= 12
    try:
        datetime.date(int(year), int(month), int(day))  # rejects 31 February and similar
    except ValueError:
        return False
    return 1900 <= int(year) <= 2100


def build_custom_recognizers() -> list[EntityRecognizer]:
    """Recognizers registered for every supported language (identifiers are language-independent)."""
    specs: list[EntityRecognizer] = []
    for language in LANGUAGES:
        specs.append(GroupedIbanRecognizer(language))
        specs.append(SpanRegexRecognizer("EMAIL_ADDRESS", EMAIL_RESERVED_TLD, score=0.85, language=language))
        specs.append(SpanRegexRecognizer(
            "PHONE_NUMBER", PHONE_LABELLED_PLUS, score=0.7, language=language, validator=phone_digit_count_ok,
        ))
        specs.append(SpanRegexRecognizer(
            "PHONE_NUMBER", PHONE_PLUS_UNLABELLED, score=0.45, language=language, validator=phone_plus_possible,
        ))
        specs.append(SpanRegexRecognizer("PERSON", PERSON_ANCHORED, score=0.8, language=language))
        specs.append(SpanRegexRecognizer("LOCATION", STREET_DE, score=0.9, language=language))
        specs.append(SpanRegexRecognizer("LOCATION", STREET_FR, score=0.9, language=language))
        specs.append(SpanRegexRecognizer("LOCATION", STREET_EN, score=0.9, language=language))
        specs.append(SpanRegexRecognizer("LOCATION", POSTCODE_CITY_DE_FR, score=0.9, language=language))
        specs.append(SpanRegexRecognizer("LOCATION", UK_POSTCODE, score=0.9, language=language))
        specs.append(SpanRegexRecognizer("LOCATION", POSTCODE4_CITY, score=0.8, language=language))
        specs.append(SpanRegexRecognizer("LOCATION", GAZETTEER, score=0.9, language=language))
        specs.append(SpanRegexRecognizer(
            "DATE_OF_BIRTH", DOB_CONTEXT + WRITTEN_DOB, score=0.8, language=language, flags=re.IGNORECASE,
        ))
        specs.append(SpanRegexRecognizer(
            "DATE_OF_BIRTH", WRITTEN_DOB_SUFFIX, score=0.75, language=language, flags=re.IGNORECASE,
        ))
        specs.append(SpanRegexRecognizer(
            "DATE_OF_BIRTH", DOB_CONTEXT + NUMERIC_DOB, score=0.75, language=language, flags=re.IGNORECASE,
            validator=numeric_dob_valid,
        ))
        for pattern in (CARD_NUMBER, CARD_UNBROKEN, *CARD_LAYOUTS):
            specs.append(SpanRegexRecognizer(
                "CREDIT_CARD", pattern, score=0.9, language=language, validator=card_number_valid,
            ))
        specs.append(SpanRegexRecognizer(
            "DE_TAX_ID",
            TAX_CONTEXT + r"\s*[:#.]?\s*(?P<value>\d{2}" + SEP + r"\d{3}" + SEP + r"\d{3}" + SEP + r"\d{3})\b",
            score=0.85, language=language, validator=de_tax_id_valid,
        ))
        specs.append(SpanRegexRecognizer(
            "FR_NIR",
            r"\b(?P<value>[12378]\s?\d{2}\s?\d{2}\s?(?:\d{2}|2[AB])\s?\d{3}\s?\d{3}\s?\d{2})\b",
            score=0.85, language=language, validator=fr_nir_valid,
        ))
        specs.append(SpanRegexRecognizer(
            "FR_SIREN",
            r"(?i:\bsiren)\s*[:#.]?\s*(?P<value>\d{3}" + SEP + r"\d{3}" + SEP + r"\d{3})\b",
            score=0.85, language=language, validator=fr_siren_valid,
        ))
        specs.append(SpanRegexRecognizer(
            "FR_SIRET",
            r"(?i:\bsiret)\s*[:#.]?\s*(?P<value>\d{3}" + SEP + r"\d{3}" + SEP + r"\d{3}" + SEP + r"\d{5})\b",
            score=0.85, language=language, validator=fr_siret_valid,
        ))
        specs.append(SpanRegexRecognizer(
            "DATE_OF_BIRTH",
            DOB_CONTEXT + r"\s*[:=]?\s*(?P<value>\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{4}-\d{2}-\d{2})\b",
            score=0.7, language=language, validator=numeric_dob_valid,
        ))
        specs.append(SpanRegexRecognizer(
            "NL_BSN",
            r"(?i:\b(?:bsn|burgerservicenummer|sofi(?:-?nummer)?))" + LINK +
            r"(?P<value>\d{3}" + SEP + r"\d{3}" + SEP + r"\d{3})\b",
            score=0.85, language=language, validator=nl_bsn_valid,
        ))
        specs.append(SpanRegexRecognizer(
            "ES_DNI",
            r"(?i:\b(?:dni|nif|documento\s+nacional\s+de\s+identidad))" + LINK +
            r"(?P<value>\d{8}[ \-]?[A-Za-z])\b",
            score=0.85, language=language, validator=es_dni_valid,
        ))
        specs.append(SpanRegexRecognizer(
            "ES_NIE",
            r"(?i:\b(?:nie|n\.i\.e\.|número\s+de\s+identidad\s+de\s+extranjero))" + LINK +
            r"(?P<value>[XYZxyz][ \-]?\d{7}[ \-]?[A-Za-z])\b",
            score=0.85, language=language, validator=es_nie_valid,
        ))
        specs.append(SpanRegexRecognizer(
            "IT_FISCAL_CODE",
            r"\b(?P<value>[A-Z]{6}\d{2}[ABCDEHLMPRST]\d{2}[A-Z]\d{3}[A-Z])\b",
            score=0.85, language=language, validator=it_codice_fiscale_valid,
        ))
        specs.append(SpanRegexRecognizer(
            "UK_NINO",
            r"\b(?P<value>[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D])\b",
            score=0.8, language=language, validator=uk_nino_valid,
        ))
        specs.append(SpanRegexRecognizer(
            "PASSPORT_NUMBER",
            r"(?i:\b(?:passport|passeport|reisepass(?:nummer)?|passnummer|pass-?nr|paspoort|pasaporte|passaporto))"
            r"[\s\-]*(?i:no\.?|nr\.?|number|numéro|n°|nummer|is)?[\s:#.\-]*(?P<value>[A-Z0-9]{8,9})\b",
            score=0.7, language=language, validator=passport_shape_valid,
        ))
        specs.append(SpanRegexRecognizer(
            "BIC_CODE",
            r"(?i:\b(?:bic|swift)(?:\s+code)?)\s*[:#.]?\s*(?P<value>[A-Z]{6}[A-Z0-9]{2}(?:[A-Z0-9]{3})?)\b",
            score=0.8, language=language, validator=bic_valid,
        ))
        # API keys: common public prefixes, then a context-gated generic form.
        specs.append(SpanRegexRecognizer(
            "API_KEY_LIKE",
            r"\b(?P<value>sk-(?:proj-)?[A-Za-z0-9_\-]{20,}|sk_(?:live|test)_[A-Za-z0-9]{16,}|gh[pousr]_[A-Za-z0-9]{36}"
            r"|github_pat_[A-Za-z0-9_]{22,}|AKIA[0-9A-Z]{16}|xox[baprs]-[0-9A-Za-z\-]{10,}|glpat-[A-Za-z0-9_\-]{20})\b",
            score=0.8, language=language, validator=key_shape_valid,
        ))
        specs.append(SpanRegexRecognizer(
            "API_KEY_LIKE",
            r"(?i:\b(?:api[ _-]?key|api[ _-]?token|access[ _-]?token|secret|token|key))\s*(?:is|=|:)?\s*"
            r"(?P<value>[A-Za-z0-9_\-]{24,})\b",
            score=0.7, language=language, validator=generic_key_valid,
        ))
    return specs

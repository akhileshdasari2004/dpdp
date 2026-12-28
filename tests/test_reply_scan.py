"""Provider-reply screening for NER types (PERSON, LOCATION, ORGANIZATION).

The detector is a stub that returns a PERSON span for a fixed synthetic name, so these tests do not depend
on the statistical models. They call the reply-scan step directly and check the text it returns.
"""

from __future__ import annotations

from gds.detection import Detection
from gds.gateway import Gateway
from gds.masking import RequestMap
from gds.policy import Policy

NAME = "Max Mustermann"  # synthetic name used only in tests


class NameDetector:
    def analyze(self, text, language, min_score, allow_list, thresholds, strict_credentials=False, uncertain=False):
        found = []
        start = text.find(NAME)
        if start >= 0:
            found.append(Detection("PERSON", start, start + len(NAME), 0.9, NAME, language))
        return found


def scan(policy, reply, request_map=None):
    gateway = Gateway(settings=None, store=None, detector=NameDetector(), providers={}, model_map={})
    return gateway._scan_and_restore_reply(
        reply, request_map or RequestMap(), policy, "de", frozenset()
    )


def test_standard_profile_does_not_scan_names_in_replies():
    text, stats = scan(Policy(), f"Hallo {NAME}")
    assert NAME in text
    assert stats.redacted == 0


def test_strict_profile_redacts_names_in_replies():
    strict = Policy(reply_scan_ner_types=True, entities={"PERSON": "mask"})
    text, stats = scan(strict, f"Hallo {NAME}")
    assert NAME not in text
    assert "[REDACTED:PERSON]" in text
    assert stats.redacted == 1


def test_strict_profile_keeps_restored_placeholders_and_redacts_only_new_names():
    strict = Policy(reply_scan_ner_types=True, entities={"PERSON": "mask", "EMAIL_ADDRESS": "mask"})
    request_map = RequestMap()
    email = "anna@example.test"
    masked = request_map.mask(
        f"Mail an {email}",
        [Detection("EMAIL_ADDRESS", 8, 8 + len(email), 0.9, email, "de")],
    )
    placeholder = masked.split()[-1]
    text, stats = scan(strict, f"Bitte {placeholder} kontaktieren, {NAME} hat zugestimmt.", request_map)
    assert email in text, "the placeholder issued for this request must be restored to the caller"
    assert NAME not in text and "[REDACTED:PERSON]" in text
    assert stats.restored == 1 and stats.redacted == 1


def test_shipped_policy_files_parse_and_only_the_strict_one_scans_replies():
    from pathlib import Path

    from gds.policy import parse_policy_yaml

    root = Path(__file__).resolve().parent.parent
    standard, _ = parse_policy_yaml((root / "policy" / "policy.yaml").read_text(encoding="utf-8"))
    strict, _ = parse_policy_yaml((root / "policy" / "policy-strict.yaml").read_text(encoding="utf-8"))
    assert standard.reply_scan_ner_types is False
    assert strict.reply_scan_ner_types is True
    assert strict.entities["ORGANIZATION"] == "mask"

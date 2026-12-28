import pytest

from gds.detection import Detection
from gds.masking import MapClosedError, RequestMap


def _d(entity, start, end, value):
    return Detection(entity_type=entity, start=start, end=end, score=1.0, value=value, language="en")


def test_same_value_same_placeholder_and_numbering_per_type():
    text = "A a@x.com B a@x.com C b@x.com"
    spans = []
    for value in ["a@x.com", "a@x.com", "b@x.com"]:
        start = text.index(value, spans[-1][1] if spans else 0)
        spans.append((start, start + len(value)))
    dets = [_d("EMAIL_ADDRESS", s, e, text[s:e]) for s, e in spans]
    rmap = RequestMap()
    masked = rmap.mask(text, dets)
    assert masked == "A <EMAIL_ADDRESS_1> B <EMAIL_ADDRESS_1> C <EMAIL_ADDRESS_2>"


def test_restore_round_trip_and_unrestored_counted():
    rmap = RequestMap()
    rmap.mask("IBAN DE89", [_d("IBAN_CODE", 5, 9, "DE89")])
    restored, ok, missing = rmap.restore("ok <IBAN_CODE_1> and <IBAN_CODE_9>")
    assert restored == "ok DE89 and [UNRESOLVED]"
    assert (ok, missing) == (1, 1)


def test_clear_removes_all_mappings():
    rmap = RequestMap()
    rmap.mask("x DE89", [_d("IBAN_CODE", 2, 6, "DE89")])
    assert len(rmap) == 1
    rmap.clear()
    assert len(rmap) == 0
    with pytest.raises(MapClosedError):
        rmap.restore("<IBAN_CODE_1>")


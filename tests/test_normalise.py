from gds.normalise import normalise_with_map, to_original_span


def test_fullwidth_email_is_normalised_and_mapped_back():
    original = "ｍａｒｉｅ＠example.com"
    text, origin = normalise_with_map(original)
    assert text == "marie@example.com"
    start, end = text.index("@"), text.index("@") + len("@example.com")
    assert to_original_span(origin, start, end) == (original.index("＠"), len(original))


def test_zero_width_characters_are_removed_and_offsets_kept():
    original = "mail: ma\u200brie@example.com"
    text, origin = normalise_with_map(original)
    assert "\u200b" not in text
    start = text.index("marie")
    s, e = to_original_span(origin, start, start + 5)
    assert original[s:e] == "ma\u200brie"


def test_empty_span_rejected():
    import pytest

    with pytest.raises(ValueError):
        to_original_span([0, 1], 1, 1)

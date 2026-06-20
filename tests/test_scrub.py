"""Pure tests for the deterministic core. No LLM involved — these must always pass."""

from app.detect import PIIItem, detect_regex
from app.scrub import restore, scrub


def items(*pairs):
    return [PIIItem(index=i + 1, type=t, value=v) for i, (t, v) in enumerate(pairs)]


def test_round_trip_is_identity():
    text = "Email john.doe@email.com or call 555-123-4567."
    its = items(("EMAIL", "john.doe@email.com"), ("PHONE", "555-123-4567"))
    scrubbed, mapping = scrub(text, its)
    assert "john.doe@email.com" not in scrubbed
    assert "555-123-4567" not in scrubbed
    assert restore(scrubbed, mapping) == text


def test_placeholders_are_typed_and_numbered():
    text = "a@b.com and c@d.com"
    its = items(("EMAIL", "a@b.com"), ("EMAIL", "c@d.com"))
    scrubbed, mapping = scrub(text, its)
    assert set(mapping) == {"[EMAIL_1]", "[EMAIL_2]"}
    assert restore(scrubbed, mapping) == text


def test_duplicate_value_maps_to_single_placeholder():
    text = "ping a@b.com, again a@b.com"
    its = items(("EMAIL", "a@b.com"), ("EMAIL", "a@b.com"))
    scrubbed, mapping = scrub(text, its)
    assert len(mapping) == 1
    assert scrubbed.count("[EMAIL_1]") == 2
    assert restore(scrubbed, mapping) == text


def test_longer_value_not_clobbered_by_shorter_substring():
    # "Ann" is a substring of "Anna"; longest-first replacement must keep them distinct.
    text = "Anna met Ann."
    its = items(("NAME", "Anna"), ("NAME", "Ann"))
    scrubbed, mapping = scrub(text, its)
    assert restore(scrubbed, mapping) == text
    assert "Anna" not in scrubbed and "Ann." in restore(scrubbed, mapping)


def test_empty_values_skipped():
    text = "nothing here"
    scrubbed, mapping = scrub(text, items(("OTHER", "  ")))
    assert scrubbed == text and mapping == {}


def test_regex_detector_catches_obvious_pii():
    text = "John Smith, john@x.com, 555-123-4567, SSN 123-45-6789"
    out = detect_regex(text)
    found = {it.type for it in out.items}
    assert {"EMAIL", "PHONE", "SSN"} <= found
    assert out.contains_sensitive is True


def test_regex_detector_clean_text_has_no_sensitive():
    out = detect_regex("This document contains no personal information.")
    assert out.contains_sensitive is False

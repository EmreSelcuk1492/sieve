"""The deterministic core: scrub() and restore().

NO LLM lives here. Given a list of detected PII items, these functions do the
exact, reversible work of swapping values for placeholders and back. Keeping
this separate from detection is what makes Sieve trustworthy — the risky/fuzzy
step (the model) can never silently corrupt the mapping.
"""

from __future__ import annotations

import re

from app.detect import PIIItem


def _replace_all(text: str, value: str, placeholder: str) -> str:
    """Replace `value` with `placeholder`.

    Uses word boundaries when the value is "word-like" (alphanumeric edges) to
    reduce the classic over-replace bug where a short value is a substring of a
    normal word. Falls back to a literal replace for values with punctuation
    edges (emails, phone numbers) where \\b doesn't apply cleanly.
    """
    if value and value[0].isalnum() and value[-1].isalnum():
        return re.sub(rf"\b{re.escape(value)}\b", placeholder, text)
    return text.replace(value, placeholder)


def scrub(text: str, items: list[PIIItem]) -> tuple[str, dict[str, str]]:
    """Replace each PII value with a reversible `[TYPE_n]` placeholder.

    Returns the scrubbed text and a mapping of placeholder -> original value.
    The same value always maps to the same placeholder. Longer values are
    replaced first so a value that contains a shorter one isn't clobbered.
    """
    # Dedupe by value (first type wins); identical values share one placeholder.
    unique: list[PIIItem] = []
    seen: set[str] = set()
    for it in items:
        v = it.value.strip()
        if not v or v in seen:
            continue
        seen.add(v)
        unique.append(it)

    # Replace longest first to avoid substring collisions.
    unique.sort(key=lambda it: len(it.value), reverse=True)

    counters: dict[str, int] = {}
    mapping: dict[str, str] = {}
    scrubbed = text
    for it in unique:
        counters[it.type] = counters.get(it.type, 0) + 1
        placeholder = f"[{it.type}_{counters[it.type]}]"
        mapping[placeholder] = it.value
        scrubbed = _replace_all(scrubbed, it.value, placeholder)
    return scrubbed, mapping


def restore(scrubbed: str, mapping: dict[str, str]) -> str:
    """Swap every placeholder back to its original value."""
    restored = scrubbed
    for placeholder, original in mapping.items():
        restored = restored.replace(placeholder, original)
    return restored

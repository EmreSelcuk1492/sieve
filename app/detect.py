"""PII detection — the only fuzzy part of Sieve.

The detector is *pluggable*. Two backends:

  - "local-llm" / "cloud-llm": the real BAML `ExtractPII` function. This is the
    point of the project; it catches names and context-dependent PII that regex
    cannot.
  - "regex": a deterministic fallback that needs NO model and NO network. It
    keeps the demo runnable with zero setup, and doubles as the baseline the
    eval harness compares the LLM against.

Everything here returns the same small `PIIExtraction` shape, so the rest of the
app (scrub/restore, the API) never needs to know which backend ran.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field


@dataclass
class PIIItem:
    index: int
    type: str          # one of the PIIType names, e.g. "EMAIL"
    value: str         # verbatim substring from the document
    start: int = -1    # char offset in the document (-1 if unknown)
    end: int = -1


@dataclass
class PIIExtraction:
    items: list[PIIItem] = field(default_factory=list)
    contains_sensitive: bool = False
    backend: str = "regex"   # which detector produced this


# --- Regex fallback ---------------------------------------------------------
# Ordered most-specific first. NAME detection is intentionally conservative —
# regex is bad at names, which is exactly why the LLM backend exists.

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("CREDIT_CARD", re.compile(r"\b(?:\d[ -]?){13,16}\b")),
    ("PHONE", re.compile(
        r"\b(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b")),
    ("DATE_OF_BIRTH", re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b")),
    ("ADDRESS", re.compile(
        r"\b\d{1,5}\s+(?:[A-Z][a-z]+\s?){1,3}"
        r"(?:St|Street|Ave|Avenue|Blvd|Boulevard|Rd|Road|Ln|Lane|Dr|Drive|Ct|Court|Way)\b")),
    # Conservative name heuristic: two or three capitalized words in a row.
    ("NAME", re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2}\b")),
]

_SENSITIVE = {"SSN", "CREDIT_CARD"}


def detect_regex(document: str) -> PIIExtraction:
    """Deterministic, network-free PII detection."""
    spans: list[tuple[int, int, str, str]] = []  # (start, end, type, value)
    taken: list[tuple[int, int]] = []

    def overlaps(s: int, e: int) -> bool:
        return any(s < te and e > ts for ts, te in taken)

    for pii_type, pattern in _PATTERNS:
        for m in pattern.finditer(document):
            s, e = m.span()
            if overlaps(s, e):
                continue          # earlier, more-specific match wins
            taken.append((s, e))
            spans.append((s, e, pii_type, m.group()))

    spans.sort(key=lambda x: x[0])  # document order
    items = [
        PIIItem(index=i + 1, type=t, value=v, start=s, end=e)
        for i, (s, e, t, v) in enumerate(spans)
    ]
    sensitive = any(it.type in _SENSITIVE for it in items)
    return PIIExtraction(items=items, contains_sensitive=sensitive, backend="regex")


# --- BAML backend -----------------------------------------------------------

async def detect_baml(document: str) -> PIIExtraction:
    """Call the real BAML `ExtractPII`. Raises if baml_client isn't built/usable."""
    from baml_client import b  # generated; import lazily so regex works without it

    result = await b.ExtractPII(document)
    items: list[PIIItem] = []
    cursor = 0  # forward cursor so duplicate values resolve to distinct offsets
    for it in result.items:
        # The @check on PIIItem.value makes BAML wrap it as Checked[str]; the
        # actual string is on .value. Unwrap so the rest stays plain strings.
        value = getattr(it.value, "value", it.value)
        start = document.find(value, cursor)
        if start == -1:
            start = document.find(value)  # value may appear before the cursor
        end = start + len(value) if start != -1 else -1
        if start != -1:
            cursor = end
        items.append(PIIItem(
            index=it.index,
            type=str(getattr(it.type, "value", it.type)),
            value=value, start=start, end=end,
        ))
    # SecureLocalLLM is the default client in pii.baml, so report it as local.
    backend = os.getenv("SIEVE_LLM_LABEL", "local-llm")
    return PIIExtraction(items=items, contains_sensitive=result.containsSensitivePII, backend=backend)


def baml_available() -> bool:
    """True if the generated client can be imported (i.e. `baml-cli generate` ran)."""
    try:
        import baml_client  # noqa: F401
        return True
    except Exception:
        return False


def filter_types(extraction: PIIExtraction, allowed: list[str] | None) -> PIIExtraction:
    """Keep only items whose type is in `allowed` (None / empty = keep all)."""
    if not allowed:
        return extraction
    allow = {t.upper() for t in allowed}
    kept = [it for it in extraction.items if it.type.upper() in allow]
    extraction.items = kept
    extraction.contains_sensitive = any(it.type in _SENSITIVE for it in kept)
    return extraction


# --- Front door -------------------------------------------------------------

async def detect(document: str, *, prefer: str | None = None) -> PIIExtraction:
    """Detect PII, preferring the LLM backend and falling back to regex.

    `prefer` ("baml" or "regex") overrides the default. Default is taken from
    the SIEVE_BACKEND env var, else "baml". Any BAML failure (no client built,
    Ollama down, bad key) degrades gracefully to regex so the demo never 500s.
    """
    choice = prefer or os.getenv("SIEVE_BACKEND", "baml")
    if choice == "regex":
        return detect_regex(document)
    try:
        return await detect_baml(document)
    except Exception:
        out = detect_regex(document)
        out.backend = "regex (llm-unavailable)"
        return out

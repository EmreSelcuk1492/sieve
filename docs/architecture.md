# Architecture

```
                    ┌─────────────────────────────────────────────┐
   raw text  ─────▶ │  detect()        app/detect.py               │
                    │   ├─ detect_baml()  → BAML ExtractPII (LLM)   │  ← fuzzy: the only place
                    │   └─ detect_regex() → deterministic fallback  │    a model is involved
                    └───────────────┬─────────────────────────────┘
                                    │  PIIExtraction { items[], contains_sensitive, backend }
                                    ▼
                    ┌─────────────────────────────────────────────┐
                    │  scrub()         app/scrub.py  (PURE PYTHON) │  ← exact + reversible.
                    │   value → [TYPE_n] placeholder, build mapping│    No LLM. Always-passing tests.
                    └───────────────┬─────────────────────────────┘
                                    │  scrubbed text  +  mapping (placeholder → original)
                                    ▼
              store.put(mapping) → mapping_id        ← in-memory, app/store.py (no DB)
                                    │
        scrubbed text + mapping_id  │  ✅ safe to send to any cloud LLM
                                    ▼
                    ┌─────────────────────────────────────────────┐
                    │  restore()       app/scrub.py  (PURE PYTHON) │
                    │   [TYPE_n] → original, using the mapping     │
                    └─────────────────────────────────────────────┘
```

## Why this shape
- **One fuzzy step, isolated.** Detection is the only non-deterministic part. If the
  LLM is wrong, the blast radius is a missed/extra redaction — never a corrupted
  restore, because scrub/restore are deterministic and tested independently of any model.
- **Pluggable detector, uniform output.** `detect_baml()` and `detect_regex()` both
  return `PIIExtraction`, so `main.py` and `scrub.py` are backend-agnostic. The API
  degrades to regex automatically if BAML/Ollama is unavailable — the demo never 500s.
- **Provider abstraction lives in BAML, not Python.** Local↔cloud is a one-line change
  in `baml_src/pii.baml`. The Python side doesn't know or care which model ran.

## Request flow (Sprint 1, synchronous)
```
POST /scrub   { text }                    → { scrubbed, mapping_id, contains_sensitive, backend, items }
POST /restore { scrubbed, mapping_id }    → { text }
```

## Sprint 2 async option (not built yet — deliberately deferred, PRD §11 S2-5)
```
POST /scrub          → { job_id }                  (enqueue, return immediately)
GET  /scrub/{job_id} → { status, result }          (poll)
```
Adding the queue (arq + Redis) before feeling the need for it is the classic
over-engineering trap. Stay synchronous until there's a real reason.

## Known limitations (good learning-log fodder)
- **Placeholder collisions:** naive `.replace()` over-replaces when a PII value is a
  substring of normal text. Mitigated in `scrub.py` by replacing longest values first
  and using word boundaries for word-like values. Not bulletproof for every edge case.
- **Regex name detection is weak** by design — it's the baseline the LLM must beat.
- **Mappings are in-memory:** a server restart forgets them (fine for a demo; a real
  deployment would need a store with TTLs).

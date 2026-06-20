# Learning Log

One entry per concept worth keeping. For each: what I built, what confused me,
what I now understand. This is the artifact that proves growth (PRD §13).

---

### Why detection and scrubbing are separated
**Built:** `detect.py` (fuzzy, LLM or regex) vs `scrub.py` (exact, pure Python).
**Understand:** the model is allowed to be wrong about *what* is PII, but it can
never corrupt the reversible mapping, because replacement/restore is deterministic
code the model never touches. That separation is the entire trust story. If the LLM
hallucinates, worst case is a missed or over-eager redaction — never a broken restore.

### Why there's a regex fallback at all
**Built:** `detect_regex()` + graceful degrade in `detect()`.
**Understand:** it makes the demo runnable with zero setup (no Ollama, no keys) and
doubles as the **baseline** the eval compares the LLM against. The regex baseline
already hits ~89% recall on obvious PII — the LLM has to earn its keep on the hard
cases (names in context, obfuscated "j dot smith at gmail dot com", international
numbers, routing numbers). That's exactly what the eval is designed to expose.

### baml_src/ vs baml_client/
**Understand:** `baml_src/` is what *I* write (schema + functions + clients).
`baml_client/` is *generated* by `baml-cli generate` — a typed Pydantic wrapper I
import but never hand-edit. It's gitignored and rebuilt at deploy so it always
matches the current source and the pinned `baml-py` version.

---

### Making it configurable without hardcoding the UI
**Built:** `GET /config` advertises capabilities (available backends, PII types, placeholder
styles); the frontend renders itself from that response. `POST /scrub` gained `backend`,
`types` (allowlist), `style`, and `explain`.
**Understand:** the server is the single source of truth for what's possible. When the LLM
backend isn't built, `/config` reports `baml: available=false` and the UI disables it —
no client-side guessing, and the same HTML works whether or not Ollama is installed. The
`explain` flag is the clean way to keep the production response lean (no PII values) while
still powering a rich local visualization.

### Reversible placeholder styles
**Understand:** any placeholder style has to stay *unique* or restore breaks — a plain
"█████" block can't be reversed. So even the type-hiding "redacted" style numbers globally
(`[REDACTED_3]`). Style is cosmetic; uniqueness is load-bearing.

## Still to capture (after the real-model run)
- [ ] What changed (and what didn't) when I swapped cloud → local model? (one-line diff)
- [ ] What did the eval say about local vs cloud quality? Was I surprised?
- [ ] What broke first with Ollama, and how did I debug it?
- [ ] The placeholder-collision gotcha — did word-boundary replacement fully solve it?

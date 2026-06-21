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

### Turning on the local LLM — what actually happened (2026-06-20)
**Built:** Ollama + `llama3.1:latest` + `baml-py` + `baml-cli generate`, then pointed the
running API at the `baml` backend.
**The bug that bit me:** adding `@check(plausible_email, …)` to `PIIItem.value` made BAML
wrap that field as `Checked[str]` in the generated client. My `detect_baml()` treated
`it.value` as a plain string, threw, and the app *silently fell back to regex* — the eval
even printed `backend: regex (llm-unavailable)` while the BAML log clearly showed a perfect
model response. Lesson: a `@check`/`@assert` on a field changes its generated Python type;
unwrap with `getattr(it.value, "value", it.value)`. Also: silent fallbacks hide real errors —
the `backend` field in the response is what told me it fell back.
**What the model nailed that regex can't:** "Dr. Alan Turing" (name), "+44 20 7946 0958"
(international phone), and the obfuscated "j dot smith at gmail dot com" / "five five five,
two one two, oh oh oh oh". That's the entire pitch in one example.

### What changed swapping engines — and what didn't
**Understand:** swapping regex→LLM was *zero* Python changes in the calling code — same
`detect()` front door, same `PIIExtraction` shape, same `scrub()`/`restore()`. The only
knob is the `backend` arg / `client` in `pii.baml`. That's the provider-abstraction payoff
the PRD kept promising, felt firsthand.

### The eval numbers (local LLM vs regex, 20 docs)
| engine | recall | precision | f1 |
|--------|--------|-----------|-----|
| regex | 88.9% | **97.0%** | 92.8% |
| llama3.1 | **94.4%** | 87.2% | 90.7% |

**Was I surprised?** The *direction* matched the prediction (LLM catches more) but the
**precision drop was the real lesson**: llama3.1 over-redacted "next Tuesday", "conference
room B", "patient #4471". Higher recall, lower precision — you don't get both for free.
For a privacy tool, erring toward over-redaction is arguably the *safe* failure, which is a
nice point for the writeup. (Cloud comparison still TODO — needs OPENAI_API_KEY.)
Tip: run evals with `BAML_LOG=off` to silence the per-call prompt dump.

### The placeholder-collision gotcha — solved?
**Understand:** longest-first + word-boundary replacement handled the "Ann"/"Anna" case in
tests, but it's not bulletproof for every punctuation-edge value. Still a known limitation,
not a guarantee.

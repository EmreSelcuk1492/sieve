# How Sieve works — the whole thing, in plain English

A tour of every concept in this project, why it's here, and where to look in the
code. Read top to bottom; it builds up.

---

## 1. The one-sentence idea
You want to use a powerful cloud AI (Claude, GPT, Gemini), but your text contains
personal data you're not allowed to send to a third party. **Sieve strips the
personal data out first**, on hardware you control, leaving text that's safe to send
— and it can put the originals back afterward.

## 2. The pipeline (the spine of everything)
```
raw text → detect PII → scrub (swap for placeholders) → SAFE text + a private map
                                                              │
                                              send SAFE text to the cloud AI
                                                              │
                                          ← restore (put originals back) ← reply
```
Four stages. The visual playground (`web/index.html`) is literally this pipeline as
a moving picture: **Raw → Sieve → Scrubbed → Restore**.

**The crucial split:** only the *detect* step is fuzzy/AI. Everything else — swapping
values for `[EMAIL_1]`, remembering the map, putting it back — is plain, exact Python
(`app/scrub.py`). That separation is the entire trust story: even if the AI is wrong
about what counts as PII, it can never corrupt the reversible mapping. Worst case is a
missed or over-eager redaction, never a broken restore.

## 3. What "PII" means here
Personally Identifiable Information: names, emails, phones, addresses, SSNs, credit
cards, dates of birth. Some are *sensitive* (SSN, card) — Sieve flags those with
`contains_sensitive` so a UI can warn. See `PIIType` in `baml_src/pii.baml`.

## 4. The two detection engines (and why both exist)
- **Regex engine** (`app/detect.py:detect_regex`) — hand-written patterns. No model,
  no network, instant. Great for emails/phones/SSNs (rigid formats). **Bad at names**
  and anything contextual. It's the always-available fallback AND the baseline we
  measure the AI against.
- **LLM engine** (`detect_baml`) — a real language model reads the text and *understands*
  it: it catches "Dr. Alan Turing" as a name, or "j dot smith at gmail dot com" as an
  obfuscated email, which no regex reasonably can.

Both return the **same shape** (`PIIExtraction`), so the rest of the app doesn't care
which ran. If the LLM is unavailable, the API silently falls back to regex — the demo
never crashes. (`detect()` is the front door that picks.)

## 5. What BAML is (and why we're not just calling an API)
**BAML** is a small language for writing LLM calls as **type-safe functions**. Instead
of hand-building a prompt string and praying the model returns clean JSON, you declare:

- the **output shape** you want (`class PIIExtraction { items PIIItem[]; ... }`), and
- a **function** (`ExtractPII(document) -> PIIExtraction`) with the prompt.

You run `baml-cli generate`, and BAML writes a typed Python client (`baml_client/`)
you call like a normal function: `result = await b.ExtractPII(text)`. `result.items`
is real, validated, autocompleted Python — not a dict you have to parse and guard.

Why it's worth it:
- **You stop writing parsing/validation glue.** The types ARE the contract.
- **Swapping models is one line.** Local↔cloud is just changing `client` in the
  function — the Python doesn't change at all (see §7). That's the headline upside.
- **You can test the prompt without running the app** — the `test` blocks in
  `pii.baml` run right in the editor.

`baml_src/` = what you write. `baml_client/` = generated, gitignored, rebuilt at
deploy. The engine that actually runs lives in the `baml-py` pip package.

## 6. Schema-Aligned Parsing (SAP) — the `{{ ctx.output_format }}` bit
Models don't always emit perfect JSON — trailing commas, a stray `$`, markdown fences.
BAML injects formatting instructions into the prompt (via `{{ ctx.output_format }}`)
and then **coerces** the messy output into your declared schema instead of throwing.
This is why BAML is more robust than "call the API and `json.loads` it." You'll see
`{{ ctx.output_format }}` in the `ExtractPII` prompt.

## 7. Local vs cloud — the privacy tradeoff (the heart of the project)
The same `ExtractPII` function can point at:
- **`SecureLocalLLM`** — a model running on YOUR machine via **Ollama**. The text never
  leaves the box. Slower, smaller, will miss more. This is the privacy guarantee.
- **`CloudLLM`** — OpenAI/Anthropic. Faster, sharper, but the text leaves your control.

Switching is **one line** in `baml_src/pii.baml` (`client SecureLocalLLM` →
`client CloudLLM`). Same code, same types, different privacy/quality point. The eval
(§9) puts numbers on exactly what you trade.

**Ollama** is the tool that runs open models locally. BAML talks to it through the
`openai-generic` provider pointed at `http://localhost:11434/v1` (Ollama speaks the
OpenAI API format). See `baml_src/clients.baml`.

## 8. Reversible placeholders — the deterministic core
`scrub()` replaces each detected value with a unique token and remembers the map:
`[EMAIL_1] → john.doe@email.com`. `restore()` walks the map backward. Rules that make
it trustworthy (`app/scrub.py`):
- **Unique tokens** — so restore is lossless. Even the type-hiding `[REDACTED_3]` style
  numbers globally; a plain "█████" block could never be reversed.
- **Longest-first replacement + word boundaries** — so "Ann" doesn't clobber "Anna".
- The **map stays server-side**, keyed by a random `mapping_id` (`app/store.py`,
  in-memory, no database). The cloud AI only ever sees placeholders.

## 9. Proving it works — the eval (numbers, not vibes)
`evals/run_eval.py` runs a labeled set (`evals/dataset.jsonl`) through an engine and
prints **recall** (of all PII present, how much did we catch?) and **precision** (of
what we flagged, how much was really PII? — low precision = over-redaction). Today's
regex baseline: **88.9% recall / 97.0% precision**. The point of Track A's eval run is
to show the LLM closing that recall gap on the hard cases — with a real scorecard.

## 10. Constraints — from "structured" to "trustworthy structured"
BAML can validate fields. `pii.baml` has a `@check` that flags an EMAIL-typed value
that doesn't look like an email — non-blocking, surfaced to the caller. `@assert` would
instead reject the parse. This is how you stop the model from confidently mislabeling
data. (Syntax verified in `docs/baml-notes.md`.)

## 11. How it's served
A tiny **FastAPI** app (`app/main.py`): `POST /scrub`, `POST /restore`, `GET /config`
(so the UI configures itself), `GET /health`, and `GET /` (the playground). Synchronous
on purpose — the PRD deliberately avoids a job queue until there's a real need for one
(adding it early is the classic over-engineering trap).

## 12. Where to look / what to try next
- Watch it: `http://localhost:8000` (or `/#auto` to auto-run a sample).
- The fuzzy part: `app/detect.py`. The exact part: `app/scrub.py`.
- The AI contract: `baml_src/pii.baml` + `clients.baml`.
- Turn on the real model and run the eval: `docs/NEXT-SESSION.md` Track A.
- Keep notes in `docs/learning-log.md` — that's the artifact that shows what you learned.

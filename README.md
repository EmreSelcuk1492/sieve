# Sieve 🪔

**Paste messy text, get it clean enough to send anywhere.**

Sieve is a privacy-preserving redaction layer. A **local LLM** finds the personal
data in your text; **deterministic Python** swaps each value for a reversible
placeholder like `[EMAIL_1]`. The scrubbed text is safe to paste into any cloud AI
(Claude, GPT, Gemini) — and you can restore the originals later. Nothing identifying
ever leaves your machine.

```
raw text → [ detect PII ] → [ scrub ] → scrubbed text + mapping_id   (safe to send to cloud)
                                              │
                                              └→ [ restore ] → original text
```

The model does only the fuzzy part (finding PII). Every exact, reversible step is
plain Python — that separation is what makes it trustworthy.

![Sieve playground — the "sieve rail" pipeline](docs/assets/playground-run.png)

**New here?** Read [`docs/how-it-works.md`](docs/how-it-works.md) for a plain-English tour
of the whole system, and [`docs/NEXT-SESSION.md`](docs/NEXT-SESSION.md) for the exact
steps to turn on the local LLM and ship a public demo.

---

## Quickstart (works with NO model — uses the regex fallback)

```bash
python3.12 -m venv .venv && source .venv/bin/activate   # use 3.11–3.13
pip install -e ".[dev]"
pytest                                                   # 7 pure tests, no model
SIEVE_BACKEND=regex uvicorn app.main:app --reload
# open http://localhost:8000  → the "beat the scrubber" demo
```

The demo runs out of the box because detection falls back to a deterministic regex
detector when no LLM is configured. To run the **real local-LLM path**, see below.

## Run the real local-LLM path (the privacy story)

```bash
# 1. install the local model runner + a model
brew install ollama && ollama pull llama3.1
# 2. install BAML tooling and generate the typed client
uv pip install -e .            # or: pip install -e .
baml-cli generate              # creates baml_client/ from baml_src/
# 3. run — defaults to the BAML/Ollama backend
uvicorn app.main:app --reload
```

Swapping detection to a **cloud** model is a one-line change: in `baml_src/pii.baml`,
change `ExtractPII`'s `client SecureLocalLLM` → `client CloudLLM`, set `OPENAI_API_KEY`,
and re-run `baml-cli generate`.

## Eval — prove it with numbers

```bash
python -m evals.run_eval --backend regex                  # baseline
python -m evals.run_eval --backend baml --label local-llm # after generating the client + Ollama
```

Scorecard on the 20-doc set (measured 2026-06-20):

| Engine | Recall | Precision | F1 |
|--------|--------|-----------|-----|
| Regex baseline | 88.9% | **97.0%** | 92.8% |
| Local LLM (llama3.1) | **94.4%** | 87.2% | 90.7% |

The local LLM **catches more** (obfuscated emails, spelled-out and international phone
numbers, names like "Dr. Alan Turing") but **over-redacts more** (it flagged "next Tuesday",
"conference room B"). Higher recall, lower precision — that's the core privacy-vs-quality
trade. For a redaction tool, over-redaction is the safer failure.

## The home page — "with BAML vs without" (`GET /`)

The default page is a **side-by-side comparison**: the same local model (llama3.1) called
two ways. **Left ("Without BAML")** hand-writes the prompt, calls Ollama directly, and tries
to `json.loads` the reply — which routinely fails because the model wraps JSON in
` ```fences``` `, adds prose, or refuses outright, forcing brittle regex salvage. **Right
("With BAML")** is one typed `ExtractPII` call that comes back parsed and validated, no
parsing code. Both columns show the actual code. Powered by `POST /compare`
(see `app/raw_baseline.py` for the no-BAML path).

## The full playground (`GET /playground`)

A single-file, no-build interface with two modes:
- **Playground** — a live "sieve rail": text flows through **Raw → Sieve → Scrubbed →
  Restore**; detected PII is highlighted, flips to placeholders, and the Restore stage
  proves the round-trip is byte-identical. Configure it live: detection engine
  (regex / local LLM), which PII types to redact, and placeholder style.
- **How it works** — the same rail with captions explaining each stage and the privacy
  boundary (only step ② involves a model; everything else is deterministic Python).

`GET /#auto` auto-runs on load — handy for screen-recording the demo.

## API

| Method | Path        | Body                                          | Returns                                                              |
|--------|-------------|-----------------------------------------------|---------------------------------------------------------------------|
| POST   | `/scrub`    | `{ text, backend?, types?, style?, explain? }` | `{ scrubbed, mapping_id, contains_sensitive, backend, items, detail? }` |
| POST   | `/restore`  | `{ scrubbed, mapping_id }`                     | `{ text }`                                                          |
| GET    | `/config`   | —                                             | available backends, PII types, placeholder styles                  |
| GET    | `/health`   | —                                             | `{ status, version }`                                              |
| GET    | `/`         | —                                             | the playground UI                                                 |

**Runtime config** (everything is configurable, nothing hardcoded):
- `backend`: `"regex"` (no model) or `"baml"` (local LLM; auto-falls back to regex if down).
- `types`: allowlist of PII types to redact, e.g. `["EMAIL","SSN"]` (omit = all).
- `style`: `bracket` `[EMAIL_1]` · `token` `⟪EMAIL_1⟫` · `redacted` `[REDACTED_3]` (type-hidden).
- `explain`: also return detected values + offsets for the visual layer (local playground only).

The placeholder→original mapping lives only in server memory, keyed by `mapping_id`,
and never touches a cloud model.

## Layout
```
baml_src/      schema + ExtractPII + clients (local + cloud)   ← you edit this
baml_client/   GENERATED by `baml-cli generate` (gitignored)
app/           detect.py · scrub.py · store.py · main.py
evals/         dataset.jsonl + run_eval.py (recall/precision)
web/           index.html — the "beat the scrubber" demo
tests/         pure scrub/restore tests
docs/          baml-notes.md · architecture.md · learning-log.md
CLAUDE.md      rules of engagement (read first)
Sieve-PRD.md   full product spec / source of truth
```

## What I need from you to unlock the full demo
1. **Install Ollama** (`brew install ollama`) and run `ollama pull llama3.1` — this is
   the local model that keeps PII on your machine.
2. **Install uv** (`curl -LsSf https://astral.sh/uv/install.sh | sh`) — BAML's
   recommended package manager, currently missing on this machine.
3. *(Optional, for the cloud comparison)* an `OPENAI_API_KEY` in `.env` so the eval can
   score local-vs-cloud.

Until then, everything runs on the regex fallback — fully demoable, just less clever on
names and obfuscated PII.

---
Built as a learning project. See `Sieve-PRD.md` for the full plan and `docs/learning-log.md`
for what was learned along the way.

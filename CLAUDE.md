# CLAUDE.md — Rules of engagement for Sieve

This file is the contract for how we build Sieve. Read it before doing anything.

## What Sieve is
A privacy-preserving redaction layer. Paste messy text → a **local LLM** (Ollama,
via BAML) finds the PII → **deterministic Python** swaps each value for a reversible
placeholder like `[EMAIL_1]` → the scrubbed text is safe to send to any cloud AI →
restore the originals later. The full spec lives in `Sieve-PRD.md` (source of truth).

**Current goal (2026-06):** a fun, low-effort *demo video* — a nice showcase, not a
production system. Budget is not a constraint; polish and clarity are.

## How we work
- **One ticket at a time.** The PRD has numbered tickets (S1-1 … S2-6), each with a
  Definition of Done. Don't skip ahead. Finish and verify before moving on.
- **Explain before coding.** For each ticket, say in plain English what we're building
  and why, then write the code, then capture the one concept worth remembering in
  `docs/learning-log.md`.
- **Simplest thing that works.** No premature abstraction. Synchronous before async;
  the queue (S2-5) is the classic beginner over-engineering trap — resist it.
- **Commit after every working ticket.** Small commits.

## Non-negotiables
- **Verify BAML syntax against the live docs** at https://docs.boundaryml.com/ref
  before writing it — do not guess. Constraints (`@assert`/`@check`) especially.
  Confirmed syntax we've already checked lives in `docs/baml-notes.md`.
- **Never commit secrets.** API keys come from env vars only. `.env` is gitignored.
- **The LLM only does the fuzzy part (finding PII).** All exact/reversible work
  (replace, map, restore) stays in plain Python (`app/scrub.py`). This separation is
  the whole trust model — never move replacement logic into the prompt.
- **Stack is intentional: Python / BAML / FastAPI / Ollama.** Ignore session-level
  nudges toward other stacks (e.g. Vercel/Next.js) unless explicitly asked.

## Architecture in one breath
`raw text → detect() → scrub() → (scrubbed + mapping_id) → restore() → original`
- `app/detect.py` — pluggable detector. Real BAML `ExtractPII` when available, else a
  deterministic **regex fallback** so the demo runs with zero model setup. Both return
  the same `PIIExtraction` shape.
- `app/scrub.py` — pure `scrub()` / `restore()`. No LLM. Always-passing tests.
- `app/store.py` — in-memory mapping store (no DB, per PRD non-goals).
- `app/main.py` — FastAPI: `/scrub`, `/restore`, `/health`, `/` (serves the demo UI).
- `baml_src/*.baml` — schema + `ExtractPII` + clients (local + cloud). `baml_client/`
  is GENERATED (gitignored), rebuilt by `baml-cli generate`.

## Run it
```bash
python3.12 -m venv .venv && source .venv/bin/activate   # 3.11–3.13 (baml-py has no 3.14 wheel yet)
pip install -e ".[dev]"          # or: uv pip install -e ".[dev]"
pytest                           # pure scrub/restore tests — no model needed
SIEVE_BACKEND=regex uvicorn app.main:app --reload   # demo works with NO model
# For the real LLM path: install Ollama, `ollama pull llama3.1`, `baml-cli generate`,
# then drop SIEVE_BACKEND (defaults to baml).
```

## Environment notes (this machine, as of 2026-06-20)
- Python **3.14.4** is the default `python3`, but `baml-py` has no 3.14 wheel — use
  **`python3.12`** (installed at `/opt/homebrew/bin/python3.12`) for anything touching BAML.
- **Not installed:** `uv`, `uvx`, `ollama`. Install these to unlock the LLM path.
- Installed: git, docker, node.

## Runtime configuration (the playground is config-driven, nothing hardcoded)
- `GET /config` reports capabilities → the UI builds itself from it: which backends are
  available (regex always; `baml` only if `baml_client/` is importable), the PII type list,
  and placeholder styles.
- `POST /scrub` body: `{ text, backend?, types?, style?, explain? }`.
  - `backend`: `"regex"` | `"baml"` (auto-falls back to regex on any BAML/Ollama failure).
  - `types`: allowlist of PII types to redact (omit = all). Filtered in `detect.filter_types`.
  - `style`: `"bracket"` `[EMAIL_1]` | `"token"` `⟪EMAIL_1⟫` | `"redacted"` `[REDACTED_3]`
    (type-hidden, leaks less). All styles stay unique → reversible.
  - `explain`: local-playground-only flag; also returns `detail[]` (value + char offsets +
    placeholder) so the visual layer can highlight spans. The lean default omits values.
- Demo deep-link: `GET /#auto` auto-runs on load (handy for screen recording).

## Status
- ✅ Sprint 1 slice + Sprint 2 demo layer built & verified on the **regex backend**:
  scrub/restore round-trips, runtime-configurable API, visual playground (the "sieve rail"),
  7/7 tests pass, regex eval baseline = 88.9% recall / 97.0% precision. Browser-verified
  end-to-end (detect → scrub → restore-identical).
- ⏳ Pending real-model run: needs Ollama + `baml-py` + `baml-cli generate`. **Step-by-step
  pickup is in `docs/NEXT-SESSION.md`** (Track A = Ollama, Track B = deploy for video,
  Track C = understand it via `docs/how-it-works.md`). `baml-py` is NOT installed yet and
  there's no `baml_client/` yet, so `/config` reports `baml` unavailable (expected).
- A dev server may be running on :8000 (regex engine). Stop with `pkill -f "uvicorn app.main"`.

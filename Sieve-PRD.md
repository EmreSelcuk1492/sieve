# Sieve — Product Requirements Document (PRD)

**One-liner:** A privacy-preserving redaction layer. Paste messy text, and Sieve uses a
local LLM (running on your own machine) to find and swap out personal information for
reversible placeholders — so the cleaned text is safe to send to any cloud AI, and you
can restore the originals later.

**Status:** Draft v1 — build spec for handoff to Claude Code
**Audience:** Claude Code (the coding agent) + a learning developer
**Estimated effort:** 2 one-week sprints, part-time friendly

> This is the canonical product spec persisted from the original handoff. It is the
> source of truth referenced by `CLAUDE.md`. See that file for our rules of engagement
> and `docs/` for verified BAML syntax, architecture, and the learning log.

---

## 1. The problem
Teams want powerful cloud LLMs but legal/compliance rules (GDPR, CCPA, HIPAA) often
forbid sending customer personal data to a third party. Sieve sits in front of any
cloud LLM: text passes through a local model first; PII is pulled out and replaced with
placeholders on infrastructure you control. The scrubbed text is safe to send anywhere;
when the cloud LLM responds, you restore the originals. This is the one scenario that
genuinely justifies running your own local model — the privacy guarantee only holds if
detection runs locally.

## 2. Goals & non-goals
**Goals:** detect/classify PII via a BAML function; reversible placeholder swap +
restore; run detection on a local model (privacy) with a cloud fallback; expose a small
HTTP API; ship a fun public "beat the scrubber" demo; measure quality with an eval harness.

**Non-goals (do NOT build):** accounts/auth/billing/multi-tenancy; a database of stored
documents (mappings stay in memory); production security hardening; image/PDF PII (text
only); beating commercial redaction tools on accuracy.

## 3. Glossary
- **PII** — data identifying a person (name, email, phone, SSN, DOB…).
- **BAML** — a small language for type-safe LLM prompt functions; you define input/output
  shapes and it calls the model and parses into those shapes.
- **baml_src/** — your `.baml` files. **baml_client/** — generated code you import.
- **SAP (Schema-Aligned Parsing)** — BAML coercing imperfect model output into your schema,
  injected via `{{ ctx.output_format }}`.
- **Ollama** — runs open-source LLMs locally. **Placeholder** — the token PII becomes, e.g.
  `[EMAIL_2]`, reversible via a mapping.
- **Recall / Precision** — caught/total PII vs flagged-correctly/all-flagged (low precision = over-redaction).

## 4. How BAML integrates
Write `.baml` → `baml-cli generate` → emits `baml_client/` → `from baml_client import b`
→ `b.YourFunction(...)`. The client is a thin typed wrapper over the engine shipped in
the `baml-py` pip package (needed at runtime; the CLI only at build/dev). BAML classes
become Pydantic models. Regenerate `baml_client/` at build time (`--no-tests` shrinks it).
Local model: `provider "openai-generic"` at `http://localhost:11434/v1`; swapping the
model is a one-line change to the function's `client`.

## 5. Tech stack
BAML (LLM logic) · Ollama llama3.1 (local) · OpenAI/Anthropic (cloud fallback) ·
Python 3.11+ · FastAPI · uv · Docker (multi-stage) · Fly.io/Railway · arq+Redis (Sprint 2,
optional) · plain HTML/JS demo. Start synchronous; add the queue only when you feel the need.

## 6. Architecture
`raw text → [BAML ExtractPII] (local by default) → scrub() (plain Python: replace + map) →
scrubbed text + mapping_id (safe to send to cloud) → restore() (swap back) → original`.
The LLM does only the fuzzy part; all exact/reversible work is deterministic Python.

Sprint 1 (sync): `POST /scrub {text} → {scrubbed, mapping_id, contains_sensitive}`;
`POST /restore {scrubbed, mapping_id} → {text}`.
Sprint 2 (async option): `/scrub → {job_id}`; worker runs ExtractPII; `GET /scrub/{job_id}`.

## 7–8. Schema, function, clients
`enum PIIType { NAME EMAIL PHONE SSN ADDRESS DATE_OF_BIRTH OTHER }`,
`class PIIItem { index int; type PIIType; value string }`,
`class PIIExtraction { items PIIItem[]; containsSensitivePII bool }`. Function `ExtractPII`
uses `SecureLocalLLM` (privacy) or `CloudLLM` (compare). Verify all BAML syntax against
the reference before writing it. Constraints (`@assert`/`@check`) added in Sprint 2.

## 9. Repo structure
`baml_src/` (clients, generators, pii) · `baml_client/` (generated, gitignored) · `app/`
(main, scrub, store) · `evals/` (dataset.jsonl, run_eval.py) · `web/index.html` · `tests/`
· Dockerfile · pyproject.toml · .env.example · .gitignore · README.md.

## 10. API
`POST /scrub`, `POST /restore`, `GET /health → {status:"ok"}`, `GET / → demo UI`.

## 11. Build plan
**Sprint 1 — make it work (cloud first, get it live):**
S1-1 setup · S1-2 schema+function · S1-3 in-IDE tests · S1-4 scrub/restore + pytest ·
S1-5 FastAPI endpoints (sync, in-memory store) · S1-6 Dockerize + deploy.
**Sprint 2 — make it real + fun:**
S2-1 local model swap (headline) · S2-2 constraints/validation · S2-3 eval harness
(recall/over-redaction, local vs cloud) · S2-4 demo UI + "beat the scrubber" ·
S2-5 (optional) async queue · S2-6 (optional) runtime model toggle via ClientRegistry.

## 12. What to cut if behind
Protect S2-1 (local swap) and S2-3 (eval). Cut the queue (S2-5), runtime toggle (S2-6),
trim the UI first. Sprint 1 alone is demoable.

## 13. Learning Log
Keep a running list (now at `docs/learning-log.md`): what I built, what confused me, what
I now understand. Showcase deliverables: live demo URL, public repo + README, eval
scorecard (recall/precision, local vs cloud), short writeup on the cloud-vs-local tradeoff.

## 14. Risks & gotchas
Version mismatch (pin VSCode extension == baml-py); re-run `baml-cli generate` after edits;
local model is slower/weaker (the eval reveals this — not a bug); placeholder collisions
(naive `.replace()` over-replaces — handle carefully); never commit `.env`/keys; don't add
the queue too early.

## 15. Definition of Done (whole project)
Live URL that redacts + restores; detection on a local model with a documented one-line
cloud swap; ≥1 validation constraint; eval harness producing recall/precision for local
AND cloud; demo UI with "beat the scrubber"; README; filled-in Learning Log.

## Appendix — useful commands
```bash
uv init && uv add baml-py fastapi "uvicorn[standard]"
uvx baml-cli init                  # scaffold baml_src/
uvx baml-cli generate              # build baml_client/ (dev)
uvx baml-cli generate --no-tests   # build for production (smaller)
ollama pull llama3.1 && ollama run llama3.1
uv run uvicorn app.main:app --reload
uv run pytest
```

## Appendix — source docs
- What/why BAML: https://docs.boundaryml.com/home
- PII example: https://docs.boundaryml.com/examples/prompt-engineering/pii-data-extraction-scrubbing
- Reducing hallucinations: https://docs.boundaryml.com/examples/prompt-engineering/reducing-hallucinations
- Reference (verify syntax here): https://docs.boundaryml.com/ref/overview
- Docker deployment: https://docs.boundaryml.com/guide/development/deploying/docker
- Ollama provider: https://docs.boundaryml.com/ref/llm-client-providers/openai-generic

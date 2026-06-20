# Next-session runbook

Pick up here. Three tracks, in order. Each is copy-paste-able. The repo already
runs end-to-end on the **regex** engine; these tracks light up the LLM and get a
public link for the video.

> Current state at handoff: Sprint 1 + the visual playground are built, committed,
> and browser-verified on the regex engine. `baml-py` is NOT yet installed and
> there is no `baml_client/` yet (so `/config` reports the Local-LLM engine as
> unavailable — that's expected). Use **python3.12** for anything BAML; 3.14 has no wheel.
> A dev server may still be running on :8000 (`pkill -f "uvicorn app.main"` to stop).

---

## Track A — turn on the local LLM (Ollama + BAML)

```bash
cd /Users/emreselcuk/documents/github/baml-proj

# 1. Install + start Ollama (the local model runner)
brew install ollama
ollama serve &                     # leave running; serves http://localhost:11434

# 2. Pull a model. llama3.1 (8B, ~4.7GB) matches clients.baml as-is.
#    Faster demo alt: `ollama pull llama3.2:3b` then set model "llama3.2:3b" in
#    baml_src/clients.baml (SecureLocalLLM).
ollama pull llama3.1

# 3. Install the BAML runtime + generate the typed client
source .venv/bin/activate          # the 3.12 venv (already created)
pip install "baml-py==0.222.0"     # pinned to generators.baml version
baml-cli generate                  # reads baml_src/ -> writes baml_client/

# 4. Restart the API. With baml_client/ present, /config auto-flips Local LLM on
#    and it becomes the default backend.
pkill -f "uvicorn app.main"; sleep 1
uvicorn app.main:app --reload      # open http://localhost:8000

# 5. Verify the LLM path actually ran (not the silent regex fallback):
curl -s localhost:8000/config | python3 -m json.tool      # baml -> available:true
curl -s -X POST localhost:8000/scrub -H 'content-type: application/json' \
  -d '{"text":"Call Dr. Alan Turing at alan@bletchley.uk","backend":"baml"}' | python3 -m json.tool
# backend field should read "local-llm". If it reads "regex (llm-unavailable)",
# the LLM call failed and fell back — see gotchas.
```

**Gotchas**
- **401 / auth error from Ollama:** some BAML versions want a non-empty key on
  `openai-generic`. Add `api_key "ollama"` to `SecureLocalLLM` in `baml_src/clients.baml`,
  then re-run `baml-cli generate`.
- **`baml-cli: command not found`:** it ships with `baml-py`; make sure the venv is
  active. Fallback: `python -m baml_py generate`.
- **Version mismatch:** keep `baml-py`, the `version` in `baml_src/generators.baml`
  (0.222.0), and the VSCode BAML extension all on the same version.
- **Slow first response:** the model loads into memory on the first call. Warm it
  with `ollama run llama3.1 "hi"` once before recording.

**Then run the real eval** (the money shot for the writeup):
```bash
python -m evals.run_eval --backend regex                    # baseline (~89% recall)
python -m evals.run_eval --backend baml --label local-llm   # the LLM
# Optional cloud comparison: set OPENAI_API_KEY in .env, change ExtractPII's
# client to CloudLLM in baml_src/pii.baml, `baml-cli generate`, then:
python -m evals.run_eval --backend baml --label cloud-llm
```

---

## Track B — trial → production (a public link for the video)

**Key constraint:** the regex engine runs anywhere; the **local-LLM engine needs
Ollama**, which typical serverless hosts don't have. So the standard play:

> **Deploy the regex playground publicly** for "try it live," and **demo the
> local-LLM path on the laptop** in the video. Best of both, least effort.

Quickest public deploy (Fly.io — uses the existing multi-stage `Dockerfile`):
```bash
brew install flyctl && fly auth login
fly launch --no-deploy            # generates fly.toml; pick a name + region
fly secrets set SIEVE_BACKEND=regex   # force regex on the public box (no Ollama there)
fly deploy
```
Railway/Render work the same way (point them at the Dockerfile, set
`SIEVE_BACKEND=regex`). Vercel can host the FastAPI app via its Python runtime too.

**One small TODO before a public regex deploy:** the Dockerfile runs `baml-cli
generate`, so in prod `/config` would advertise Local-LLM as *available* even though
no Ollama is reachable, and a user picking it would hit the silent fallback. Clean
fix: add a `SIEVE_DISABLE_LLM=1` env check in `app/main.py:config()` to force the
Local-LLM engine to report `available:false` in public deploys. ~5 lines.

**If you want the local LLM truly in the cloud** (the PRD's "this justifies your own
server"): a small GPU VM (or a CPU box for a 3B model) running Ollama + this app.
More setup; only worth it if the *live* demo must be the private path. For a video,
the laptop is simpler.

---

## Track C — understand what we're building
Read **`docs/how-it-works.md`** (written this session) — a plain-English tour of the
whole system: the pipeline, what BAML is and why, Schema-Aligned Parsing, Ollama, the
local-vs-cloud tradeoff, the eval, and the trust model. Then skim `docs/architecture.md`
for the diagram and `docs/baml-notes.md` for the verified syntax. Keep adding to
`docs/learning-log.md` as you go — that's your showcase artifact.

---

## Suggested order next time
1. Track A steps 1–4 → see real name detection in the FE.
2. Run the eval (Track A end) → capture the local-vs-regex scorecard.
3. Record the video (laptop, local-LLM path; use `/#auto` to pre-populate).
4. Track B → push the regex playground public so people can try it.
5. Push to GitHub (decide public/private) + write the 300-word tradeoff note.

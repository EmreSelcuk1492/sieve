# BAML notes — verified syntax (the stuff we must not guess)

Verified against https://docs.boundaryml.com on 2026-06-20. The PRD requires
checking syntax against live docs rather than guessing — this file is the cache
of what we've confirmed so we don't re-verify every time.

## The workflow
1. Edit `baml_src/*.baml`.
2. Run `baml-cli generate` → emits `baml_client/` (a typed Pydantic wrapper).
3. Python does `from baml_client import b` and calls `await b.ExtractPII(...)`.

- `baml_client/` is **generated** — gitignored, regenerated at build/deploy.
- Runtime needs the `baml-py` pip package (it holds the engine). The CLI is
  build/dev only. Use `baml-cli generate --no-tests` for production (smaller client).
- Keep the VSCode extension version == `baml-py` version == `generators.baml`
  `version` field. Mismatch is the #1 beginner footgun.

## Clients
A function's `client` is either a shorthand string or a named `client<llm>` block.

```baml
// shorthand
client "openai/gpt-5-mini"

// named, with options
client<llm> SecureLocalLLM {
  provider "openai-generic"
  options {
    base_url "http://localhost:11434/v1"   // Ollama's OpenAI-compatible endpoint; /v1 REQUIRED
    model "llama3.1:latest"
    temperature 0.0
    default_role "user"
  }
}
```
- Local model (Ollama): `provider "openai-generic"` + the localhost `/v1` base_url.
- Cloud: same provider, `base_url "https://api.openai.com/v1"`, `api_key env.OPENAI_API_KEY`.
- **Swapping local↔cloud is the one-line change** to `ExtractPII`'s `client`. That
  provider abstraction is the headline BAML upside — capture the diff in the learning log.

## Prompt blocks
- `{{ ctx.output_format }}` injects the Schema-Aligned Parsing instructions (how the
  model should shape its output) — always include it.
- `{{ _.role("user") }}` starts a user turn; text after it is the user message.

## Constraints (`@assert` / `@check`)
```baml
class PIIItem {
  value string @check(plausible_email, {{ this.type != "EMAIL" or this|regex_match("...@...") }})
}
```
- Field-level: `field type @assert(name, {{ jinja }})` or `@check(name, {{ jinja }})`.
- `@assert` = blocking; raises `BamlValidationError` on parse failure.
- `@check` = non-blocking; all checks run, result wrapped in `Checked<T>`.
- Block-level: `@@assert(name, {{ this.a > this.b }})` inside the class body.
- Reference the value with `this`; nested fields `this.field`. Jinja filters:
  `this|length`, `this|regex_match("pattern")`.
- In Python, a `@check` field exposes `obj.field.value` and
  `obj.field.checks['name'].status`.
- ⚠️ Do **not** put field-level `@assert`/`@check` inside `test` blocks — only
  `@@assert` evaluates there.

## Sources kept open
- PII example: https://docs.boundaryml.com/examples/prompt-engineering/pii-data-extraction-scrubbing
- openai-generic provider: https://docs.boundaryml.com/ref/llm-client-providers/openai-generic
- Checks & asserts: https://docs.boundaryml.com/guide/baml-advanced/checks-and-asserts
- Reference (verify everything here): https://docs.boundaryml.com/ref/overview

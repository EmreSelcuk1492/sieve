// Model configurations for Sieve.
//
// Two clients, one promise: swapping which model runs the detection is a
// ONE-LINE change in pii.baml (the `client` line of ExtractPII). Nothing else
// in the app changes. That provider-abstraction is the headline BAML upside.

// --- Cloud client -----------------------------------------------------------
// Fast feedback during dev; the quality/speed fallback when privacy isn't
// required. Reads its key from the OPENAI_API_KEY environment variable.
client<llm> CloudLLM {
  provider "openai-generic"
  options {
    base_url "https://api.openai.com/v1"
    model "gpt-5-mini"     // confirm a current model name before shipping
    api_key env.OPENAI_API_KEY
    temperature 0.0        // 0.0 = deterministic, better verbatim extraction
    default_role "user"
  }
}

// --- Local client (the privacy path) ----------------------------------------
// Requires Ollama running locally:  `ollama pull llama3.1`
// Nothing sent here ever leaves your machine. base_url MUST end in /v1.
client<llm> SecureLocalLLM {
  provider "openai-generic"
  options {
    base_url "http://localhost:11434/v1"
    model "llama3.1:latest"
    temperature 0.0
    default_role "user"
  }
}

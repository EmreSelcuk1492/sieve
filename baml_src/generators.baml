// Codegen settings. Normally created by `baml-cli init`.
// This tells baml-cli how to emit the baml_client/ package.
generator target {
  // The language for the generated client.
  output_type "python/pydantic"

  // Where the generated baml_client/ folder is written, relative to baml_src/.
  output_dir "../"

  // Pin this to the installed baml-py version (see pyproject.toml).
  // Keeping them in sync avoids the #1 beginner gotcha (version mismatch).
  version "0.222.0"

  // Use "async" so FastAPI handlers can `await b.ExtractPII(...)`.
  default_client_mode async
}

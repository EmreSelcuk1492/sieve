# Multi-stage build:
#   build stage   — install deps + regenerate baml_client/ from baml_src/
#   runtime stage — slim image with only what's needed to serve
#
# Key idea: baml_client/ is GENERATED at build time (it's gitignored), so the
# image always matches the current baml_src/ and the pinned baml-py version.

FROM python:3.12-slim AS build
WORKDIR /app

# uv = fast, reproducible installs (recommended by BAML docs).
RUN pip install --no-cache-dir uv

COPY pyproject.toml ./
RUN uv pip install --system --no-cache .

# Generate the typed client. --no-tests shrinks it for production.
COPY baml_src ./baml_src
RUN baml-cli generate --no-tests

# ---------------------------------------------------------------------------
FROM python:3.12-slim AS runtime
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PORT=8000

# Bring over installed packages and the generated client.
COPY --from=build /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=build /usr/local/bin /usr/local/bin
COPY --from=build /app/baml_client ./baml_client

COPY app ./app
COPY web ./web
COPY baml_src ./baml_src

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]

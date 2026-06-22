"""FastAPI app — the HTTP front door for Sieve.

Synchronous: POST /scrub runs detection inline and returns the scrubbed text
plus a mapping_id. POST /restore reverses it. The mapping never leaves the
server. GET /config tells the UI which backends/types/styles are available so
the playground is configured at runtime, not hardcoded.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app import __version__
from app.detect import baml_available, detect, filter_types
from app.sap_probe import baml_prompt_request, run_and_parse
from app.scrub import restore, scrub
from app.store import store

app = FastAPI(title="Sieve", version=__version__,
              description="Privacy-preserving PII redaction layer.")

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

PII_TYPES = ["NAME", "EMAIL", "PHONE", "SSN", "ADDRESS", "DATE_OF_BIRTH", "CREDIT_CARD", "OTHER"]
STYLES = [
    {"id": "bracket", "label": "[EMAIL_1]", "hint": "typed · default"},
    {"id": "token", "label": "⟪EMAIL_1⟫", "hint": "typed · glyphs"},
    {"id": "redacted", "label": "[REDACTED_3]", "hint": "type hidden · leaks less"},
]


# --- Request / response contracts (Pydantic = your typed API spec) ----------

class ScrubRequest(BaseModel):
    text: str = Field(..., description="Raw text that may contain PII.")
    backend: str | None = Field(
        None, description="Override detector: 'baml' or 'regex'. Default: server config.")
    types: list[str] | None = Field(
        None, description="Allowlist of PII types to redact. None = all.")
    style: str = Field("bracket", description="Placeholder style: bracket | token | redacted.")
    explain: bool = Field(
        False, description="Local-playground only: also return detected values + offsets for the visual layer.")


class PIIItemOut(BaseModel):
    type: str
    placeholder: str


class DetailOut(BaseModel):
    type: str
    value: str
    placeholder: str
    start: int
    end: int


class ScrubResponse(BaseModel):
    scrubbed: str
    mapping_id: str
    contains_sensitive: bool
    backend: str
    items: list[PIIItemOut]
    detail: list[DetailOut] | None = None


class RestoreRequest(BaseModel):
    scrubbed: str
    mapping_id: str


class RestoreResponse(BaseModel):
    text: str


# --- Routes -----------------------------------------------------------------

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/config")
def config() -> dict:
    """Runtime capabilities, so the UI configures itself instead of guessing."""
    llm_ok = baml_available()
    return {
        "version": __version__,
        "backends": [
            {"id": "regex", "label": "Regex", "sub": "no model · instant", "available": True},
            {"id": "baml", "label": "Local LLM", "sub": "Ollama · private", "available": llm_ok},
        ],
        "default_backend": "baml" if llm_ok else "regex",
        "pii_types": PII_TYPES,
        "styles": STYLES,
    }


@app.post("/scrub", response_model=ScrubResponse)
async def scrub_endpoint(req: ScrubRequest) -> ScrubResponse:
    extraction = await detect(req.text, prefer=req.backend)
    extraction = filter_types(extraction, req.types)
    scrubbed, mapping = scrub(req.text, extraction.items, style=req.style)
    mapping_id = store.put(mapping)

    items = [PIIItemOut(type=_type_of(ph), placeholder=ph) for ph in mapping]

    detail = None
    if req.explain:
        # value -> placeholder lookup from the mapping (placeholder -> value).
        v2p = {v: p for p, v in mapping.items()}
        detail = [
            DetailOut(type=it.type, value=it.value, placeholder=v2p[it.value],
                      start=it.start, end=it.end)
            for it in extraction.items if it.value in v2p
        ]

    return ScrubResponse(
        scrubbed=scrubbed,
        mapping_id=mapping_id,
        contains_sensitive=extraction.contains_sensitive,
        backend=extraction.backend,
        items=items,
        detail=detail,
    )


def _type_of(placeholder: str) -> str:
    # "[EMAIL_2]" / "⟪EMAIL_2⟫" / "[REDACTED_3]" -> the leading type label.
    core = placeholder.strip("[]⟪⟫")
    return core.rsplit("_", 1)[0]


@app.post("/restore", response_model=RestoreResponse)
async def restore_endpoint(req: RestoreRequest) -> RestoreResponse:
    mapping = store.get(req.mapping_id)
    if mapping is None:
        raise HTTPException(status_code=404, detail="Unknown mapping_id (server may have restarted).")
    return RestoreResponse(text=restore(req.scrubbed, mapping))


@app.post("/compare")
async def compare(req: ScrubRequest) -> dict:
    """Run the SAME text through both paths for the FE:
    `raw`  = hand-rolled prompt + json.loads (no BAML).
    `baml` = BAML's exact prompt, with that one reply parsed both ways — so the
             proof panel can show json.loads vs SAP on identical input."""
    # Without BAML — blocking urllib call, so push it off the event loop.
    try:
        raw = await run_in_threadpool(_raw_extract, req.text)
    except Exception as e:  # Ollama down, etc.
        raw = {"error": f"{type(e).__name__}: {e}"}

    # With BAML — exact prompt, single reply, parsed naively AND with SAP.
    try:
        url, payload = await baml_prompt_request(req.text)
        baml = await run_in_threadpool(run_and_parse, url, payload)
        baml["ok"] = baml["sap_ok"]
    except Exception as e:
        baml = {"ok": False, "error": f"{type(e).__name__}: {e}"}

    return {"text": req.text, "raw": raw, "baml": baml}


def _raw_extract(text: str) -> dict:
    from app.raw_baseline import extract_raw
    return extract_raw(text)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/playground")
def playground() -> FileResponse:
    return FileResponse(WEB_DIR / "playground.html")

"""FastAPI app — the HTTP front door for Sieve.

Sprint 1 is synchronous: POST /scrub runs detection inline and returns the
scrubbed text plus a mapping_id. POST /restore reverses it. The mapping never
leaves the server.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app import __version__
from app.detect import detect
from app.scrub import restore, scrub
from app.store import store

app = FastAPI(title="Sieve", version=__version__,
              description="Privacy-preserving PII redaction layer.")

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


# --- Request / response contracts (Pydantic = your typed API spec) ----------

class ScrubRequest(BaseModel):
    text: str = Field(..., description="Raw text that may contain PII.")
    backend: str | None = Field(
        None, description="Override detector: 'baml' or 'regex'. Default: server config.")


class PIIItemOut(BaseModel):
    type: str
    placeholder: str


class ScrubResponse(BaseModel):
    scrubbed: str
    mapping_id: str
    contains_sensitive: bool
    backend: str
    items: list[PIIItemOut]


class RestoreRequest(BaseModel):
    scrubbed: str
    mapping_id: str


class RestoreResponse(BaseModel):
    text: str


# --- Routes -----------------------------------------------------------------

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.post("/scrub", response_model=ScrubResponse)
async def scrub_endpoint(req: ScrubRequest) -> ScrubResponse:
    extraction = await detect(req.text, prefer=req.backend)
    scrubbed, mapping = scrub(req.text, extraction.items)
    mapping_id = store.put(mapping)
    # Placeholders look like "[EMAIL_2]" -> type is the part before the last "_".
    items = [
        PIIItemOut(type=placeholder.strip("[]").rsplit("_", 1)[0], placeholder=placeholder)
        for placeholder in mapping
    ]
    return ScrubResponse(
        scrubbed=scrubbed,
        mapping_id=mapping_id,
        contains_sensitive=extraction.contains_sensitive,
        backend=extraction.backend,
        items=items,
    )


@app.post("/restore", response_model=RestoreResponse)
async def restore_endpoint(req: RestoreRequest) -> RestoreResponse:
    mapping = store.get(req.mapping_id)
    if mapping is None:
        raise HTTPException(status_code=404, detail="Unknown mapping_id (server may have restarted).")
    return RestoreResponse(text=restore(req.scrubbed, mapping))


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")

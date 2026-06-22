"""The "without BAML" path — call the model yourself, parse the reply by hand.

This module exists to SHOW the contrast in the demo. It does what you'd write on
day one without BAML: hand-craft a prompt, POST to Ollama's OpenAI-compatible
endpoint, get back a raw string, and try to `json.loads` it.

The catch (which the demo makes visible): chat models wrap JSON in ```fences```
and add chatty prose like "Here is the extracted PII:" and "Note that…". So the
naive parse throws, and you're forced into brittle salvage code — per model, per
prompt, forever. BAML's Schema-Aligned Parsing deletes this whole problem.
"""

from __future__ import annotations

import json
import re
import time
import urllib.request

OLLAMA_URL = "http://localhost:11434/v1/chat/completions"
MODEL = "llama3.1:latest"

# A reasonable first-attempt prompt — NOT heroically constrained, because
# fighting the model into clean JSON by hand is exactly the work BAML removes.
PROMPT = (
    "Extract all personally identifiable information (PII) from the text below.\n"
    "Return JSON shaped like:\n"
    '{"items":[{"type":"EMAIL","value":"a@b.com"}],"containsSensitivePII":false}\n'
    "Allowed types: NAME, EMAIL, PHONE, SSN, ADDRESS, DATE_OF_BIRTH, CREDIT_CARD, OTHER.\n\n"
    "Text:\n"
)


def _call_ollama(text: str) -> str:
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": PROMPT + text}],
        "temperature": 0,
    }).encode()
    req = urllib.request.Request(
        OLLAMA_URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.loads(r.read())
    return data["choices"][0]["message"]["content"]


def extract_raw(text: str) -> dict:
    """Run the no-BAML pipeline and report exactly where parsing struggles."""
    t0 = time.time()
    reply = _call_ollama(text)
    ms = int((time.time() - t0) * 1000)

    # Attempt 1 — the naive thing every dev tries first.
    parsed = None
    naive_ok, naive_error = False, None
    try:
        parsed = json.loads(reply)
        naive_ok = True
    except Exception as e:
        naive_error = f"{type(e).__name__}: {e}"

    # Attempt 2 — brittle salvage: rip out the first {...} block and retry.
    salvage_used, salvage_ok, salvage_error = False, False, None
    if parsed is None:
        salvage_used = True
        try:
            m = re.search(r"\{.*\}", reply, re.S)
            if m:
                parsed = json.loads(m.group())
                salvage_ok = True
            else:
                salvage_error = "no JSON object found in reply"
        except Exception as e:
            salvage_error = f"{type(e).__name__}: {e}"

    # Hand-validate the shape (no types, no guarantees — just hope).
    items = []
    if isinstance(parsed, dict):
        for it in parsed.get("items", []):
            if isinstance(it, dict) and "type" in it and "value" in it:
                items.append({"type": str(it["type"]).upper(), "value": str(it["value"])})

    return {
        "reply": reply,
        "naive_ok": naive_ok,
        "naive_error": naive_error,
        "salvage_used": salvage_used,
        "salvage_ok": salvage_ok,
        "salvage_error": salvage_error,
        "items": items,
        "ms": ms,
    }

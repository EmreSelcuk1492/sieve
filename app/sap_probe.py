"""Controlled probe to isolate BAML's parser (Schema-Aligned Parsing).

Pulls BAML's EXACT prompt, calls the model once, then parses that single reply
two ways: plain json.loads vs BAML's parser (b.parse, no model call). Same
prompt, same reply — the only difference is the parser. Powers the proof panel
and mirrors evals/experiment_sap.py.
"""

from __future__ import annotations

import json
import time
import urllib.request

from baml_client import b


async def baml_prompt_request(text: str):
    """The exact URL + payload BAML would send for this input."""
    req = await b.request.ExtractPII(text)
    payload = req.body.json
    payload = payload() if callable(payload) else payload
    return req.url, payload


def _post(url: str, payload: dict) -> str:
    data = json.dumps(payload).encode()
    r = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=120) as resp:
        return json.loads(resp.read())["choices"][0]["message"]["content"]


def run_and_parse(url: str, payload: dict) -> dict:
    """Blocking: call the model once, parse the reply naively AND with SAP."""
    t0 = time.time()
    reply = _post(url, payload)
    ms = int((time.time() - t0) * 1000)

    try:
        json.loads(reply)
        naive_ok, naive_error = True, None
    except Exception as e:
        naive_ok, naive_error = False, f"{type(e).__name__}: {e}"

    try:
        parsed = b.parse.ExtractPII(reply)
        items = [{"type": str(getattr(it.type, "value", it.type)),
                  "value": getattr(it.value, "value", it.value)} for it in parsed.items]
        sap_ok, sap_error = True, None
    except Exception as e:
        items, sap_ok, sap_error = [], False, f"{type(e).__name__}: {e}"

    return {
        "reply": reply,
        "naive_ok": naive_ok,
        "naive_error": naive_error,
        "sap_ok": sap_ok,
        "sap_error": sap_error,
        "items": items,
        "ms": ms,
    }

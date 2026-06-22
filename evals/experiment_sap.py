"""Experiment: isolate BAML's native parsing (Schema-Aligned Parsing).

Fair test — remove every advantage EXCEPT the parser:
  1. Pull the EXACT prompt BAML sends      (b.request.ExtractPII)  -> same prompt
  2. Send it to the model ONCE             (raw urllib call)       -> same reply
  3. Parse that one reply two ways:
       a. json.loads(reply)                (naive, no BAML)
       b. b.parse.ExtractPII(reply)        (BAML's SAP, no model call)

Same prompt, same model reply. The ONLY difference is the parser. Whatever gap
remains is purely BAML's native parsing.

Run: python -m evals.experiment_sap   (Ollama must be up; BAML_LOG=off to quiet it)
"""

from __future__ import annotations

import asyncio
import json
import urllib.request

from baml_client import b

INPUTS = [
    "Call Dr. Alan Turing at alan@bletchley.uk or +44 20 7946 0958.",
    "Patient Maria Garcia, SSN 123-45-6789, seen 03/14/2025. Email maria.g@clinic.org.",
    "Hi, I'm John Doe. Email john.doe@email.com, phone 555-123-4567.",
]


async def baml_request(doc: str):
    """The exact HTTP request BAML would send for this input."""
    req = await b.request.ExtractPII(doc)
    payload = req.body.json
    payload = payload() if callable(payload) else payload
    return req.url, payload


def call_model(url: str, payload: dict) -> str:
    data = json.dumps(payload).encode()
    r = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=120) as resp:
        return json.loads(resp.read())["choices"][0]["message"]["content"]


def naive_parse(reply: str):
    try:
        json.loads(reply)
        return True, None
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def sap_parse(reply: str):
    try:
        parsed = b.parse.ExtractPII(reply)
        items = [(str(getattr(it.type, "value", it.type)),
                  getattr(it.value, "value", it.value)) for it in parsed.items]
        return True, items, None
    except Exception as e:
        return False, [], f"{type(e).__name__}: {e}"


async def main():
    print("\n  EXPERIMENT: same prompt, same reply, two parsers\n  " + "=" * 58)
    naive_wins = sap_wins = 0
    for doc in INPUTS:
        url, payload = await baml_request(doc)
        reply = call_model(url, payload)
        n_ok, n_err = naive_parse(reply)
        s_ok, s_items, s_err = sap_parse(reply)
        naive_wins += n_ok
        sap_wins += s_ok

        has_fence = "```" in reply
        print(f"\n  INPUT: {doc[:60]}")
        print(f"  reply starts: {reply[:70]!r}{' …(has ``` fences)' if has_fence else ''}")
        print(f"    json.loads(reply)      -> {'✓ OK' if n_ok else '✗ FAILED  ' + (n_err or '')}")
        print(f"    b.parse.ExtractPII()   -> {'✓ OK (' + str(len(s_items)) + ' items)' if s_ok else '✗ FAILED  ' + (s_err or '')}")
        for t, v in s_items:
            print(f"        {t:14} {v}")

    print("\n  " + "=" * 58)
    print(f"  SAME reply parsed by each: naive succeeded {naive_wins}/{len(INPUTS)} · "
          f"BAML SAP succeeded {sap_wins}/{len(INPUTS)}")
    print("  (identical prompt + identical reply — the gap is purely the parser)\n")


if __name__ == "__main__":
    asyncio.run(main())

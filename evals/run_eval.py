"""Eval harness — prove the pipeline with numbers, not vibes.

Loads labeled docs from dataset.jsonl and scores a detector backend on:

  recall    = of all the PII present, what fraction did we catch?
  precision = of the things we flagged, what fraction were actually PII?
              (low precision == over-redaction)

Matching is fuzzy: a labeled value counts as caught if it overlaps (substring
either way, case-insensitive) with any detected value. That tolerates the LLM
returning "John Doe" vs the label "John Doe," with punctuation.

Usage:
  python -m evals.run_eval                 # regex baseline
  SIEVE_BACKEND=baml python -m evals.run_eval --backend baml   # local LLM
  python -m evals.run_eval --backend baml --label cloud-llm    # after swapping client
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from app.detect import detect

DATASET = Path(__file__).resolve().parent / "dataset.jsonl"


def _overlap(a: str, b: str) -> bool:
    a, b = a.lower().strip(), b.lower().strip()
    return bool(a) and bool(b) and (a in b or b in a)


def _score_doc(expected: list[str], found: list[str]) -> tuple[int, int, int]:
    tp = sum(1 for e in expected if any(_overlap(e, f) for f in found))
    fn = len(expected) - tp
    fp = sum(1 for f in found if not any(_overlap(e, f) for e in expected))
    return tp, fp, fn


async def run(backend: str, label: str | None) -> None:
    rows = [json.loads(line) for line in DATASET.read_text().splitlines() if line.strip()]
    TP = FP = FN = 0
    print(f"\n  Sieve eval · backend={backend} · {len(rows)} docs\n  " + "-" * 46)
    for row in rows:
        extraction = await detect(row["text"], prefer=backend)
        found = [it.value for it in extraction.items]
        tp, fp, fn = _score_doc(row["pii"], found)
        TP, FP, FN = TP + tp, FP + fp, FN + fn
        if fn or fp:
            print(f"  · missed={fn} over={fp:<2}  {row['text'][:54]}…")

    recall = TP / (TP + FN) if (TP + FN) else 1.0
    precision = TP / (TP + FP) if (TP + FP) else 1.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    name = label or extraction.backend
    print("  " + "-" * 46)
    print(f"  SCORECARD [{name}]")
    print(f"    recall    {recall:6.1%}   (caught {TP}/{TP + FN} PII items)")
    print(f"    precision {precision:6.1%}   (over-redacted {FP})")
    print(f"    f1        {f1:6.1%}\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="regex", choices=["regex", "baml"])
    ap.add_argument("--label", default=None, help="Display name, e.g. local-llm or cloud-llm")
    args = ap.parse_args()
    asyncio.run(run(args.backend, args.label))

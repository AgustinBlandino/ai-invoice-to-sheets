"""Run the real Claude extractor on the sample invoices and compare with samples/expected/.

Costs a few cents per run. Usage:
    python scripts/check_accuracy.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from invoice_ai.config import Settings
from invoice_ai.extractor import ClaudeExtractor

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ["vendor_name", "invoice_number", "invoice_date", "due_date", "currency",
          "subtotal", "tax_amount", "total"]


def same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 0.01
    return str(a).strip().lower() == str(b).strip().lower()


def main() -> int:
    s = Settings.from_env()
    extractor = ClaudeExtractor(s.claude_model, s.claude_effort)
    checked = wrong = 0
    for pdf in sorted((ROOT / "samples" / "invoices").glob("*.pdf")):
        expected = json.loads((ROOT / "samples" / "expected" / f"{pdf.stem}.json").read_text())
        got = extractor.extract(pdf.read_bytes(), pdf.name).model_dump()
        misses = [f"{f}: expected {expected[f]!r}, got {got[f]!r}" for f in FIELDS if not same(expected[f], got[f])]
        if len(got["line_items"]) != len(expected["line_items"]):
            misses.append(f"line_items: expected {len(expected['line_items'])}, got {len(got['line_items'])}")
        checked += len(FIELDS) + 1
        wrong += len(misses)
        print(f"{'PASS' if not misses else 'DIFF'}  {pdf.name}")
        for m in misses:
            print(f"      {m}")
    print(f"\n{checked - wrong}/{checked} fields match.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())

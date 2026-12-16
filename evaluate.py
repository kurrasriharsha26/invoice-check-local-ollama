"""Run the REAL Gemini reading over every sample and score it against truth.json.
Usage:  GEMINI_API_KEY=... python evaluate.py        (writes evaluation_results.md)
"""
import hashlib
import json
import os
import sys
import time
from datetime import date
from pathlib import Path

from invoice_app import checks, extract, register

SAMPLES = Path(__file__).parent / "samples"
TODAY = date(2026, 12, 16)  # fixed so results do not change with the calendar


def same(field, got, want):
    if field in ("subtotal", "vat_amount", "total"):
        return checks.money(got) == checks.money(want)
    if field in ("invoice_date", "due_date"):
        return checks.parse_date(got)[0] == checks.parse_date(want)[0]
    norm = lambda v: "".join(str(v or "").split()).lower()
    return norm(got) == norm(want)


def compare(invoice, truth):
    wrong = []
    for field in ("document_type", "vendor_name", "invoice_number", "invoice_date", "due_date", "po_number",
                  "currency", "subtotal", "vat_amount", "total", "sort_code", "account_number"):
        got = getattr(invoice, field)
        if not same(field, got, truth[field]):
            wrong.append(f"{field}: read {got!r}, should be {truth[field]!r}")
    got_lines = [checks.money(l.amount) for l in invoice.line_items]
    want_lines = [checks.money(l["amount"]) for l in truth["line_items"]]
    if got_lines != want_lines:
        wrong.append(f"line amounts: read {got_lines}, should be {want_lines}")
    return wrong


def main(read, pause=0):
    truth = json.loads((SAMPLES / "truth.json").read_text())
    db = register.connect(":memory:")
    out = ["# Evaluation results", "", f"Model: `{extract.MODEL}`. Run on {date.today()}.", "",
           "| File | Fields wrong | Result | Expected | Flags |", "|---|---|---|---|---|"]
    details, failures = [], 0
    for name, want in sorted(truth.items()):
        data = (SAMPLES / name).read_bytes()
        try:
            invoice = read(name, data)
        except Exception as exc:
            failures += 1
            out.append(f"| {name} | n/a | FAILED: {type(exc).__name__} | {want['expected_result']} | |")
            continue
        text, digest = extract.pdf_text(data), hashlib.sha256(data).hexdigest()
        flags = checks.run_checks(invoice, text, register.history(db), digest, TODAY)
        result = checks.verdict(flags)
        wrong = compare(invoice, want)
        failures += bool(wrong) or result != want["expected_result"]
        out.append(f"| {name} | {len(wrong)} | {result} | {want['expected_result']} | "
                   f"{', '.join(sorted({f.code for f in flags}))} |")
        details += [f"- **{name}** {w}" for w in wrong]
        if name.startswith("01") and result == "OK":
            register.approve(db, invoice, invoice, text, digest, "evaluator", today=TODAY)
        time.sleep(pause)
    out += ["", "## Reading errors", ""] + (details or ["None on the fields that could be read."])
    out += ["", f"Files with any problem: {failures} of {len(truth)}"]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    key = os.environ.get("GEMINI_API_KEY") or sys.exit("Set GEMINI_API_KEY first.")
    report = main(lambda name, data: extract.extract(name, data, key), pause=13)  # free-tier rate limits
    Path("evaluation_results.md").write_text(report)
    print(report)

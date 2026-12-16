"""Runs the checks as if the AI had read every sample perfectly (no API needed).
It tests the rules only, NOT the AI's reading."""
import json

import evaluate
from invoice_app import extract

truth = json.loads((evaluate.SAMPLES / "truth.json").read_text())


def perfect_read(name, data):
    return extract.Invoice(**{k: v for k, v in truth[name].items() if k != "expected_result"})


print(evaluate.main(perfect_read).replace("# Evaluation results", "# Rules-only results (NOT an AI test)"))

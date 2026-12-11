"""Score the matching engine on the public closegate benchmark (after import_closegate.py).

Run:  python scripts/evaluate_closegate.py   -> prints results, writes docs/results/closegate_eval.json

Two keys are scored:
* answer_key.csv          - the benchmark's own labelled test cases (de-duplicated)
* answer_key_derived.csv  - every GL entry, labelled from the data by reference / batch prefix
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from recon_assistant.reconciliation.repository import Repository  # noqa: E402
from recon_assistant.reconciliation.service import ReconciliationService  # noqa: E402

DATA = ROOT / "data" / "closegate"
AS_OF = date(2025, 4, 30)
TOLERANCE = 5.0          # spec: "$5.00 or 0.1%, whichever is greater" - absolute part only


def engine_answer(result, pid: str) -> tuple[str, str]:
    rule = result.payment_rule.get(pid, "")
    amb = result.ambiguity_for_payment(pid)
    if amb:
        groups = ["+".join(g) for g in amb.options]
        return rule, "|".join(groups)
    invs = sorted({a.invoice_id for a in result.allocations if a.payment_id == pid})
    return rule, "+".join(invs)


def score(result, key_file: Path) -> dict:
    rows = list(csv.DictReader(key_file.open(encoding="utf-8")))
    outcomes, mismatches = Counter(), []
    for r in rows:
        rule, invs = engine_answer(result, r["payment_id"])
        ok_rule = rule == r["expected_rule"]
        ok_inv = invs == r["expected_invoices"]
        outcomes[(r["expected_rule"], ok_rule and ok_inv)] += 1
        if not (ok_rule and ok_inv):
            mismatches.append({"payment": r["payment_id"], "source": r["source_gl_entry"],
                               "expected": f"{r['expected_rule']} {r['expected_invoices']}",
                               "engine": f"{rule} {invs}", "notes": r["notes"]})
    correct = sum(v for (_, ok), v in outcomes.items() if ok)
    per_rule = {}
    for (rule, ok), v in outcomes.items():
        per_rule.setdefault(rule, {"correct": 0, "total": 0})
        per_rule[rule]["total"] += v
        per_rule[rule]["correct"] += v if ok else 0
    return {"n": len(rows), "correct": correct, "accuracy": round(correct / len(rows), 4),
            "per_rule": per_rule, "mismatches": mismatches}


def main() -> None:
    svc = ReconciliationService(Repository(DATA), tolerance=TOLERANCE)
    result = svc.run(AS_OF)
    report = {"as_of": AS_OF.isoformat(), "tolerance": TOLERANCE,
              "labelled": score(result, DATA / "answer_key.csv"),
              "derived": score(result, DATA / "answer_key_derived.csv"),
              "engine_rule_counts": dict(Counter(result.payment_rule.values()))}
    out = ROOT / "docs" / "results" / "closegate_eval.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name in ("labelled", "derived"):
        r = report[name]
        print(f"{name:9}: {r['correct']}/{r['n']} correct ({r['accuracy']:.1%})  {r['per_rule']}")
        for m in r["mismatches"]:
            print(f"   mismatch {m['payment']} ({m['source']}): expected {m['expected']!r}, engine {m['engine']!r}")
    print("engine rules:", report["engine_rule_counts"])
    print(f"-> {out}")


if __name__ == "__main__":
    main()

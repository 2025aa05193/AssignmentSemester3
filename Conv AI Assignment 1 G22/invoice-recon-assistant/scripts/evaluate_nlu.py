"""Evaluate the NLU module on held-out data (objectives O1 and O2).

Run:  python scripts/evaluate_nlu.py      -> prints metrics, writes docs/results/nlu_eval.json
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sklearn.metrics import accuracy_score, classification_report, f1_score  # noqa: E402

from recon_assistant.config import get_settings  # noqa: E402
from recon_assistant.nlu.pipeline import NLUPipeline  # noqa: E402
from recon_assistant.reconciliation.repository import Repository  # noqa: E402


def main() -> None:
    settings = get_settings()
    nlu = NLUPipeline.from_settings(Repository(settings.data_dir), settings)

    # ---- intents -------------------------------------------------------------
    rows = list(csv.DictReader((settings.nlu_dir / "test.csv").open(encoding="utf-8")))
    gold = [r["intent"] for r in rows]
    parsed = [nlu.parse(r["text"]) for r in rows]
    pred = [p.intent for p in parsed]
    low_conf = [p.source == "ml_low_confidence" for p in parsed]
    # As acted on: the dialogue manager does not act on a low-confidence prediction; it answers
    # "Sorry, I didn't understand". That is only right when the gold label is out_of_scope.
    eff = ["out_of_scope" if lc else p for p, lc in zip(pred, low_conf)]
    errors = [{"text": r["text"], "gold": g, "pred": p.intent, "confidence": round(p.confidence, 3),
               "source": p.source} for r, g, p in zip(rows, gold, parsed) if g != p.intent]

    # ---- entities ---------------------------------------------------------------
    ent_rows = list(csv.DictReader((settings.nlu_dir / "entity_test.csv").open(encoding="utf-8")))
    counts = Counter()
    ent_errors = []
    for r in ent_rows:
        ents = nlu.parse(r["text"]).entities
        got = {"invoice_id": ents.first("invoice_ids"), "payment_id": ents.first("payment_ids"),
               "vendor": ents.first("vendors"), "date": ents.first("dates")}
        got["date"] = got["date"].isoformat() if got["date"] else None
        for slot, value in got.items():
            exp = r[slot] or None
            if value is not None:
                counts[f"{slot}_predicted"] += 1
                counts[f"{slot}_correct"] += value == exp
            if exp is not None:
                counts[f"{slot}_gold"] += 1
                counts[f"{slot}_found"] += value == exp
            if value != exp:
                ent_errors.append({"text": r["text"], "slot": slot, "expected": exp, "got": value})
    slots = ["invoice_id", "payment_id", "vendor", "date"]
    ent_metrics = {s: {"precision": round(counts[f"{s}_correct"] / max(counts[f"{s}_predicted"], 1), 3),
                       "recall": round(counts[f"{s}_found"] / max(counts[f"{s}_gold"], 1), 3),
                       "support": counts[f"{s}_gold"]} for s in slots}
    micro_p = sum(counts[f"{s}_correct"] for s in slots) / max(sum(counts[f"{s}_predicted"] for s in slots), 1)
    micro_r = sum(counts[f"{s}_found"] for s in slots) / max(sum(counts[f"{s}_gold"] for s in slots), 1)

    report = {
        "intent": {"n": len(rows), "accuracy": round(accuracy_score(gold, pred), 4),
                   "macro_f1": round(f1_score(gold, pred, average="macro"), 4),
                   "accuracy_as_acted_on": round(accuracy_score(gold, eff), 4),
                   "low_confidence_rate": round(sum(low_conf) / len(rows), 4),
                   "per_intent": classification_report(gold, pred, output_dict=True, zero_division=0),
                   "errors": errors},
        "entities": {"n": len(ent_rows), "per_slot": ent_metrics, "micro_precision": round(micro_p, 4),
                     "micro_recall": round(micro_r, 4), "errors": ent_errors},
    }
    out = ROOT / "docs" / "results" / "nlu_eval.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

    i = report["intent"]
    print(f"Intent  : n={i['n']} accuracy={i['accuracy']:.3f} macro-F1={i['macro_f1']:.3f} "
          f"as-acted-on={i['accuracy_as_acted_on']:.3f} low-conf={i['low_confidence_rate']:.3f}")
    for e in errors:
        print(f"  miss: {e['gold']:>20} -> {e['pred']:<20} ({e['confidence']}, {e['source']}) {e['text']!r}")
    print(f"Entities: n={len(ent_rows)} micro-precision={micro_p:.3f} micro-recall={micro_r:.3f}")
    for s, m in ent_metrics.items():
        print(f"  {s:<11} P={m['precision']:.3f} R={m['recall']:.3f} support={m['support']}")
    for e in ent_errors:
        print(f"  miss: {e}")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()

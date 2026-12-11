"""Convert the public closegate reconciliation benchmark into the assistant's CSV format.

Source  : neullabs/closegate-recon-bench on Hugging Face (Apache-2.0, fully synthetic),
          https://huggingface.co/datasets/neullabs/closegate-recon-bench  - folder seed/
Input   : a folder with gl_entries.json, sl_entries.json, test_cases.json, matching_spec.json
Output  : data/closegate/{vendors,invoices,payments,answer_key,answer_key_derived,id_map}.csv
          plus a NOTICE.md with attribution and the mapping rules.

Run:  python scripts/import_closegate.py            (uses the copy in data/closegate/source/)
      python scripts/import_closegate.py --src path/to/closegate/seed
Then: RECON_DATA_DIR=data/closegate RECON_TODAY=2025-04-30 RECON_AMOUNT_TOLERANCE=5 streamlit run app.py

Mapping (the benchmark reconciles a general ledger against a sub-ledger, so we map it to
our invoice/payment model):
* sub-ledger (SL) entry   -> invoice  INV-1001...   (what the books expect)
* general-ledger (GL) entry -> payment PAY-5001...  (what actually moved)
* vendor = counterparty + currency, e.g. "Bank A (USD)"; one currency per vendor, so totals
  never add USD to EUR
* GL reference: when an SL entry shares the GL entry's reference, the SL entry's new
  invoice number is put in front, e.g. "INV-1001 REF-20001"; otherwise the original
  reference is kept (so batch settlements and exceptions must be found by amount)
* due date = SL date + 30 days (the benchmark has no due dates)
* the tolerance in the spec is "$5.00 or 0.1%"; we run with an absolute tolerance of 5.00
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import OrderedDict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "closegate"

# Benchmark labels -> rule names used by our matcher
RULE_MAP = {"exact_match": "reference", "fuzzy_match": "reference_fuzzy",
            "multi_to_one": "combined_needs_confirmation", "exception": "unmatched"}


def short_name(counterparty: str) -> list[str]:
    """Aliases the fuzzy vendor matcher can use. Single letters ('A') are dropped because
    the tokenizer ignores 1-character words."""
    words = [w for w in re.findall(r"[A-Za-z]+", counterparty.lower()) if len(w) > 1]
    aliases = {" ".join(words)}
    if len(words) > 1:
        aliases.add(words[0] if words[0] not in {"vendor", "customer", "internal", "payments"} else " ".join(words))
        aliases.add(words[-1] if words[-1] not in {"bank", "payment", "transfer"} else " ".join(words))
    return sorted(aliases)


def day(ts: str) -> date:
    return date.fromisoformat(ts[:10])


def write(path: Path, header: list[str], rows: list) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(OUT / "source"), help="folder holding the closegate seed JSON files")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    src, out = Path(args.src), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    gl = json.loads((src / "gl_entries.json").read_text(encoding="utf-8"))
    sl = json.loads((src / "sl_entries.json").read_text(encoding="utf-8"))
    cases = json.loads((src / "test_cases.json").read_text(encoding="utf-8"))

    # ---- vendors: counterparty x currency --------------------------------------------
    vendors: "OrderedDict[tuple[str, str], str]" = OrderedDict()
    for e in sorted(sl + gl, key=lambda e: (e["counterparty"], e["currency"])):
        key = (e["counterparty"], e["currency"])
        if key not in vendors:
            vendors[key] = f"V{len(vendors) + 1:03d}"
    multi_ccy = {cp for cp, _ in vendors if sum(1 for c, _ in vendors if c == cp) > 1}
    vendor_rows = []
    for (cp, ccy), vid in vendors.items():
        name = f"{cp} ({ccy})" if cp in multi_ccy else cp
        aliases = set()
        for a in short_name(cp):
            # A counterparty traded in two currencies keeps its plain alias on both vendors,
            # so "Bank A" is asked about ("USD or EUR?"), and gets a currency-specific one too.
            aliases.add(a)
            aliases.add(f"{a} {ccy.lower()}")
        vendor_rows.append((vid, name, "|".join(sorted(aliases))))

    # ---- invoices from the sub-ledger --------------------------------------------------
    sl_sorted = sorted(sl, key=lambda e: (e["timestamp"], e["entry_id"]))
    inv_id = {e["entry_id"]: f"INV-{1001 + i}" for i, e in enumerate(sl_sorted)}
    ref_to_inv = {e["reference"]: inv_id[e["entry_id"]] for e in sl_sorted}
    invoice_rows = []
    for e in sl_sorted:
        d0 = day(e["timestamp"])
        desc = f"{e['account_code']} {e['account_name']} | {e['reference']} | {e['entry_id']}"
        invoice_rows.append((inv_id[e["entry_id"]], vendors[(e["counterparty"], e["currency"])], d0.isoformat(),
                             (d0 + timedelta(days=30)).isoformat(), f"{e['amount']:.2f}", e["currency"], desc))

    # ---- payments from the general ledger ------------------------------------------------
    gl_sorted = sorted(gl, key=lambda e: (e["timestamp"], e["entry_id"]))
    pay_id = {e["entry_id"]: f"PAY-{5001 + i}" for i, e in enumerate(gl_sorted)}
    payment_rows = []
    for e in gl_sorted:
        ref = e["reference"]
        if ref in ref_to_inv:
            ref = f"{ref_to_inv[ref]} {ref}"
        payment_rows.append((pay_id[e["entry_id"]], vendors[(e["counterparty"], e["currency"])],
                             day(e["timestamp"]).isoformat(), f"{e['amount']:.2f}", e["currency"], ref,
                             f"GL {e['account_code']}"))

    # ---- answer keys -----------------------------------------------------------------------
    # 1) the benchmark's own labelled test cases (de-duplicated), mapped to our ids and rules
    seen, given = set(), []
    for c in cases:
        key = c["gl_entry_id"]
        if key in seen:
            continue
        seen.add(key)
        sls = c.get("expected_sl_entry_ids") or ([c["expected_sl_entry_id"]] if c.get("expected_sl_entry_id") else [])
        given.append((pay_id[key], "+".join(inv_id[s] for s in sls), RULE_MAP[c["expected_match_type"]],
                      key, c.get("notes", "")))
    # 2) a full key derived from the data itself: same reference -> match (exact or fuzzy by
    #    amount), batch GL whose SL parts share its reference prefix -> combined, else exception.
    sl_by_ref = {e["reference"]: e for e in sl}
    derived = []
    for e in gl_sorted:
        ref = e["reference"]
        if ref in sl_by_ref:
            diff = abs(e["amount"] - sl_by_ref[ref]["amount"])
            rule = "reference" if diff < 0.005 else "reference_fuzzy"
            derived.append((pay_id[e["entry_id"]], inv_id[sl_by_ref[ref]["entry_id"]], rule, e["entry_id"],
                            f"amount difference {diff:.2f}"))
            continue
        parts = sorted((s for s in sl if s["reference"].startswith(ref + "-")), key=lambda s: s["entry_id"])
        if parts:
            total = sum(p["amount"] for p in parts)
            derived.append((pay_id[e["entry_id"]], "+".join(inv_id[p["entry_id"]] for p in parts),
                            "combined_needs_confirmation", e["entry_id"],
                            f"{len(parts)} parts sum to {total:.2f} vs GL {e['amount']:.2f}"))
            continue
        derived.append((pay_id[e["entry_id"]], "", "unmatched", e["entry_id"], "no sub-ledger entry"))

    write(out / "vendors.csv", ["vendor_id", "name", "aliases"], vendor_rows)
    write(out / "invoices.csv", ["invoice_id", "vendor_id", "invoice_date", "due_date", "amount", "currency",
                                 "description"], invoice_rows)
    write(out / "payments.csv", ["payment_id", "vendor_id", "payment_date", "amount", "currency", "reference",
                                 "method"], payment_rows)
    write(out / "answer_key.csv", ["payment_id", "expected_invoices", "expected_rule", "source_gl_entry", "notes"],
          given)
    write(out / "answer_key_derived.csv", ["payment_id", "expected_invoices", "expected_rule", "source_gl_entry",
                                           "notes"], derived)
    write(out / "id_map.csv", ["our_id", "source_entry_id", "ledger"],
          [(inv_id[k], k, "SL") for k in inv_id] + [(pay_id[k], k, "GL") for k in pay_id])
    (out / "NOTICE.md").write_text(
        "# Closegate data\n\nConverted from the closegate Reconciliation & Policy-Gate Benchmark, "
        "`seed/` folder (neullabs/closegate-recon-bench on Hugging Face), licensed Apache-2.0. "
        "The source states that all data is synthetic. Converted by `scripts/import_closegate.py`; "
        "see that file for the mapping rules. The original files are kept unchanged in `source/`.\n\n"
        "Licence: Apache License 2.0, https://www.apache.org/licenses/LICENSE-2.0 . "
        "Changes made: converted to CSV, re-numbered (see id_map.csv), invoice numbers added in front of "
        "matching GL references, due dates added (SL date + 30 days).\n\nRun the assistant on it:\n\n"
        "```bash\nRECON_DATA_DIR=data/closegate RECON_TODAY=2025-04-30 RECON_AMOUNT_TOLERANCE=5 "
        "streamlit run app.py\n```\n", encoding="utf-8")
    print(f"{len(vendor_rows)} vendors, {len(invoice_rows)} invoices, {len(payment_rows)} payments, "
          f"{len(given)} labelled cases, {len(derived)} derived cases -> {out}")


if __name__ == "__main__":
    main()

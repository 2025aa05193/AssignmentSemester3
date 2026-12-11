"""Generate the synthetic accounts-payable dataset used by the assistant.

The data is deliberately hand-designed (not random) so that every reconciliation
situation the assistant must handle appears at least once, and so that an exact
answer key can be shipped for testing:

* exact reference match                 (reference contains the invoice id)
* reference written without a hyphen    ("INV1011")
* amount + vendor match                 (no invoice id in the reference)
* part payment                          (reference matches, amount is lower)
* rounding difference within tolerance  (9,999.50 paid for 10,000.00)
* ambiguous match                       (two open invoices with the same amount)
* combined payment                      (one payment settles two invoices)
* duplicate payment / overpayment       (same invoice paid twice)
* unexplained payment                   (no candidate invoice at all)
* open, overdue and not-yet-due invoices

Run:  python scripts/generate_data.py      (writes into ./data)
All names are fictional. No real vendors, people or bank details are used.
"""
from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1] / "data"

VENDORS = [
    # vendor_id, name, aliases (pipe separated)
    ("V001", "Acme Supplies Pvt Ltd", "acme|acme supplies"),
    ("V002", "Globex Logistics", "globex|globex logistics"),
    ("V003", "Initech Software Services", "initech|initech software"),
    ("V004", "Initrode Office Furniture", "initrode|initrode office"),
    ("V005", "Umbrella Facility Management", "umbrella|umbrella facility"),
    ("V006", "Stark Packaging Co", "stark|stark packaging"),
]

D = date.fromisoformat

# invoice_id, vendor_id, invoice_date, amount, description
INVOICES = [
    ("INV-1001", "V001", "2026-08-05", 50000.00, "Office stationery Q3"),
    ("INV-1002", "V001", "2026-09-02", 32500.00, "Printer cartridges"),
    ("INV-1003", "V001", "2026-09-20", 18000.00, "Pantry supplies"),
    ("INV-1004", "V001", "2026-10-01", 12400.00, "Courier envelopes"),
    ("INV-1005", "V001", "2026-11-10", 27000.00, "Office stationery Q4"),
    ("INV-1006", "V002", "2026-09-08", 15000.00, "Freight Mumbai-Pune"),
    ("INV-1007", "V002", "2026-09-15", 15000.00, "Freight Pune-Nashik"),
    ("INV-1008", "V002", "2026-09-18", 40000.00, "Warehousing September"),
    ("INV-1009", "V002", "2026-09-25", 22000.00, "Last-mile delivery September"),
    ("INV-1010", "V002", "2026-11-12", 9500.00, "Freight Pune-Goa"),
    ("INV-1011", "V003", "2026-08-12", 75000.00, "ERP licence renewal"),
    ("INV-1012", "V003", "2026-09-12", 48000.00, "Support retainer Sep"),
    ("INV-1013", "V003", "2026-10-03", 20000.00, "Report customisation"),
    ("INV-1014", "V003", "2026-10-18", 5600.00, "Training session"),
    ("INV-1015", "V004", "2026-09-05", 64000.00, "Ergonomic chairs"),
    ("INV-1016", "V004", "2026-09-28", 31000.00, "Meeting room table"),
    ("INV-1017", "V004", "2026-11-14", 14250.00, "Filing cabinets"),
    ("INV-1018", "V005", "2026-09-30", 11800.00, "Housekeeping October"),
    ("INV-1019", "V005", "2026-10-30", 11800.00, "Housekeeping November"),
    ("INV-1020", "V005", "2026-11-05", 7200.00, "Pest control"),
    ("INV-1021", "V005", "2026-08-20", 16500.00, "Deep cleaning"),
    ("INV-1022", "V006", "2026-08-08", 26000.00, "Corrugated boxes"),
    ("INV-1023", "V006", "2026-08-28", 10000.00, "Bubble wrap"),
    ("INV-1024", "V006", "2026-09-10", 8750.00, "Packing tape"),
    ("INV-1025", "V006", "2026-09-22", 19300.00, "Pallets"),
    ("INV-1026", "V006", "2026-10-06", 6400.00, "Labels"),
    ("INV-1027", "V006", "2026-10-20", 21000.00, "Custom printed boxes"),
    ("INV-1028", "V006", "2026-11-02", 4500.00, "Stretch film"),
    ("INV-1029", "V006", "2026-11-16", 13200.00, "Foam inserts"),
    ("INV-1030", "V006", "2026-11-25", 9900.00, "Corner protectors"),
]

# payment_id, vendor_id, payment_date, amount, reference, method
PAYMENTS = [
    ("PAY-5001", "V001", "2026-09-01", 50000.00, "INV-1001 stationery", "NEFT"),
    ("PAY-5002", "V001", "2026-10-01", 32500.00, "Acme cartridges Sep", "NEFT"),
    ("PAY-5003", "V001", "2026-10-15", 10000.00, "INV-1003 part payment", "IMPS"),
    ("PAY-5004", "V002", "2026-10-10", 15000.00, "Globex freight", "NEFT"),
    ("PAY-5005", "V002", "2026-10-22", 62000.00, "Globex Sep invoices", "RTGS"),
    ("PAY-5006", "V003", "2026-09-10", 75000.00, "INV1011 licence", "RTGS"),
    ("PAY-5007", "V003", "2026-10-10", 48000.00, "inv 1012 retainer", "NEFT"),
    ("PAY-5008", "V003", "2026-11-12", 5600.00, "Initech training", "UPI"),
    ("PAY-5009", "V004", "2026-10-25", 31000.00, "INV-1016", "NEFT"),
    ("PAY-5010", "V004", "2026-11-03", 8000.00, "Advance - new order", "NEFT"),
    ("PAY-5011", "V005", "2026-10-28", 11800.00, "Housekeeping", "NEFT"),
    ("PAY-5012", "V005", "2026-11-27", 11800.00, "Housekeeping", "NEFT"),
    ("PAY-5013", "V005", "2026-09-15", 16500.00, "INV-1021 deep clean", "IMPS"),
    ("PAY-5014", "V006", "2026-09-05", 26000.00, "INV-1022", "NEFT"),
    ("PAY-5015", "V006", "2026-09-25", 9999.50, "Stark bubble wrap", "NEFT"),
    ("PAY-5016", "V006", "2026-10-05", 8750.00, "INV-1024 tape", "NEFT"),
    ("PAY-5017", "V006", "2026-10-09", 8750.00, "INV-1024", "NEFT"),
    ("PAY-5018", "V006", "2026-11-04", 6400.00, "INV-1026 labels", "UPI"),
    ("PAY-5019", "V006", "2026-11-20", 21000.00, "INV-1027", "NEFT"),
    ("PAY-5020", "V006", "2026-12-04", 4500.00, "INV-1028", "NEFT"),
]

# Ground truth used by tests: what the engine must conclude with NO user input
# (as of 2026-11-30). "ambiguous" rows must be routed to the user, not guessed.
ANSWER_KEY = [
    ("PAY-5001", "INV-1001", "reference"),
    ("PAY-5002", "INV-1002", "amount_vendor"),
    ("PAY-5003", "INV-1003", "reference_partial"),
    ("PAY-5004", "INV-1006|INV-1007", "ambiguous"),
    ("PAY-5005", "INV-1008+INV-1009", "combined_needs_confirmation"),
    ("PAY-5006", "INV-1011", "reference"),
    ("PAY-5007", "INV-1012", "reference"),
    ("PAY-5008", "INV-1014", "amount_vendor"),
    ("PAY-5009", "INV-1016", "reference"),
    ("PAY-5010", "", "unmatched"),
    ("PAY-5011", "INV-1018", "amount_vendor"),
    ("PAY-5012", "INV-1019", "amount_vendor"),
    ("PAY-5013", "INV-1021", "reference"),
    ("PAY-5014", "INV-1022", "reference"),
    ("PAY-5015", "INV-1023", "amount_vendor"),
    ("PAY-5016", "INV-1024", "reference"),
    ("PAY-5017", "INV-1024", "duplicate_payment"),
    ("PAY-5018", "INV-1026", "reference"),
    ("PAY-5019", "INV-1027", "reference"),
    ("PAY-5020", "", "after_as_of_date"),
]

PAYMENT_TERMS_DAYS = 30


def write_csv(path: Path, header: list[str], rows: list[tuple]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)


def main() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    write_csv(DATA_DIR / "vendors.csv", ["vendor_id", "name", "aliases"], VENDORS)
    inv_rows = []
    for inv_id, vid, inv_date, amount, desc in INVOICES:
        due = D(inv_date) + timedelta(days=PAYMENT_TERMS_DAYS)
        inv_rows.append((inv_id, vid, inv_date, due.isoformat(), f"{amount:.2f}", "INR", desc))
    write_csv(DATA_DIR / "invoices.csv",
              ["invoice_id", "vendor_id", "invoice_date", "due_date", "amount", "currency", "description"],
              inv_rows)
    pay_rows = [(p, v, d, f"{a:.2f}", "INR", ref, m) for p, v, d, a, ref, m in PAYMENTS]
    write_csv(DATA_DIR / "payments.csv",
              ["payment_id", "vendor_id", "payment_date", "amount", "currency", "reference", "method"],
              pay_rows)
    write_csv(DATA_DIR / "answer_key.csv", ["payment_id", "expected_invoices", "expected_rule"], ANSWER_KEY)
    print(f"Wrote {len(VENDORS)} vendors, {len(INVOICES)} invoices, {len(PAYMENTS)} payments to {DATA_DIR}")


if __name__ == "__main__":
    main()

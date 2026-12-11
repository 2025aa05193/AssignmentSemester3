"""The five Phase I use cases, run end to end through Assistant.handle().

Each test mirrors one row of the use-case table in the report (UC1-UC5) and
checks its success criteria.
"""
from __future__ import annotations

from pathlib import Path


def test_uc1_invoice_status_with_missing_id(chat):
    """UC1: user asks about 'my invoice' -> assistant asks for the id -> gives status."""
    r1, r2 = chat("Is my invoice paid?", "inv 1003")
    assert r1.acts == ["ask_slot"]
    assert "INV-1003" in r2.text and "Overdue" in r2.text
    assert "₹8,000.00" in r2.text and "PAY-5003" in r2.text


def test_uc2_reconcile_vendor_and_carry_context(chat):
    """UC2: reconcile a vendor with no ambiguities, then ask a follow-up using context."""
    r1, r2 = chat("Reconcile Stark Packaging", "which ones are overdue?")
    assert r1.acts == ["reconcile_summary"]
    assert "PAY-5015 → INV-1023" in r1.text and "PAY-5017" in r1.text    # rounding match + duplicate flagged
    assert "Stark Packaging" in r2.text and "INV-1025" in r2.text


def test_uc3_resolve_ambiguous_matches(chat):
    """UC3: ambiguous payment -> user picks option -> combined payment confirmed -> balance updated."""
    r1, r2, r3, r4 = chat("Reconcile my invoices", "Globex", "the second one", "yes")
    assert r1.acts == ["ask_slot"]
    assert "ask_choose" in r2.acts and "INV-1006" in r2.text and "INV-1007" in r2.text
    assert "INV-1007 is now **paid**" in r3.text
    assert "Globex Logistics outstanding is now **₹24,500.00**" in r4.text


def test_uc4_outstanding_report_and_export(chat, bot):
    """UC4: all-vendor balance as of a date, follow-up for one vendor, CSV export."""
    r1, r2, r3 = chat("What do we owe in total as of 31 Oct 2026?", "and for Acme?", "export the report")
    assert "all vendors" in r1.text and "**Total:" in r1.text
    assert "Acme Supplies" in r2.text and "31 Oct 2026" in r2.text
    assert r3.export_path and Path(r3.export_path).exists()
    lines = Path(r3.export_path).read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("invoice_id") and len(lines) == 1 + 4   # Acme invoices issued by 31 Oct


def test_uc5_user_corrections(chat):
    """UC5: the user corrects the vendor, then the date, then an earlier match decision."""
    r1, r2, r3 = chat("How much do we owe Initech as of 31 Oct 2026?", "sorry, I meant Initrode",
                      "use 30 Nov 2026 instead")
    assert "Initech" in r1.text
    assert "Initech Software Services → **Initrode Office Furniture**" in r2.text
    assert "₹78,250.00" in r3.text

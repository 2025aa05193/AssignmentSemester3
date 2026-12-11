"""Reconciliation engine tests (Member 3)."""
from __future__ import annotations

import csv
from datetime import date

import pytest

from recon_assistant.config import ROOT_DIR
from recon_assistant.reconciliation.matcher import (AMBIGUOUS, COMBINED, DUPLICATE, UNMATCHED,
                                                    invoice_ids_in_reference)
from recon_assistant.reconciliation.service import ValidationError

AS_OF = date(2026, 11, 30)


def test_engine_matches_answer_key(service):
    """O3: every payment gets the rule and invoice(s) in the shipped answer key."""
    result = service.run(AS_OF)
    with (ROOT_DIR / "data" / "answer_key.csv").open(encoding="utf-8") as fh:
        key = list(csv.DictReader(fh))
    for row in key:
        pid, expected, rule = row["payment_id"], row["expected_invoices"], row["expected_rule"]
        if rule == "after_as_of_date":
            assert pid not in result.payment_rule
            continue
        assert result.payment_rule[pid] == rule, pid
        got = sorted({a.invoice_id for a in result.allocations if a.payment_id == pid})
        if rule == AMBIGUOUS:
            assert sorted(i for g in result.ambiguity_for_payment(pid).options for i in g) == expected.split("|")
        elif rule == COMBINED:
            assert list(result.ambiguity_for_payment(pid).options[0]) == expected.split("+")
        elif rule in (UNMATCHED, DUPLICATE):
            assert got == []
        else:
            assert got == [expected], pid


@pytest.mark.parametrize("ref,ids", [("INV-1001 stationery", ["INV-1001"]), ("INV1011 licence", ["INV-1011"]),
                                     ("inv 1012 retainer", ["INV-1012"]), ("Housekeeping", [])])
def test_reference_parsing(ref, ids):
    assert invoice_ids_in_reference(ref) == ids


def test_part_payment_and_tolerance(service):
    inv1003 = service.invoice_status("INV-1003", AS_OF)
    assert (inv1003.paid, inv1003.outstanding, inv1003.status) == (10000.0, 8000.0, "overdue")
    inv1023 = service.invoice_status("INV-1023", AS_OF)      # 9,999.50 paid on 10,000.00
    assert inv1023.status == "paid" and inv1023.outstanding == 0


def test_duplicate_payment_flagged(service):
    issues = service.payment_issues(AS_OF)
    assert issues["overpayments"] == {"PAY-5017": 8750.0}
    assert issues["unmatched"] == ["PAY-5010"]


def test_overrides_resolve_ambiguity(service):
    ov = {"PAY-5004": ("INV-1007",), "PAY-5005": ("INV-1008", "INV-1009")}
    result = service.run(AS_OF, ov)
    assert result.ambiguities == []
    assert service.invoice_status("INV-1007", AS_OF, ov).status == "paid"
    assert service.invoice_status("INV-1006", AS_OF, ov).status == "overdue"
    assert service.vendor_summaries(AS_OF, "V002", ov)[0].outstanding == 24500.0


def test_as_of_date_limits_payments(service):
    assert service.invoice_status("INV-1028", AS_OF).status == "open"
    assert service.invoice_status("INV-1028", date(2026, 12, 5)).status == "paid"     # PAY-5020 on 04 Dec


@pytest.mark.parametrize("pid,invs,code", [
    ("PAY-9999", ("INV-1001",), "unknown_payment"), ("PAY-5010", ("INV-9999",), "unknown_invoice"),
    ("PAY-5010", ("INV-1001",), "vendor_mismatch"), ("PAY-5017", ("INV-1024",), "invoice_already_settled")])
def test_manual_match_validation(service, pid, invs, code):
    with pytest.raises(ValidationError) as exc:
        service.validate_manual_match(pid, invs, AS_OF)
    assert str(exc.value).startswith(code)


def test_totals_are_consistent(service):
    for s in service.vendor_summaries(AS_OF):
        assert abs(s.total_paid + s.outstanding - s.total_invoiced) <= 1.0

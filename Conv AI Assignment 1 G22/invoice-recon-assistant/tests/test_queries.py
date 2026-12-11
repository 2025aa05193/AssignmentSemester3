"""Open questions: counts, totals, averages, rankings, filters and payment lookups.

Expected figures are recomputed from the raw CSV where practical, so the tests
check the engine rather than repeat its output.
"""
from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import pytest

from recon_assistant.app.assistant import Assistant
from recon_assistant.app.responses import inr
from recon_assistant.config import ROOT_DIR, Settings
from recon_assistant.nlu.query_parser import parse_query

TODAY = date(2026, 11, 30)


def _csv(name, folder=ROOT_DIR / "data"):
    with (folder / name).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


@pytest.mark.parametrize("text,expected", [
    ("How many invoices are processed?", {"target": "invoices", "op": "count", "statuses": []}),
    ("how many payments are unmatched", {"target": "payments", "op": "count", "statuses": ["unmatched"]}),
    ("total paid to Globex in October", {"target": "payments", "op": "sum", "date_field": "payment_date",
                                         "date_from": "2026-10-01", "date_to": "2026-10-31"}),
    ("List invoices above 20k due in December", {"op": "list", "min_amount": 20000.0, "date_field": "due_date"}),
    ("invoices between 10k and 30k", {"min_amount": 10000.0, "max_amount": 30000.0}),
    ("top 3 largest payments", {"target": "payments", "op": "list", "limit": 3, "sort": "amount_desc"}),
    ("Which vendor do we owe the most?", {"target": "vendors", "op": "max", "measure": "outstanding"}),
    ("what's the oldest unpaid invoice?", {"op": "first", "statuses": ["unpaid"], "sort": "date_asc"}),
    ("total payments in EUR above 50k", {"currency": "EUR", "min_amount": 50000.0}),
    ("number of invoices issued last month", {"date_from": "2026-10-01", "date_to": "2026-10-31", "sort": None}),
])
def test_query_parser(text, expected):
    spec = parse_query(text, TODAY).to_dict()
    for key, value in expected.items():
        assert spec[key] == value, (key, spec)


def test_count_and_follow_up(chat):
    r1, r2 = chat("How many invoices are processed?", "and for Acme?")
    assert r1.acts == ["query_result"] and f"**{len(_csv('invoices.csv'))} invoices**" in r1.text
    acme = [i for i in _csv("invoices.csv") if i["vendor_id"] == "V001"]
    assert f"**{len(acme)} invoices** for Acme" in r2.text


def test_payment_lookups(chat):
    r1, r2, r3 = chat("Find the payment tied to INV-1003", "What is PAY-5010 for?", "who paid INV-1006")
    assert r1.intent == "payment_lookup" and "PAY-5003" in r1.text and "₹8,000.00" in r1.text
    assert "No matching invoice" in r2.text
    assert "PAY-5004 may belong to it" in r3.text


def test_lookup_unknown_invoice(chat):
    (r,) = chat("Find the payment tied to INV-1054")
    assert r.acts == ["error"] and "INV-1054" in r.text


def test_totals_match_raw_data(chat):
    pays = _csv("payments.csv")
    oct_globex = sum(float(p["amount"]) for p in pays if p["vendor_id"] == "V002" and p["payment_date"][:7] == "2026-10")
    invs = _csv("invoices.csv")
    avg = sum(float(i["amount"]) for i in invs) / len(invs)
    r1, r2 = chat("total paid to Globex in October", "average invoice amount")
    assert inr(oct_globex) in r1.text
    assert inr(round(avg, 2)) in r2.text


def test_rankings_and_special_filters(chat):
    r1, r2, r3, r4, r5 = chat("Which vendor do we owe the most?", "which invoices were paid late?",
                              "did we pay Stark twice?", "what's the oldest unpaid invoice?",
                              "any invoices with no payment?")
    assert "Globex Logistics" in r1.text and "₹1,01,500.00" in r1.text
    assert "INV-1027" in r2.text and "**1 late-paid invoice**" in r2.text   # due 19 Nov, paid 20 Nov
    assert "PAY-5017" in r3.text
    assert "INV-1015" in r4.text
    assert "with no payment at all" in r5.text and "INV-1003" not in r5.text   # INV-1003 is part-paid


def test_filtered_list_export(chat):
    _, r2 = chat("list invoices above 30k", "export the report")
    lines = Path(r2.export_path).read_text(encoding="utf-8").splitlines()
    expected = sum(1 for i in _csv("invoices.csv") if float(i["amount"]) >= 30000)
    assert len(lines) == 1 + expected          # header + only the filtered invoices


def test_date_info_and_summary(chat):
    r1, r2 = chat("what date are you using?", "summarise the ledger")
    assert r1.acts == ["date_info"] and "30 Nov 2026" in r1.text
    assert r2.acts == ["query_result"] and "Globex Logistics" in r2.text


def test_public_ledger_questions(tmp_path):
    data = ROOT_DIR / "data" / "closegate"
    bot = Assistant(Settings(data_dir=data, today=date(2025, 4, 30), amount_tolerance=5.0,
                             db_path=tmp_path / "s.db", output_dir=tmp_path, llm_provider="none"))
    r1 = bot.handle("q", "Find the payment tied to INV-1054")
    assert "PAY-5063" in r1.text
    pays = _csv("payments.csv", data)
    eur = sum(float(p["amount"]) for p in pays if p["currency"] == "EUR" and float(p["amount"]) >= 50000)
    r2 = bot.handle("q", "total payments in EUR above 50k")
    assert f"€{eur:,.2f}" in r2.text and "$" not in r2.text
    r3 = bot.handle("q", "average payment amount")
    assert "(EUR)" in r3.text and "(USD)" in r3.text           # never averaged across currencies

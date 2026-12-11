"""Engine and chatbot on the public closegate benchmark (Apache-2.0, synthetic).

The data in data/closegate/ is produced by scripts/import_closegate.py from data/closegate/source/.
"""
from __future__ import annotations

import csv
from datetime import date

import pytest

from recon_assistant.app.assistant import Assistant
from recon_assistant.app.responses import money, totals_by_currency
from recon_assistant.config import ROOT_DIR, Settings
from recon_assistant.reconciliation.repository import Repository
from recon_assistant.reconciliation.service import ReconciliationService

DATA = ROOT_DIR / "data" / "closegate"
AS_OF = date(2025, 4, 30)


@pytest.fixture(scope="module")
def cg():
    svc = ReconciliationService(Repository(DATA), tolerance=5.0)
    return svc, svc.run(AS_OF)


def _engine(result, pid):
    amb = result.ambiguity_for_payment(pid)
    if amb:
        return result.payment_rule[pid], "|".join("+".join(g) for g in amb.options)
    return result.payment_rule.get(pid), "+".join(sorted({a.invoice_id for a in result.allocations
                                                         if a.payment_id == pid}))


def test_full_derived_key_is_matched(cg):
    _, result = cg
    rows = list(csv.DictReader((DATA / "answer_key_derived.csv").open(encoding="utf-8")))
    assert len(rows) == 83
    wrong = [r["payment_id"] for r in rows if _engine(result, r["payment_id"]) != (r["expected_rule"],
                                                                                   r["expected_invoices"])]
    assert wrong == []


def test_benchmark_labels_except_known_label_error(cg):
    svc, result = cg
    rows = list(csv.DictReader((DATA / "answer_key.csv").open(encoding="utf-8")))
    for r in rows:
        rule, invs = _engine(result, r["payment_id"])
        if r["source_gl_entry"] == "GL-2025-04-BATCH-001":
            # The benchmark lists 2 of the 3 parts, but only all 3 add up to the GL amount.
            assert rule == r["expected_rule"]
            parts = invs.split("+")
            total = sum(svc.repo.invoices[i].amount for i in parts)
            assert len(parts) == 3 and abs(total - svc.repo.payments[r["payment_id"]].amount) < 0.01
        else:
            assert (rule, invs) == (r["expected_rule"], r["expected_invoices"]), r["payment_id"]


def test_one_currency_per_vendor_and_no_mixed_totals(cg):
    svc, _ = cg
    for s in svc.vendor_summaries(AS_OF):
        assert s.currency in {"USD", "EUR"}
    assert money(1234.5, "USD") == "$1,234.50" and money(1234.5, "EUR") == "€1,234.50"
    s = svc.vendor_summaries(AS_OF)
    assert "+" in totals_by_currency(s, lambda x: x.total_invoiced)       # "$... + €..."


def test_chat_on_public_data(tmp_path):
    bot = Assistant(Settings(data_dir=DATA, today=AS_OF, amount_tolerance=5.0, db_path=tmp_path / "s.db",
                             output_dir=tmp_path, llm_provider="none"))
    r1, r2 = bot.handle("cg", "Reconcile Bank A"), bot.handle("cg", "USD")
    assert r1.acts == ["clarify_vendor"] and "Bank A (USD)" in r1.text
    assert r2.acts[0] == "reconcile_summary" and "PAY-5077" in r2.text and "$" in r2.text
    r3 = bot.handle("cg", "reconcile customer settlement")
    assert "ask_confirm_combined" in r3.acts
    r4 = bot.handle("cg", "yes")
    assert r4.acts[0] == "resolution_applied" and "is now **paid**" in r4.text

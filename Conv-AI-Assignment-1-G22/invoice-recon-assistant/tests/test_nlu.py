"""NLU tests (Member 1): entity extraction and intent classification."""
from __future__ import annotations

import csv
from datetime import date

import pytest

from recon_assistant.config import ROOT_DIR
from recon_assistant.nlu.entities import ALL_VENDORS, VendorLexicon, extract
from recon_assistant.nlu.pipeline import NLUPipeline

TODAY = date(2026, 11, 30)


@pytest.fixture(scope="module")
def lexicon(repo):
    return VendorLexicon({vid: (v.name, v.aliases) for vid, v in repo.vendors.items()})


@pytest.fixture(scope="module")
def nlu(lexicon):
    return NLUPipeline(lexicon, ROOT_DIR / "data" / "nlu" / "train.csv", TODAY)


@pytest.mark.parametrize("text,expected", [
    ("is INV-1012 paid", "INV-1012"), ("inv 1012", "INV-1012"), ("INV1012?", "INV-1012"),
    ("invoice #1012", "INV-1012"), ("invoice no. 1012", "INV-1012")])
def test_invoice_id_normalisation(lexicon, text, expected):
    assert extract(text, lexicon, TODAY).first("invoice_ids") == expected


def test_payment_id_and_no_false_amount(lexicon):
    ents = extract("PAY-5004 is for INV-1007", lexicon, TODAY)
    assert ents.first("payment_ids") == "PAY-5004"
    assert ents.first("invoice_ids") == "INV-1007"
    assert ents.amounts == []          # ids must not be read as amounts


def test_negated_value_is_not_preferred(lexicon):
    ents = extract("not INV-1002 but INV-1003", lexicon, TODAY)
    assert ents.first("invoice_ids") == "INV-1003"
    assert ents.invoice_ids[0].negated is True


@pytest.mark.parametrize("text,expected", [
    ("as of 31 Oct 2026", date(2026, 10, 31)), ("2026-10-31", date(2026, 10, 31)),
    ("30/11/2026", date(2026, 11, 30)), ("october 15", date(2026, 10, 15)),
    ("end of last month", date(2026, 10, 31)), ("end of september", date(2026, 9, 30)),
    ("today", TODAY)])
def test_dates(lexicon, text, expected):
    assert extract(text, lexicon, TODAY).first("dates") == expected


def test_invalid_date_is_reported(lexicon):
    ents = extract("balance as of 31/02/2026", lexicon, TODAY)
    assert ents.dates == [] and ents.invalid_dates == ["31/02/2026"]


def test_amounts(lexicon):
    ents = extract("transfer Rs 15,000 and ₹2.5k and -500 INR", lexicon, TODAY)
    assert [v.value for v in ents.amounts] == [15000.0, 2500.0, -500.0]


@pytest.mark.parametrize("text,vid", [("reconcile globex", "V002"), ("owe Umbrela?", "V005"),
                                      ("Stark Packaging balance", "V006"), ("for all vendors", ALL_VENDORS)])
def test_vendor_fuzzy_match(lexicon, text, vid):
    assert extract(text, lexicon, TODAY).first("vendors") == vid


def test_vendor_ambiguity_detected():
    lex = VendorLexicon({"A": ("Initech", ("initech",)), "B": ("Initeck", ("initeck",))})
    ents = extract("balance for initec", lex, TODAY)
    assert set(ents.vendor_candidates) == {"A", "B"} and ents.vendors == []


@pytest.mark.parametrize("text,intent", [
    ("yes", "affirm"), ("no thanks", "deny"), ("option 2", "choose_option"), ("the second one", "choose_option"),
    ("sorry, I meant Initrode", "correction"), ("and for Stark?", "followup"), ("cancel", "cancel"),
    ("mark all invoices as paid", "unsupported_action"), ("is inv 1012 paid?", "invoice_status"),
    ("reconcile globex", "reconcile"), ("outstnading balnce for acme", "outstanding_balance")])
def test_intents(nlu, text, intent):
    assert nlu.parse(text).intent == intent


def test_heldout_intent_accuracy(nlu):
    """Held-out templates never seen in training: accuracy must reach the O1 target (90%)."""
    with (ROOT_DIR / "data" / "nlu" / "test.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    correct = sum(nlu.parse(r["text"]).intent == r["intent"] for r in rows)
    assert correct / len(rows) >= 0.90

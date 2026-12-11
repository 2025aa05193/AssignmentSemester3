"""Dialogue manager tests (Member 2): slot filling, context, corrections, pending questions."""
from __future__ import annotations

from recon_assistant.dialogue.state import DialogueState, Pending


def test_missing_slot_is_asked_then_resumed(chat):
    r1, r2 = chat("Is my invoice paid?", "INV-1012")
    assert r1.acts == ["ask_slot"] and "Which invoice" in r1.text
    assert r2.acts == ["invoice_status"] and "Paid" in r2.text


def test_context_vendor_carried_to_next_question(chat):
    r1, r2 = chat("Is INV-1003 paid?", "what about the overdue ones?")
    assert "Acme" in r2.text and "INV-1004" in r2.text and "Initech" not in r2.text


def test_followup_ellipsis_reuses_last_intent(chat):
    _, r2 = chat("show overdue invoices for Acme", "and for Initech?")
    assert r2.acts == ["balance"] and "Overdue invoices for **Initech" in r2.text


def test_vendor_correction_reruns_last_task(chat):
    _, r2 = chat("How much do we owe Initech as of 31 Oct 2026?", "sorry, I meant Initrode")
    assert r2.acts == ["correction_applied", "balance"]
    assert "Initrode" in r2.text and "31 Oct 2026" in r2.text and "INV-1015" in r2.text


def test_date_correction(chat):
    _, r2 = chat("outstanding for Initrode as of 31 Oct 2026", "use 30 Nov 2026 instead")
    assert "30 Nov 2026" in r2.text and "INV-1017" in r2.text


def test_choose_and_confirm_flow_updates_balances(chat):
    r1, r2, r3 = chat("Reconcile Globex", "2", "yes")
    assert r1.acts == ["reconcile_summary", "ask_choose"]
    assert r2.acts == ["resolution_applied", "ask_confirm_combined"] and "INV-1007 is now **paid**" in r2.text
    assert r3.acts == ["resolution_applied"] and "₹24,500.00" in r3.text


def test_match_decision_can_be_corrected(chat):
    *_, r3 = chat("Reconcile Globex", "INV-1006", "actually PAY-5004 is for INV-1007")
    assert "Updated your earlier decision (it was INV-1006)" in r3.text


def test_invalid_option_keeps_question_open(chat):
    _, r2, r3 = chat("Reconcile Globex", "option 5", "1")
    assert "no option 5" in r2.text
    assert r3.acts[0] == "resolution_applied"


def test_cancel_drops_pending_question(chat):
    _, r2, r3 = chat("reconcile", "cancel", "yes")
    assert r2.acts == ["cancelled"] and r3.acts == ["nothing_pending"]


def test_give_up_after_two_failed_answers(chat):
    *_, r3 = chat("reconcile", "Wayne Enterprises", "blah")
    assert r3.acts == ["give_up_slot"]


def test_state_round_trips_through_json():
    s = DialogueState("x")
    s.set_slot("vendor", "V001", "test")
    s.pending = Pending(kind="choose", payment_id="PAY-5004", options=[["INV-1006"], ["INV-1007"]])
    s.overrides["PAY-5004"] = ["INV-1007"]
    restored = DialogueState.from_json(s.to_json())
    assert restored.slots == s.slots and restored.pending == s.pending and restored.overrides == s.overrides

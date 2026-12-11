"""Application layer tests (Member 4): persistence, audit log and formatting."""
from __future__ import annotations

from recon_assistant.app.assistant import Assistant
from recon_assistant.app.responses import inr


def test_inr_formatting():
    assert inr(1234567.5) == "₹12,34,567.50"
    assert inr(15000) == "₹15,000.00"
    assert inr(999) == "₹999.00"


def test_state_survives_restart(bot):
    session = "restart-test"
    bot.handle(session, "Reconcile Globex")
    fresh = Assistant(bot.settings)              # new process, same database
    reply = fresh.handle(session, "1")
    assert reply.acts[0] == "resolution_applied"


def test_decisions_are_audited(bot, chat):
    chat("Reconcile Globex", "2", "no")
    rows = bot.store.decisions(chat.session)
    assert [(r[1], r[2], r[3]) for r in rows] == [("PAY-5004", "INV-1007", "chosen"), ("PAY-5005", "", "rejected")]


def test_turns_are_logged(bot, chat):
    chat("hi", "help")
    assert [t[3] for t in bot.store.turns(chat.session)] == ["greet", "help"]

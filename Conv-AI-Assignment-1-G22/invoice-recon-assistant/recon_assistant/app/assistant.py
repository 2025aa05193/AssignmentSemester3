"""Assistant facade: the single callable API that wires all modules together.

Owner: Member 4 (application layer).

    from recon_assistant.app.assistant import Assistant
    bot = Assistant()
    reply = bot.handle("demo-session", "Reconcile Globex")
    print(reply.text)

Pipeline per turn:
    load state -> NLU.parse -> DialogueManager.handle -> ResponseGenerator.render
    -> save state + turn log + decisions -> Reply
Any unexpected exception is caught, logged with an error id, and turned into a
polite message; the session state is left unchanged so the user can retry.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field

from ..config import Settings, get_settings
from ..dialogue.manager import DialogueManager
from ..nlu.pipeline import NLUPipeline
from ..reconciliation.repository import Repository
from ..reconciliation.service import ReconciliationService
from .persistence import SessionStore
from .responses import ResponseGenerator

log = logging.getLogger("recon_assistant")


@dataclass
class Reply:
    text: str
    intent: str
    confidence: float
    acts: list[str]
    nlu: dict = field(default_factory=dict)
    state: dict = field(default_factory=dict)
    export_path: str | None = None
    latency_ms: float = 0.0
    error_id: str | None = None


def setup_logging(level: str = "INFO") -> None:
    if not logging.getLogger().handlers:
        logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class Assistant:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        setup_logging(self.settings.log_level)
        self.repo = Repository(self.settings.data_dir)
        self.service = ReconciliationService(self.repo, self.settings.amount_tolerance)
        self.nlu = NLUPipeline.from_settings(self.repo, self.settings)
        self.dm = DialogueManager(self.service, self.settings.today, self.settings.output_dir,
                                  self.settings.intent_threshold)
        self.nlg = ResponseGenerator(self.repo)
        self.store = SessionStore(self.settings.db_path)
        log.info("Assistant ready: %d vendors, %d invoices, %d payments, today=%s, llm=%s",
                 len(self.repo.vendors), len(self.repo.invoices), len(self.repo.payments),
                 self.settings.today, self.settings.llm_provider)

    def handle(self, session_id: str, text: str) -> Reply:
        t0 = time.perf_counter()
        state = self.store.load(session_id)
        decisions_before = len(state.decisions)
        try:
            parsed = self.nlu.parse(text)
            acts = self.dm.handle(parsed, state)
            reply_text = self.nlg.render(acts)
        except Exception:  # noqa: BLE001 - last-resort guard for the UI
            error_id = uuid.uuid4().hex[:8]
            log.exception("Unhandled error %s for session %s, input %r", error_id, session_id, text)
            return Reply(f"Sorry, something went wrong on my side (error id {error_id}). "
                         "Your earlier answers are safe - please try again or rephrase.",
                         "error", 0.0, ["internal_error"], latency_ms=(time.perf_counter() - t0) * 1000,
                         error_id=error_id)
        latency = (time.perf_counter() - t0) * 1000
        act_types = [a.type for a in acts]
        export_path = next((a.data["path"] for a in acts if a.type == "export"), None)
        self.store.save(state, text, reply_text, parsed.intent, parsed.confidence, act_types, latency,
                        state.decisions[decisions_before:])
        log.info("session=%s turn=%d intent=%s conf=%.2f src=%s acts=%s %.1fms", session_id, state.turn,
                 parsed.intent, parsed.confidence, parsed.source, act_types, latency)
        return Reply(reply_text, parsed.intent, parsed.confidence, act_types, parsed.as_dict(),
                     {"slots": state.slots, "pending": state.pending.__dict__ if state.pending else None,
                      "overrides": state.overrides, "turn": state.turn,
                      "slot_history": state.slot_history[-5:]},
                     export_path, latency)

    def reset(self, session_id: str) -> None:
        self.store.reset(session_id)

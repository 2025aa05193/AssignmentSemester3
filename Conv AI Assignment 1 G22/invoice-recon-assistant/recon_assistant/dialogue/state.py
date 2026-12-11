"""Dialogue state: everything the assistant must remember between turns.

Owner: Member 2 (dialogue manager).

The state is a plain dataclass that serialises to JSON, so it can be persisted in
SQLite after every turn and restored when the user returns (FR10).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date

SLOT_NAMES = ("vendor", "invoice_id", "payment_id", "as_of")


@dataclass
class Pending:
    """A question the assistant asked and is waiting for the user to answer."""
    kind: str                         # slot | choose | confirm | vendor
    intent: str | None = None         # task to resume after the answer
    slot: str | None = None           # missing slot (kind == slot)
    payment_id: str | None = None     # ambiguity being resolved (choose/confirm)
    options: list[list[str]] = field(default_factory=list)  # invoice groups or vendor ids
    attempts: int = 0


@dataclass
class DialogueState:
    session_id: str
    slots: dict = field(default_factory=lambda: {s: None for s in SLOT_NAMES})
    last_task: dict | None = None     # {"intent": str, "slots": {...}} - used by corrections/follow-ups
    pending: Pending | None = None
    overrides: dict[str, list[str]] = field(default_factory=dict)   # payment id -> invoice ids
    slot_history: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    last_report: dict | None = None
    turn: int = 0

    # ---- helpers -------------------------------------------------------------
    def as_of(self, default: date) -> date:
        return date.fromisoformat(self.slots["as_of"]) if self.slots.get("as_of") else default

    def overrides_tuple(self) -> dict[str, tuple[str, ...]]:
        return {k: tuple(v) for k, v in self.overrides.items()}

    def set_slot(self, name: str, value, reason: str) -> bool:
        """Set a slot and log the change. Returns True when the value changed."""
        value = value.isoformat() if isinstance(value, date) else value
        old = self.slots.get(name)
        if old == value:
            return False
        self.slots[name] = value
        self.slot_history.append({"turn": self.turn, "slot": name, "old": old, "new": value, "reason": reason})
        return True

    # ---- (de)serialisation ------------------------------------------------------
    def to_json(self) -> str:
        return json.dumps(asdict(self), default=str)

    @classmethod
    def from_json(cls, raw: str) -> "DialogueState":
        data = json.loads(raw)
        pending = data.pop("pending", None)
        state = cls(**data)
        state.pending = Pending(**pending) if pending else None
        return state

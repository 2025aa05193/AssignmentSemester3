"""SQLite persistence for dialogue state, the turn log and the match-decision audit.

Owner: Member 4 (application layer).
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from ..dialogue.state import DialogueState

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    state_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    turn INTEGER NOT NULL,
    user_text TEXT NOT NULL,
    bot_text TEXT NOT NULL,
    intent TEXT,
    confidence REAL,
    acts TEXT,
    latency_ms REAL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    turn INTEGER NOT NULL,
    payment_id TEXT NOT NULL,
    invoice_ids TEXT NOT NULL,
    decision TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SessionStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._connect() as con:
            con.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        """Open a connection, commit on success, roll back on error, always close."""
        con = sqlite3.connect(self.db_path, timeout=5)
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def load(self, session_id: str) -> DialogueState:
        with self._connect() as con:
            row = con.execute("SELECT state_json FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
        return DialogueState.from_json(row[0]) if row else DialogueState(session_id=session_id)

    def save(self, state: DialogueState, user_text: str, bot_text: str, intent: str, confidence: float,
             acts: list[str], latency_ms: float, new_decisions: list[dict]) -> None:
        with self._lock, self._connect() as con:
            con.execute("INSERT INTO sessions(session_id, state_json, updated_at) VALUES (?,?,?) "
                        "ON CONFLICT(session_id) DO UPDATE SET state_json=excluded.state_json, "
                        "updated_at=excluded.updated_at", (state.session_id, state.to_json(), _now()))
            con.execute("INSERT INTO turns(session_id, turn, user_text, bot_text, intent, confidence, acts, "
                        "latency_ms, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                        (state.session_id, state.turn, user_text, bot_text, intent, confidence,
                         json.dumps(acts), latency_ms, _now()))
            for dec in new_decisions:
                con.execute("INSERT INTO decisions(session_id, turn, payment_id, invoice_ids, decision, created_at) "
                            "VALUES (?,?,?,?,?,?)", (state.session_id, dec["turn"], dec["payment_id"],
                                                     "|".join(dec["invoice_ids"]), dec["decision"], _now()))

    def reset(self, session_id: str) -> None:
        with self._lock, self._connect() as con:
            con.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))

    def turns(self, session_id: str) -> list[tuple]:
        with self._connect() as con:
            return con.execute("SELECT turn, user_text, bot_text, intent, confidence FROM turns "
                               "WHERE session_id = ? ORDER BY id", (session_id,)).fetchall()

    def decisions(self, session_id: str) -> list[tuple]:
        with self._connect() as con:
            return con.execute("SELECT turn, payment_id, invoice_ids, decision, created_at FROM decisions "
                               "WHERE session_id = ? ORDER BY id", (session_id,)).fetchall()

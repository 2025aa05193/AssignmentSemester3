"""Shared fixtures. Each test gets its own SQLite file and output folder."""
from __future__ import annotations

import uuid
from datetime import date

import pytest

from recon_assistant.app.assistant import Assistant
from recon_assistant.config import ROOT_DIR, Settings
from recon_assistant.reconciliation.repository import Repository
from recon_assistant.reconciliation.service import ReconciliationService

AS_OF = date(2026, 11, 30)


@pytest.fixture(scope="session")
def repo():
    return Repository(ROOT_DIR / "data")


@pytest.fixture(scope="session")
def service(repo):
    return ReconciliationService(repo, tolerance=1.0)


@pytest.fixture(scope="session")
def _shared_assistant(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("assistant")
    settings = Settings(db_path=tmp / "sessions.db", output_dir=tmp / "out", today=AS_OF, llm_provider="none")
    return Assistant(settings)


@pytest.fixture
def bot(_shared_assistant):
    return _shared_assistant


@pytest.fixture
def chat(bot):
    """Returns a function that sends turns in one fresh session and returns the replies."""
    session = f"test-{uuid.uuid4().hex[:8]}"

    def send(*turns):
        return [bot.handle(session, t) for t in turns]
    send.session = session
    return send

"""Central configuration, read from environment variables (see .env.example).

Owner: Member 4 (application layer).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader so python-dotenv is not a hard dependency."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(ROOT_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("RECON_DATA_DIR", ROOT_DIR / "data")))
    # Intent training data stays with the code, independent of which ledger is loaded.
    nlu_dir: Path = field(default_factory=lambda: Path(os.getenv("RECON_NLU_DIR", ROOT_DIR / "data" / "nlu")))
    output_dir: Path = field(default_factory=lambda: Path(os.getenv("RECON_OUTPUT_DIR", ROOT_DIR / "output")))
    db_path: Path = field(default_factory=lambda: Path(os.getenv("RECON_DB_PATH", ROOT_DIR / "output" / "sessions.db")))
    # A fixed "today" keeps every run and every transcript reproducible.
    today: date = field(default_factory=lambda: date.fromisoformat(os.getenv("RECON_TODAY", "2026-11-30")))
    amount_tolerance: float = float(os.getenv("RECON_AMOUNT_TOLERANCE", "1.0"))
    intent_threshold: float = float(os.getenv("RECON_INTENT_THRESHOLD", "0.45"))
    # Optional LLM fallback for low-confidence intent classification: none | openai | ollama
    llm_provider: str = os.getenv("LLM_PROVIDER", "none").lower()
    llm_model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    ollama_url: str = os.getenv("OLLAMA_URL", "http://localhost:11434")
    log_level: str = os.getenv("RECON_LOG_LEVEL", "INFO")


def get_settings() -> Settings:
    return Settings()

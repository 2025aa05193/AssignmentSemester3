"""Run the five use cases and the negative cases; write Markdown transcripts.

Run:  python scripts/run_transcripts.py   -> docs/transcripts/*.md and docs/results/transcripts.json
Uses a throw-away database so the transcripts are identical on every run.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
os.environ["RECON_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "transcripts.db")

from scenarios import NEGATIVE, USE_CASES  # noqa: E402

from recon_assistant.app.assistant import Assistant  # noqa: E402


def main() -> None:
    bot = Assistant()
    out_dir = ROOT / "docs" / "transcripts"
    out_dir.mkdir(parents=True, exist_ok=True)
    everything = {}
    for group in (USE_CASES, NEGATIVE):
        for key, (title, turns) in group.items():
            session = f"transcript-{key}"
            log, md = [], [f"# {key} - {title}\n", f"Session `{session}`, today fixed at {bot.settings.today}.\n"]
            for i, text in enumerate(turns, 1):
                r = bot.handle(session, text)
                log.append({"turn": i, "user": text, "intent": r.intent, "confidence": round(r.confidence, 3),
                            "source": r.nlu.get("source"), "acts": r.acts, "assistant": r.text,
                            "latency_ms": round(r.latency_ms, 1)})
                md.append(f"**User ({i}):** {text}\n")
                md.append(f"<sub>intent `{r.intent}` ({r.confidence:.2f}, {r.nlu.get('source')}) · acts "
                          f"`{', '.join(r.acts)}` · {r.latency_ms:.0f} ms</sub>\n")
                md.append("**Assistant:**\n\n" + r.text + "\n\n---\n")
            (out_dir / f"{key}.md").write_text("\n".join(md), encoding="utf-8")
            everything[key] = {"title": title, "turns": log}
            print(f"{key}: {title} ({len(turns)} turns)")
    (ROOT / "docs" / "results" / "transcripts.json").write_text(json.dumps(everything, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

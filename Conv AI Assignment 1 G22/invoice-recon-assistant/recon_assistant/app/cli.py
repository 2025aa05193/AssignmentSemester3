"""Terminal chat client.  Run:  python -m recon_assistant.app.cli [--debug]

Owner: Member 4 (application layer).
"""
from __future__ import annotations

import argparse
import json
import uuid

from .assistant import Assistant


def main() -> None:
    parser = argparse.ArgumentParser(description="Invoice Reconciliation Assistant (CLI)")
    parser.add_argument("--session", default=None, help="session id to resume")
    parser.add_argument("--debug", action="store_true", help="print NLU output and dialogue state")
    args = parser.parse_args()
    bot = Assistant()
    session = args.session or f"cli-{uuid.uuid4().hex[:8]}"
    print(f"Invoice Reconciliation Assistant - session {session}. Type 'quit' to exit.\n")
    while True:
        try:
            text = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text.lower() in {"quit", "exit"}:
            break
        reply = bot.handle(session, text)
        print(f"\nAssistant: {reply.text}\n")
        if args.debug:
            print(json.dumps({"nlu": reply.nlu, "state": reply.state}, indent=2, default=str), "\n")


if __name__ == "__main__":
    main()

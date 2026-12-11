"""Streamlit chat interface.   Run:  streamlit run app.py

Owner: Member 4 (application layer).
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st

from recon_assistant.app.assistant import Assistant

EXAMPLES = ["How many invoices are processed?", "Reconcile Globex", "Find the payment tied to INV-1003",
            "Which vendor do we owe the most?", "What do we owe Initech as of 31 Oct 2026?",
            "Total paid in October", "Is my invoice paid?", "Export the report"]


@st.cache_resource(show_spinner="Loading data and training the intent model...")
def get_assistant() -> Assistant:
    return Assistant()


def send(bot: Assistant, text: str) -> None:
    reply = bot.handle(st.session_state.session_id, text)
    st.session_state.history.append({"role": "user", "content": text})
    st.session_state.history.append({"role": "assistant", "content": reply.text,
                                     "debug": {"nlu": reply.nlu, "state": reply.state,
                                               "acts": reply.acts, "latency_ms": round(reply.latency_ms, 1)}})
    if reply.export_path:
        st.session_state.export_path = reply.export_path


def main() -> None:
    st.set_page_config(page_title="Invoice Reconciliation Assistant", page_icon="🧾", layout="wide")
    bot = get_assistant()
    if "session_id" not in st.session_state:
        st.session_state.session_id = f"web-{uuid.uuid4().hex[:8]}"
        st.session_state.history = []
        st.session_state.export_path = None

    with st.sidebar:
        st.header("Session")
        st.caption(f"Session ID: `{st.session_state.session_id}`")
        st.caption(f"Today (fixed for reproducibility): **{bot.settings.today:%d %b %Y}**")
        st.caption(f"LLM fallback: **{bot.settings.llm_provider}**")
        show_debug = st.toggle("Show NLU and dialogue state", value=False)
        if st.button("New session", use_container_width=True):
            bot.reset(st.session_state.session_id)
            for key in ("session_id", "history", "export_path"):
                st.session_state.pop(key, None)
            st.rerun()
        if st.session_state.export_path and Path(st.session_state.export_path).exists():
            path = Path(st.session_state.export_path)
            st.download_button("Download last export (CSV)", path.read_bytes(), file_name=path.name,
                               mime="text/csv", use_container_width=True)
        st.divider()
        st.subheader("Try")
        for ex in EXAMPLES:
            if st.button(ex, key=f"ex-{ex}", use_container_width=True):
                send(bot, ex)
        st.divider()
        with st.expander("Synthetic data"):
            st.write("Invoices")
            st.dataframe(pd.read_csv(bot.settings.data_dir / "invoices.csv"), hide_index=True)
            st.write("Payments")
            st.dataframe(pd.read_csv(bot.settings.data_dir / "payments.csv"), hide_index=True)
        with st.expander("Match decisions (audit log)"):
            rows = bot.store.decisions(st.session_state.session_id)
            st.dataframe(pd.DataFrame(rows, columns=["turn", "payment", "invoices", "decision", "time (UTC)"]),
                         hide_index=True)

    st.title("🧾 Invoice Reconciliation Assistant")
    st.caption("Matches synthetic vendor invoices to payments, asks you about ambiguous matches and reports "
               "outstanding balances. All data is fictional.")

    if not st.session_state.history:
        with st.chat_message("assistant"):
            st.markdown("Hello! Ask me to reconcile a vendor, check an invoice, or report what is outstanding. "
                        "Type **help** for examples.")

    for msg in st.session_state.history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if show_debug and msg.get("debug"):
                with st.expander("NLU and state"):
                    st.code(json.dumps(msg["debug"], indent=2, default=str), language="json")

    if prompt := st.chat_input("Ask anything about invoices, payments or vendors"):
        send(bot, prompt)
        st.rerun()

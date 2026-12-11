# Invoice Reconciliation Assistant — Conversational Accounts-Payable Assistant

Assignment selection: Appendix A, Finance, Project 22 — Invoice Reconciliation Assistant.

The Invoice Reconciliation Assistant is a local conversational application for accounts-payable work. Users ask about invoices, payments and vendors in their own words, from "is this invoice paid?" to "how many invoices were paid late?" or "which vendor do we owe the most?", instead of filtering spreadsheets by hand. The assistant matches vendor invoices to outgoing payments, asks the user to decide when a payment could belong to more than one invoice, reports outstanding and overdue balances, and exports the result as CSV. Every figure it reports comes from a deterministic, explainable matching engine, never from a language model.

## Features

- Streamlit chat interface with sample prompts, a data preview, a match-decision audit log and CSV download; a terminal chat and a Python API are also included.
- Hybrid local NLU: text normalisation, rule-based dialogue-control intents (yes/no, option choice, correction, follow-up, cancel) and a TF-IDF + logistic-regression intent classifier with a confidence threshold. An LLM fallback (OpenAI-compatible API or Ollama) can be switched on for low-confidence messages.
- Entity extraction for invoice and payment numbers in loose formats (INV-1012, inv 1012, INV1012, invoice #1012), vendor names with typo tolerance, dates (31 Oct 2026, 2026-10-31, 31/10/2026, end of last month, today) and amounts (₹15,000, Rs 15000, 12.4k).
- Open questions about the data, answered from the ledger rather than from fixed templates: counts ("How many invoices are processed?"), totals and averages ("Total paid to Globex in October"), extremes ("Largest invoice", "Oldest unpaid invoice"), rankings ("Top 5 payments", "Which vendor do we owe the most?"), and lists filtered by vendor, status, amount, currency, issue date, due date or payment date. A filtered list can be exported as CSV.
- Lookups by id: "Find the payment tied to INV-1012", "What is PAY-5010 for?"
- Multi-turn dialogue: carries the vendor and date across questions ("and for Globex?"), asks for missing information and resumes the original request, and asks which vendor is meant when a name is ambiguous.
- Conversational corrections: "I meant Initrode", "use 30 Nov instead", "not INV-1015 but INV-1017", and changing an earlier match decision ("actually PAY-5004 is for INV-1007").
- Matching rules: invoice number in the payment reference; small amount differences such as bank fees; part payments; same vendor and same amount; one payment covering several invoices; duplicate payments; payments with no invoice. Ambiguous and combined matches are always confirmed by the user.
- Outstanding and overdue balances per vendor or across all vendors, as of any date, with days overdue.
- Multi-currency display (₹, $, €): matching only within a currency, and totals are never added across currencies.
- Persistent SQLite storage of conversation state, the turn log and an audit trail of every match decision.
- Read-only by design: requests to mark invoices paid, move money, or delete or edit records are declined with an explanation.
- Automated tests for entity extraction, intents, matching, dialogue flows, corrections, persistence and edge cases.

## Requirements

- Python 3.11 or later
- Windows, macOS or Linux
- No GPU and no API key needed; the LLM fallback is optional and off by default

## Setup

Windows PowerShell:

```powershell
py --version
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py -m streamlit run app.py
```

If `py` is unavailable, install Python from https://www.python.org/downloads/ and enable **Add Python to PATH** during installation. You can then use `python -m pip` instead of `py -m pip`.

macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

The app opens at http://localhost:8501. On a shared lab server, start it with `python -m streamlit run app.py --server.port 8501 --server.address 0.0.0.0` and open the forwarded port.

Terminal chat, with the NLU result and dialogue state printed after each reply:

```bash
python -m recon_assistant.app.cli --debug
```

## Run tests

```bash
python -m pytest -q
```

## Natural-language examples

These are examples, not the only accepted phrasings:

- How many invoices are processed?
- Find the payment tied to INV-1003
- What is PAY-5010 for?
- Is my invoice paid?
- Has inv 1003 been settled?
- Which vendor do we owe the most?
- Total paid to Globex in October
- Average invoice amount
- Top 3 payments
- List invoices above 20k due in December
- Which invoices were paid late?
- Did we pay Stark twice?
- Any invoices with no payment?
- What's the oldest unpaid invoice?
- Reconcile Globex
- Reconcile all vendors as of 31 Oct 2026
- What do we owe Initech as of end of last month?
- Which invoices are overdue?
- And for Stark Packaging?
- Show unmatched payments
- What needs my review?
- PAY-5004 is for INV-1007
- Sorry, I meant Initrode
- Use 30 Nov 2026 instead
- Export the report

When the assistant asks a question, reply with just the missing piece. If it asks which invoice to check, reply `INV-1012`. If it offers numbered options for an ambiguous payment, reply `2`, `the second one`, an invoice number, or `none`. If it asks you to confirm a combined payment, reply `yes` or `no`. Say `cancel` to drop a pending question.

## Architecture

```
Streamlit chat UI  /  terminal chat  /  Python API
        ↓
Assistant facade: load session → understand → decide → respond → save
        ↓
NLU: normalisation → entity extraction → entity masking → intent classification
     (rules → TF-IDF + logistic regression → question parser / optional LLM fallback)
     open questions → question parser → structured query (what, how, filters)
        ↓
Dialogue manager: pending questions, corrections, follow-ups, slot filling, validation
        ↓
Reconciliation service and query engine: matching rules, invoice status, balances,
counts / totals / rankings / filtered lists, lookups, CSV export
        ↓
Template responses (currency formatting) → SQLite (state, turn log, decision audit)
```

Diagrams of the architecture, the dialogue decision flow and the matching rules are in `docs/diagrams/`.

## Source layout

- `app.py` — Streamlit entry point.
- `recon_assistant/config.py` — settings read from environment variables or `.env`.
- `recon_assistant/nlu/` — `preprocess.py` (normalisation, gibberish check), `entities.py` (ids, vendors, dates, amounts, options, negation), `intent_classifier.py` (rules, ML model, spell correction), `llm_fallback.py` (optional LLM), `query_parser.py` (open questions → structured query), `pipeline.py` (end-to-end parse).
- `recon_assistant/dialogue/` — `state.py` (dialogue state and pending questions), `manager.py` (dialogue policy).
- `recon_assistant/reconciliation/` — `repository.py` (validated CSV loader), `matcher.py` (matching rules), `service.py` (status, balances, validation, export), `query.py` (open questions and lookups).
- `recon_assistant/app/` — `assistant.py` (facade and error handling), `responses.py` (reply templates), `persistence.py` (SQLite store), `cli.py` (terminal chat).
- `recon_assistant/ui/streamlit_app.py` — chat interface and sidebar.
- `data/` — synthetic vendors, invoices, payments and the matching answer key; `data/nlu/` holds intent training and test sentences; `data/closegate/` holds a converted public benchmark.
- `scripts/` — data generation, NLU dataset building and evaluation, public-dataset import and evaluation, scripted transcripts and a latency benchmark.
- `tests/` — automated tests.
- `docs/` — diagrams, transcripts, evaluation results and screenshots.

## Data

The default ledger in `data/` is synthetic and hand-designed: six fictional vendors with INR invoices and payments, built so that every matching situation appears at least once, with an answer key for testing. `python scripts/generate_data.py` recreates it.

`data/closegate/` holds the public [closegate Reconciliation & Policy-Gate Benchmark](https://huggingface.co/datasets/neullabs/closegate-recon-bench) (Apache-2.0, synthetic), converted to the same format: sub-ledger entries become invoices, general-ledger entries become payments, and each counterparty and currency becomes a vendor. The original files and an attribution notice are in `data/closegate/`. To chat with this ledger:

```powershell
$env:RECON_DATA_DIR="data/closegate"; $env:RECON_TODAY="2025-04-30"; $env:RECON_AMOUNT_TOLERANCE="5"
py -m streamlit run app.py
```

On macOS or Linux: `RECON_DATA_DIR=data/closegate RECON_TODAY=2025-04-30 RECON_AMOUNT_TOLERANCE=5 python -m streamlit run app.py`

Any ledger with the same CSV columns (`vendors.csv`, `invoices.csv`, `payments.csv`) can be loaded the same way. Columns, dates, amounts and vendor references are validated at start-up.

## Configuration

Copy `.env.example` to `.env` to change settings. Everything is optional.

| Variable | Default | Purpose |
| --- | --- | --- |
| `RECON_TODAY` | 2026-11-30 | The date treated as today, fixed so results are reproducible |
| `RECON_DATA_DIR` | `data` | Folder with the ledger CSV files |
| `RECON_AMOUNT_TOLERANCE` | 1.0 | Largest amount difference still treated as a match |
| `RECON_INTENT_THRESHOLD` | 0.45 | Below this confidence the assistant asks the user to rephrase |
| `LLM_PROVIDER` | none | `openai` or `ollama` to enable the LLM fallback |

## Data and privacy

The app creates `output/sessions.db` locally for conversation state and the decision audit, and writes CSV exports to `output/`. It uses synthetic data only. Do not load real vendor, bank or personal data. The assistant is read-only and never changes the source ledger. When the optional LLM fallback is on, only the user's sentence is sent, never ledger data, and the model may only return a label from a fixed list. Keep API keys in `.env`, which is excluded from Git. Before any real deployment, add authentication, per-user authorisation, secure hosting, backups, retention controls and a privacy review.

## Important limitations

- The intent model is trained on a small set of synthetic English sentences. Unusual phrasings can fall below the confidence threshold and get "Sorry, I didn't understand"; Hindi and Hinglish are not supported.
- Open questions are answered by a rule-based question parser. It covers counts, totals, averages, extremes, rankings and filters on vendor, status, amount, currency and dates. Questions that combine several of these in unusual ways, compare two periods ("October vs November"), or group by a field ("totals per month") are not supported yet.
- Vendors are recognised only by the names and aliases in `vendors.csv`.
- Combined-payment matching tries groups of 2–3 invoices, which is fine for small ledgers but slow for vendors with very many open invoices.
- Payments must be dated on or after the invoice, so advance payments are reported as unmatched.
- Currencies are shown separately and never converted. Credit notes, taxes and deductions such as GST or TDS are not modelled.
- Match decisions are stored per conversation session, so one user's decisions do not affect another session.
- One question can be pending at a time; a correction drops any pending question.
- Replies are template-based: accurate and consistent, but not very varied in wording.
- Single local profile; not production-ready for multiple users.

## Assignment evidence checklist

Run the app and the tests on BITS Prayogshala, capture genuine screenshots, record actual outputs and update the report. Each of the four members should own and explain a real module, contribute commits from their own account and demonstrate their code. Do not claim unverified results or contributions.

## AI assistance disclosure

Update the submission report to describe the actual AI assistance used. The team must review, understand, execute and take responsibility for all submitted code and results.

# Invoice Reconciliation Assistant (Conversational AI, Assignment 1, Phase I)

A task-oriented conversational assistant for accounts-payable staff. It **matches synthetic vendor
invoices to payments**, **asks the user to resolve ambiguous matches**, and **reports outstanding and overdue
balances** that can be exported as CSV. Project #22 from Appendix A (Finance).

* Hybrid NLU: regex and fuzzy entity extraction, rules, a TF-IDF + logistic-regression intent model, and an optional LLM fallback
* Dialogue manager with multi-turn state: context carry-over, slot filling, user corrections, and pending yes/no or option questions
* Deterministic, explainable matching engine; every number comes from the engine and never from a language model
* Streamlit chat UI, CLI and a Python API; SQLite session persistence and a match-decision audit log
* Fully offline by default; all data is synthetic

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                     # optional, defaults work as-is

streamlit run app.py                                     # web chat on http://localhost:8501
python -m recon_assistant.app.cli --debug                # terminal chat
pytest                                                   # 80 tests
```

To run on **BITS Prayogshala**, start Streamlit with
`streamlit run app.py --server.port 8501 --server.address 0.0.0.0` and open the forwarded port.

### Regenerate data and evidence

```bash
python scripts/generate_data.py        # data/*.csv (fixed, hand-designed cases + answer key)
python scripts/build_nlu_data.py       # data/nlu/train.csv, test.csv (separate templates, seeds 42/43)
python scripts/evaluate_nlu.py         # docs/results/nlu_eval.json   (intent + entity metrics)
python scripts/run_transcripts.py      # docs/transcripts/UC1..UC5, N1..N7
python scripts/benchmark_latency.py --reps 3   # docs/results/latency.json
pytest --junitxml=docs/results/pytest.xml
```

### Run on a public dataset (closegate benchmark)

`data/closegate/` holds the synthetic, Apache-2.0
[closegate Reconciliation & Policy-Gate Benchmark](https://huggingface.co/datasets/neullabs/closegate-recon-bench)
converted to our format. The originals are in `data/closegate/source/`; see `data/closegate/NOTICE.md`.
The general ledger becomes payments (83), the sub-ledger becomes invoices (70), and each counterparty + currency becomes a vendor (12, USD and EUR).

```bash
python scripts/import_closegate.py        # re-create data/closegate/*.csv from source/
python scripts/evaluate_closegate.py      # engine vs the benchmark's labels -> docs/results/closegate_eval.json
RECON_DATA_DIR=data/closegate RECON_TODAY=2025-04-30 RECON_AMOUNT_TOLERANCE=5 streamlit run app.py
```

(Windows PowerShell: `$env:RECON_DATA_DIR="data/closegate"; $env:RECON_TODAY="2025-04-30"; $env:RECON_AMOUNT_TOLERANCE="5"; streamlit run app.py`)

Try: "Reconcile Bank A" → "USD"; "reconcile customer settlement" → "yes"; "show unmatched payments for vendor payment".

### Python API

```python
from recon_assistant.app.assistant import Assistant
bot = Assistant()
print(bot.handle("demo", "Reconcile Globex").text)
print(bot.handle("demo", "2").text)          # choose option 2 for the ambiguous payment
```

## Try these

| Use case | Example conversation |
| --- | --- |
| UC1 Invoice status, missing id | "Is my invoice paid?" → "inv 1003" → "what about the overdue ones?" |
| UC2 Reconcile a vendor | "Reconcile Stark Packaging" → "which ones are overdue?" → "and for Initech?" |
| UC3 Ambiguous matches | "Reconcile my invoices" → "Globex" → "the second one" → "yes" |
| UC4 Report and export | "What do we owe in total as of 31 Oct 2026?" → "and for Acme?" → "export the report" |
| UC5 Corrections | "How much do we owe Initech as of 31 Oct 2026?" → "sorry, I meant Initrode" → "use 30 Nov 2026 instead" → "actually PAY-5004 is for INV-1007" |

## Repository layout and ownership

| Path | Module | Owner |
| --- | --- | --- |
| `recon_assistant/nlu/` | preprocessing, entities, hybrid intent classifier, LLM fallback, pipeline | Member 1 |
| `recon_assistant/dialogue/` | dialogue state, dialogue manager policy | Member 2 |
| `recon_assistant/reconciliation/` | repository, matcher, reconciliation service | Member 3 |
| `recon_assistant/app/`, `recon_assistant/ui/`, `app.py`, `recon_assistant/config.py` | response generation, assistant facade, persistence, CLI, Streamlit UI | Member 4 |
| `scripts/` | data generation, NLU dataset, evaluation, transcripts, latency | shared (see `docs/CONTRIBUTIONS.md`) |
| `tests/` | `test_nlu.py` (M1), `test_dialogue.py` (M2), `test_matching.py` and `test_closegate.py` (M3), `test_app.py` (M4), `test_scenarios.py` and `test_negative.py` (shared) | |
| `docs/` | diagrams, transcripts, results, screenshots | |

## Reproducibility

* "Today" is fixed by `RECON_TODAY` (default 2026-11-30). Data is hand-designed and checked into the repo; NLU data uses fixed seeds.
* Logistic regression uses `random_state=42`; the model is retrained at start-up (about 0.1 s), so no pickle or version drift.
* Tested on Python 3.13 with the versions pinned in `requirements.txt`, on CPU only. The LLM fallback is off by default.
* The Phase I submission is tagged `assignment-1`.

## Safety and scope

The assistant is read-only. It refuses requests to mark invoices paid, move money, or delete or edit records. It never
uses real credentials or personal data. Optional LLM calls receive only the user's sentence, never ledger data,
and may only return one label from a fixed list.

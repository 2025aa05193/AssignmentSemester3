# Member ownership, commit plan and video script

The assignment awards 2 marks **individually**. The evidence is each member's own GitHub commits plus their own
explanation and run in the video. Each member must therefore push their module **from their own GitHub
account**, and must be able to explain every line of it. Read your module, run its tests, and change anything you
would do differently before you commit.

## 1. Ownership matrix (copy into the report and fill the brackets)

| Member | Reg. No. | Owned module | Files / key functions | Tests they run in the video | Challenge to describe |
| --- | --- | --- | --- | --- | --- |
| Member 1 | [Reg] | NLU | `nlu/preprocess.py`, `nlu/entities.py` (`extract`, `VendorLexicon.match`, `extract_dates`), `nlu/intent_classifier.py` (`IntentClassifier`, `rule_intent`, `spell_correct`), `nlu/llm_fallback.py`, `nlu/query_parser.py` (`parse_query`, `looks_like_query`), `nlu/pipeline.py` (`NLUPipeline.parse`, `mask`), `scripts/build_nlu_data.py`, `scripts/evaluate_nlu.py` | `pytest tests/test_nlu.py tests/test_queries.py`, `python scripts/evaluate_nlu.py` | Held-out accuracy was 88.7% at first; fixed by masking entities, adding character n-grams, an imperative "pay" safety rule and more varied small-talk examples. Also: "INV-1012" being read as an amount was fixed by masking ids before amount extraction |
| Member 2 | [Reg] | Dialogue manager | `dialogue/state.py` (`DialogueState`, `Pending`, `set_slot`), `dialogue/manager.py` (`handle`, `_handle_pending`, `_handle_correction`, `_handle_followup`, `_run_task`, `_task_data_query`, `_task_payment_lookup`, `_ask_next_ambiguity`, `_apply_resolution`) | `pytest tests/test_dialogue.py`, UC3 and UC5 live | Deciding whether a message answers the pending question or starts a new request: pending questions get first claim, but a confident new task intent or a correction releases them. Also: stale context (an Acme invoice id reused after switching to Globex) is cleared when the vendor changes |
| Member 3 | [Reg] | Reconciliation engine | `reconciliation/repository.py` (validated loader), `reconciliation/matcher.py` (`Matcher.reconcile`, rule functions), `reconciliation/service.py` (`invoice_status`, `outstanding`, `vendor_summaries`, `validate_manual_match`, `export_csv`), `reconciliation/query.py` (`QueryEngine.run`, `payment_rows`, `payments_for_invoice`, `export`), `scripts/generate_data.py` (answer key), `scripts/import_closegate.py`, `scripts/evaluate_closegate.py` | `pytest tests/test_matching.py tests/test_closegate.py`, UC2 live | Rounding: ₹9,999.50 paid on a ₹10,000 invoice left ₹0.50 "outstanding". Fixed with a tolerance that closes the invoice and keeps the residual out of the balance. Also: user overrides must be applied before automatic rules so they claim their invoices first |
| Member 4 | [Reg] | Application layer | `app/assistant.py` (`Assistant.handle`, error guard), `app/responses.py` (templates, `inr`), `app/persistence.py` (`SessionStore`), `app/cli.py`, `ui/streamlit_app.py`, `app.py`, `config.py`, `scripts/run_transcripts.py`, `scripts/benchmark_latency.py` | `pytest tests/test_app.py tests/test_negative.py`, start-up + UC1, UC4 live | Streamlit re-runs the script on every interaction: a plain `import` rendered the page only once, and the model retrained on every click. Fixed by calling `main()` explicitly and caching the `Assistant` with `st.cache_resource`. Also: unclosed SQLite connections, fixed with a context manager |

Shared files (`tests/test_scenarios.py`, `tests/conftest.py`, `README.md`, `docs/`) should be committed by the
member named in the commit plan below, with others reviewing through pull requests.

## 2. Suggested commit plan (each member, from their own account)

```bash
git clone https://github.com/<org>/invoice-recon-assistant.git && cd invoice-recon-assistant
git checkout -b m3-reconciliation              # one branch per member
# copy in your module files, run the tests, then:
git add recon_assistant/reconciliation scripts/generate_data.py data/*.csv tests/test_matching.py
git commit -m "Reconciliation engine: repository, rule-based matcher, service"
git push -u origin m3-reconciliation           # open a pull request; another member reviews
```

Order that keeps every commit runnable: **M3** (data + engine) → **M1** (NLU + NLU data) → **M2** (dialogue) →
**M4** (app, UI, config, README, scripts) → shared tests and docs → tag:

```bash
git tag -a assignment-1 -m "Phase I submission" && git push origin assignment-1
```

Commit in several smaller steps rather than one large drop. Readable history is part of the evidence.

## 3. Video plan (16 minutes)

| Time | Who | What to show |
| --- | --- | --- |
| 00:00-01:00 | All | Each member says their name and registration number on camera or mic; the problem and users |
| 01:00-02:00 | Member 4 | `pip install -r requirements.txt`, `streamlit run app.py`, the repository tree |
| 02:00-05:30 | Member 1 | Open `entities.py` and `intent_classifier.py`; explain the hybrid design and entity masking; run `pytest tests/test_nlu.py` and `python scripts/evaluate_nlu.py`; show typo input "outstnading balnce for umbrela"; describe the challenge |
| 05:30-09:00 | Member 2 | Open `manager.py`; explain the policy order and pending questions; run UC3 ("Reconcile my invoices" → "Globex" → "the second one" → "yes") and UC5 corrections with the debug toggle on; run `pytest tests/test_dialogue.py`; describe the challenge |
| 09:00-12:30 | Member 3 | Open `matcher.py`; walk through the rules with Figure 3; run `pytest tests/test_matching.py` (answer key); run UC2 showing the rounding match and the duplicate PAY-5017; describe the challenge |
| 12:30-15:30 | Member 4 | Open `assistant.py`, `responses.py` and `persistence.py`; run UC1 and UC4 with the CSV download; show negative cases N1-N3 and the audit log; run `pytest`; describe the challenge |
| 15:30-16:00 | All | Limitations and the Phase II plan |

Before uploading, check that the Microsoft Stream link plays for faculty with institutional access.

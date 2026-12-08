# Hotel Booking Cancellations – Cloud-native DataOps pipeline (AIMLCZG549 Assignment I)

**Business problem:** 37% of bookings at two Portuguese hotels (a city hotel and a resort) are cancelled. A cancelled room that cannot be resold is lost revenue, so the hotel wants to know *which bookings are likely to be cancelled and why*, to set overbooking levels and decide when to ask for a deposit.

**Dataset:** Hotel Booking Demand (Antonio, Almeida & Nunes, *Data in Brief*, 2019), on Kaggle as `jessemostipak/hotel-booking-demand`: 119,390 bookings × 32 columns (July 2015 – August 2017). A copy is in `data/`; the pipeline can also download it (`source="url"`, from the TidyTuesday mirror of the same file).

**Cloud stack:** Prefect Cloud (orchestration, scheduling, logs, dashboard, REST API) + Python.

## Project layout

The code uses the command pattern: every step is a class with `can_execute()` and `execute()` that
works on a shared context object. The Prefect flow runs each command as a named task, so each step
appears separately on the dashboard.

```
pipeline/
  hotel_pipeline.py            Prefect flow: runs the 12 commands as tasks
  commands/                    One class per step
    ingest_data.py             IngestData                (1.2)
    summary_statistics.py      SummaryStatistics         (1.3)
    check_missing_values.py    CheckMissingValues        (1.3)
    impute_and_clean.py        ImputeAndClean            (1.3)
    normalize_data.py          NormalizeData             (1.3)
    correlation_analysis.py    CorrelationAnalysis       (1.4)
    binning.py                 Binning                   (1.4)
    univariate_analysis.py     UnivariateAnalysis        (1.4)
    bivariate_analysis.py      BivariateAnalysis         (1.4)
    encode_data.py             EncodeData                (1.4)
    feature_importance.py      FeatureImportance         (1.4)
    publish_run_summary.py     PublishRunSummary         (1.5)
  utils/
    pipeline_context.py        PipelineContext: settings, data passed between steps, trace() logging
    helper.py                  Helper: markdown tables, cancel rate, Cramér's V, chart saving
deploy.py                      Deployment 'hotel-every-2-min' (interval schedule, 120 s)
api/
  prefect_api_client.py        Runs the API commands, prints application details, PASS/FAIL per status code
  commands/                    GetFlowDetails, GetDeploymentDetails, GetFlowRuns, GetTaskRuns, GetRunLogs,
                               GetArtifacts, GetRunCounts, TriggerFlowRun, ValidateUnknownDeployment
  utils/api_context.py         ApiContext: connection, results, request/response log
  postman_collection.json      Same API calls as a Postman collection with status-code tests
outputs/                       Charts, processed data (.csv.gz), last_run_summary.json (regenerated every run)
docs/api_samples/              Sample request/response JSON for the report
```

## Mapping to the assignment

| Activity | Where |
|---|---|
| 1.1 Business understanding | This README / report §1 |
| 1.2 Ingestion | `IngestData` (task retries; drops post-outcome leakage columns) |
| 1.3 Summary stats, dtypes, missing values, imputation (median / "Unknown" / flags), cleaning, normalisation (Min-Max + Z-score) | `SummaryStatistics`, `CheckMissingValues`, `ImputeAndClean`, `NormalizeData` |
| 1.4 Correlation (Pearson, Spearman), categorical association (Cramér's V, χ²), binning, encoding, feature importance (Random Forest + mutual information), univariate & bivariate charts | `CorrelationAnalysis`, `Binning`, `EncodeData`, `FeatureImportance`, `UnivariateAnalysis`, `BivariateAnalysis` |
| 1.5 Automation, schedule every 2 min, logging, cloud dashboard | `deploy.py`; `PipelineContext.trace()` logs every step to Prefect; `PublishRunSummary` + artifacts on the dashboard |
| 3.1/3.2 App details via built-in APIs | `api/prefect_api_client.py` + `api/commands` – flow, deployment + schedule, run history, task runs, logs, artifacts |
| 3.3 API testing | Postman collection (tests for 200/201/404/401) + PASS/FAIL checks in `ApiContext.call()` |

## Run it

```bash
pip install -r requirements.txt

# 1. Connect to Prefect Cloud (free account at app.prefect.cloud)
prefect cloud login          # paste API key, pick workspace

# 2. One-off test run (~30 s)
python pipeline/hotel_pipeline.py

# 3. Schedule every 2 minutes (keep this terminal open)
python deploy.py

# 4. In a second terminal: query the app through the API
python api/prefect_api_client.py --trigger --save
```

On Prefect Cloud, look at **Runs** (a new run every 2 min, timeline of the 12 tasks), **Deployments → hotel-every-2-min** (schedule), **Artifacts** (summary stats, missing values, correlations, feature importance, run summary) and each run's **Logs** tab.

**Postman:** import `api/postman_collection.json`, set `api_url` to `https://api.prefect.cloud/api/accounts/<ACCOUNT_ID>/workspaces/<WORKSPACE_ID>` (shown by `prefect config view`) and `api_key`, then run requests in order or use *Run collection*.

To run with no cloud account (for development): `prefect server start`, then `prefect config set PREFECT_API_URL=http://127.0.0.1:4200/api`.

## Key findings (from the pipeline)

- Missing values: company 94.3%, agent 13.7%, country 0.4%, children 4 rows. company/agent became has_company/has_agent flags, country → "Unknown", children → median. 181 invalid bookings removed (0 guests or negative rate); 120 extreme rates capped.
- Lead time is the strongest numeric driver (r = 0.29): 9.6% of bookings made within a week are cancelled vs 67.7% of those made over a year ahead.
- Deposit type has the strongest association (Cramér's V 0.48). Non-refundable bookings show a 99.4% cancellation rate – a known quirk of this dataset (mostly bulk group/agent bookings from Portugal), worth flagging rather than reading as "deposits cause cancellations".
- City hotel 41.8% vs resort 27.8%; repeat guests 14.7% vs 37.8% for new guests; guests with special requests or parking cancel far less.
- `reservation_status` and `reservation_status_date` are dropped at ingestion because they record the outcome itself.

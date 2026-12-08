"""
Hotel booking cancellations - DataOps pipeline (Prefect 3)

Business problem
----------------
About 37% of bookings at a city hotel and a resort hotel in Portugal are
cancelled. Every late cancellation is a room that may go unsold, so the hotel
wants to understand which bookings are likely to be cancelled, in order to set
overbooking levels and decide when to ask for a non-refundable deposit.

Each step is a command class (pipeline/commands) with can_execute() and
execute(). The flow below runs every command as a Prefect task, so each step
shows up separately on the Prefect Cloud dashboard with its own state and logs.

  1.2  IngestData
  1.3  SummaryStatistics, CheckMissingValues, ImputeAndClean, NormalizeData
  1.4  CorrelationAnalysis, Binning, UnivariateAnalysis, BivariateAnalysis,
       EncodeData, FeatureImportance
  1.5  PublishRunSummary (+ schedule in deploy.py)
"""

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from prefect import flow, task
from prefect.cache_policies import NO_CACHE

from pipeline.commands.binning import Binning
from pipeline.commands.bivariate_analysis import BivariateAnalysis
from pipeline.commands.check_missing_values import CheckMissingValues
from pipeline.commands.correlation_analysis import CorrelationAnalysis
from pipeline.commands.encode_data import EncodeData
from pipeline.commands.feature_importance import FeatureImportance
from pipeline.commands.impute_and_clean import ImputeAndClean
from pipeline.commands.ingest_data import IngestData
from pipeline.commands.normalize_data import NormalizeData
from pipeline.commands.publish_run_summary import PublishRunSummary
from pipeline.commands.summary_statistics import SummaryStatistics
from pipeline.commands.univariate_analysis import UnivariateAnalysis
from pipeline.utils.pipeline_context import PipelineContext


def run_command(command):
    """
    Run the command if it can execute, otherwise stop the pipeline
    """
    if command.can_execute():
        command.execute()
    else:
        raise Exception(f"{type(command).__name__} cannot execute - required input is missing")


@task(name="ingest-data", retries=2, retry_delay_seconds=10, cache_policy=NO_CACHE)
def ingest_data(context):
    run_command(IngestData(context))


@task(name="summary-statistics", cache_policy=NO_CACHE)
def summary_statistics(context):
    run_command(SummaryStatistics(context))


@task(name="check-missing-values", cache_policy=NO_CACHE)
def check_missing_values(context):
    run_command(CheckMissingValues(context))


@task(name="impute-and-clean", cache_policy=NO_CACHE)
def impute_and_clean(context):
    run_command(ImputeAndClean(context))


@task(name="normalize-data", cache_policy=NO_CACHE)
def normalize_data(context):
    run_command(NormalizeData(context))


@task(name="correlation-analysis", cache_policy=NO_CACHE)
def correlation_analysis(context):
    run_command(CorrelationAnalysis(context))


@task(name="binning", cache_policy=NO_CACHE)
def binning(context):
    run_command(Binning(context))


@task(name="univariate-analysis", cache_policy=NO_CACHE)
def univariate_analysis(context):
    run_command(UnivariateAnalysis(context))


@task(name="bivariate-analysis", cache_policy=NO_CACHE)
def bivariate_analysis(context):
    run_command(BivariateAnalysis(context))


@task(name="encoding", cache_policy=NO_CACHE)
def encode_data(context):
    run_command(EncodeData(context))


@task(name="feature-importance", cache_policy=NO_CACHE)
def feature_importance(context):
    run_command(FeatureImportance(context))


@task(name="publish-run-summary", cache_policy=NO_CACHE)
def publish_run_summary(context, started_on):
    run_command(PublishRunSummary(context, started_on))


@flow(name="hotel-cancellation-dataops-pipeline", log_prints=True)
def hotel_pipeline(source: str = "auto") -> dict:
    """
    Main flow - runs all steps in order
    """
    started_on = datetime.now(timezone.utc)
    context = PipelineContext(source=source)
    context.trace("=== Hotel cancellation DataOps pipeline started ===")

    # 1.2 ingestion
    ingest_data(context)

    # 1.3 pre-processing
    summary_statistics(context)
    check_missing_values(context)
    impute_and_clean(context)
    normalize_data(context)

    # 1.4 EDA
    correlation_analysis(context)
    binning(context)
    univariate_analysis(context)
    bivariate_analysis(context)
    encode_data(context)
    feature_importance(context)

    # 1.5 publish results
    publish_run_summary(context, started_on)

    context.trace("=== Hotel cancellation DataOps pipeline finished ===")
    return context.RunSummary


if __name__ == "__main__":
    hotel_pipeline()

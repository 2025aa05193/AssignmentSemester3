import json
from datetime import datetime, timezone

from prefect.artifacts import create_markdown_artifact

from pipeline.utils.pipeline_context import PipelineContext


class PublishRunSummary:
    """
    1.5 Save processed data and publish the run summary to the Prefect dashboard
    """

    def __init__(self, context: PipelineContext, started_on):
        self.Context = context
        self.StartedOn = started_on

    def can_execute(self):
        """
        Can execute method - all previous steps must have produced their output
        """
        if (self.Context.CleanData is not None and self.Context.EncodedData is not None
                and self.Context.FeatureImportance is not None and self.Context.Correlation is not None):
            return True
        else:
            return False

    def execute(self):
        """
        Execute method
        """
        self.Context.trace("@@@ PublishRunSummary Start @@@")
        output_dir = PipelineContext.OUTPUT_DIR
        self.Context.NormalisedData.to_csv(output_dir / "processed_normalised.csv.gz", index=False)
        self.Context.EncodedData.to_csv(output_dir / "processed_encoded.csv.gz", index=False)

        summary = {
            "run_finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "duration_seconds": round((datetime.now(timezone.utc) - self.StartedOn).total_seconds(), 2),
            "rows_raw": int(self.Context.RawData.shape[0]),
            "rows_clean": int(self.Context.CleanData.shape[0]),
            "columns_encoded": int(self.Context.EncodedData.shape[1]),
            "missing_values_found": int(self.Context.MissingValues.sum()),
            "cancellation_rate_pct": round(float(self.Context.CleanData[PipelineContext.TARGET].mean() * 100), 2),
            "top_feature": self.Context.FeatureImportance.iloc[0]["feature"],
            "top_categorical_association": self.Context.Correlation["categorical"][0]["feature"],
        }
        (output_dir / "last_run_summary.json").write_text(json.dumps(summary, indent=2))

        create_markdown_artifact(
            key="hotel-run-summary",
            markdown="# Hotel cancellation pipeline - run summary\n\n"
            + "\n".join(f"- **{key}**: {value}" for key, value in summary.items()),
            description="Key metrics of the latest pipeline run",
        )
        self.Context.RunSummary = summary
        self.Context.trace(f"Run summary: {summary}")
        self.Context.trace("@@@ PublishRunSummary End @@@")

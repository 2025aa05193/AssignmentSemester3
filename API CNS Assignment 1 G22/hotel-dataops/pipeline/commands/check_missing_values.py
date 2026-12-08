from prefect.artifacts import create_table_artifact

from pipeline.utils.pipeline_context import PipelineContext


class CheckMissingValues:
    """
    1.3 Check missing values in each column
    """

    def __init__(self, context: PipelineContext):
        self.Context = context

    def can_execute(self):
        """
        Can execute method - raw data must be loaded
        """
        if self.Context.RawData is not None:
            return True
        else:
            return False

    def execute(self):
        """
        Execute method
        """
        self.Context.trace("@@@ CheckMissingValues Start @@@")
        data = self.Context.RawData
        missing = data.isna().sum()
        missing = missing[missing > 0].sort_values(ascending=False)

        if missing.empty:
            self.Context.trace("No missing values found")
        else:
            report = missing.to_frame("missing")
            report["pct"] = (missing / len(data) * 100).round(2)
            self.Context.warn(f"Missing values found:\n{report.to_string()}")

        table = []
        for column_name, count in missing.items():
            table.append({"column": column_name, "missing": int(count), "pct": round(count / len(data) * 100, 2)})
        if len(table) == 0:
            table.append({"column": "-", "missing": 0, "pct": 0})

        create_table_artifact(key="hotel-missing-values", table=table,
                              description="Missing values per column (before imputation)")
        self.Context.MissingValues = missing
        self.Context.trace("@@@ CheckMissingValues End @@@")

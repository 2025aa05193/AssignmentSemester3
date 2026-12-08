from prefect.artifacts import create_markdown_artifact

from pipeline.utils.helper import Helper
from pipeline.utils.pipeline_context import PipelineContext


class SummaryStatistics:
    """
    1.3 Display summary statistics and data types
    """

    def __init__(self, context: PipelineContext):
        self.Context = context
        self.Helper = Helper()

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
        self.Context.trace("@@@ SummaryStatistics Start @@@")
        data = self.Context.RawData
        summary = data.select_dtypes(include="number").describe().T.round(2)
        data_types = data.dtypes.astype(str)

        self.Context.trace(f"Summary statistics:\n{summary.to_string()}")
        self.Context.trace(f"Data types: {data_types.value_counts().to_dict()}")
        self.Context.trace(f"Column dtypes:\n{data_types.to_string()}")

        create_markdown_artifact(
            key="hotel-summary-stats",
            markdown="## Summary statistics (numeric)\n\n" + self.Helper.get_markdown_table(summary)
            + "\n\n## Data types\n\n" + self.Helper.get_markdown_table(data_types.to_frame("dtype")),
            description="Summary statistics and data types of the hotel bookings dataset",
        )
        self.Context.trace("@@@ SummaryStatistics End @@@")

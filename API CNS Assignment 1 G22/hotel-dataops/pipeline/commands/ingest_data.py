import pandas as pd

from pipeline.utils.pipeline_context import PipelineContext


class IngestData:
    """
    1.2 Data ingestion - read the hotel bookings dataset
    """

    def __init__(self, context: PipelineContext):
        self.Context = context

    def can_execute(self):
        """
        Can execute method - local file must exist or source must be url
        """
        if self.Context.Source == "url":
            return True
        elif PipelineContext.LOCAL_DATA.exists():
            return True
        else:
            return False

    def execute(self):
        """
        Execute method
        """
        self.Context.trace("@@@ IngestData Start @@@")
        if self.Context.Source == "url":
            self.Context.trace(f"Downloading dataset from {PipelineContext.DATA_URL}")
            data = pd.read_csv(PipelineContext.DATA_URL, na_values=["NULL"])
        else:
            self.Context.trace(f"Reading dataset from {PipelineContext.LOCAL_DATA}")
            data = pd.read_csv(PipelineContext.LOCAL_DATA, na_values=["NULL"])

        self.Context.trace(f"Ingested {data.shape[0]} bookings x {data.shape[1]} columns")
        data = data.drop(columns=PipelineContext.LEAKAGE_COLS)
        self.Context.trace(f"Dropped post-outcome (leakage) columns: {PipelineContext.LEAKAGE_COLS}")

        self.Context.RawData = data
        self.Context.trace("@@@ IngestData End @@@")

from sklearn.preprocessing import MinMaxScaler, StandardScaler

from pipeline.utils.pipeline_context import PipelineContext


class NormalizeData:
    """
    1.3 Normalise numeric columns (Min-Max and Z-score)
    """

    def __init__(self, context: PipelineContext):
        self.Context = context

    def can_execute(self):
        """
        Can execute method - clean data must be available
        """
        if self.Context.CleanData is not None:
            return True
        else:
            return False

    def execute(self):
        """
        Execute method
        """
        self.Context.trace("@@@ NormalizeData Start @@@")
        numeric_cols = PipelineContext.NUMERIC_COLS
        minmax_cols = [f"{c}_minmax" for c in numeric_cols]
        zscore_cols = [f"{c}_z" for c in numeric_cols]

        data = self.Context.CleanData.copy()
        data[minmax_cols] = MinMaxScaler().fit_transform(self.Context.CleanData[numeric_cols])
        data[zscore_cols] = StandardScaler().fit_transform(self.Context.CleanData[numeric_cols])

        self.Context.trace(f"Applied Min-Max scaling [0,1] and Z-score standardisation to {numeric_cols}")
        self.Context.trace("Normalised ranges:\n" + data[minmax_cols[:4]].agg(["min", "max", "mean"]).round(3).to_string())

        self.Context.NormalisedData = data
        self.Context.trace("@@@ NormalizeData End @@@")

import pandas as pd

from pipeline.utils.pipeline_context import PipelineContext


class EncodeData:
    """
    1.4 Encode categorical columns (label, ordinal and one-hot)
    """

    def __init__(self, context: PipelineContext):
        self.Context = context

    def can_execute(self):
        """
        Can execute method - normalised data must be available
        """
        if self.Context.NormalisedData is not None:
            return True
        else:
            return False

    def execute(self):
        """
        Execute method
        """
        self.Context.trace("@@@ EncodeData Start @@@")
        data = self.Context.NormalisedData.copy()

        # high-cardinality country -> top 10 + 'Other' before one-hot
        top_countries = data["country"].value_counts().head(10).index
        data["country"] = data["country"].where(data["country"].isin(top_countries), "Other")

        # month name -> ordinal number
        month_numbers = {}
        for index, month in enumerate(PipelineContext.MONTHS):
            month_numbers[month] = index + 1
        data["arrival_month_num"] = data["arrival_date_month"].map(month_numbers)
        data = data.drop(columns=["arrival_date_month"])

        # binary label encoding
        data["hotel"] = (data["hotel"] == "City Hotel").astype(int)

        categorical = list(data.select_dtypes(exclude="number").columns)
        data = pd.get_dummies(data, columns=categorical, dtype=int)

        self.Context.trace("Label-encoded 'hotel' (City=1), ordinal-encoded arrival month, grouped country to top 10 + Other")
        self.Context.trace(f"One-hot encoded {len(categorical)} categorical columns {categorical} -> {data.shape[1]} total columns")
        self.Context.EncodedData = data
        self.Context.trace("@@@ EncodeData End @@@")

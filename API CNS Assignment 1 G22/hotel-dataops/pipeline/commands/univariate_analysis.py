import matplotlib.pyplot as plt
import seaborn as sns

from pipeline.utils.helper import Helper
from pipeline.utils.pipeline_context import PipelineContext


class UnivariateAnalysis:
    """
    1.4 Univariate charts: distributions and counts
    """

    def __init__(self, context: PipelineContext):
        self.Context = context
        self.Helper = Helper()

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
        self.Context.trace("@@@ UnivariateAnalysis Start @@@")
        data = self.Context.CleanData
        months = PipelineContext.MONTHS

        figure, axes = plt.subplots(2, 3, figsize=(15, 8))
        sns.histplot(data["lead_time"], bins=60, ax=axes[0][0], color=Helper.BLUE)
        axes[0][0].set_title("Lead time (days)")
        sns.histplot(data["adr"], bins=60, kde=True, ax=axes[0][1], color=Helper.BLUE)
        axes[0][1].set_title("Average daily rate (EUR)")
        sns.histplot(data.loc[data["total_nights"] <= 21, "total_nights"], discrete=True, ax=axes[0][2], color=Helper.BLUE)
        axes[0][2].set_title("Total nights (<= 21)")
        sns.countplot(x=data[PipelineContext.TARGET].map({0: "Kept", 1: "Cancelled"}), ax=axes[1][0], color=Helper.BLUE)
        axes[1][0].set_title("Booking outcome")
        sns.countplot(x=data["market_segment"], order=data["market_segment"].value_counts().index, ax=axes[1][1], color=Helper.BLUE)
        axes[1][1].set_title("Market segment")
        axes[1][1].tick_params(axis="x", rotation=30)
        sns.countplot(x=data["arrival_date_month"], order=months, ax=axes[1][2], color=Helper.BLUE)
        axes[1][2].set_title("Arrivals by month")
        axes[1][2].set_xticks(range(12), [m[:3] for m in months])
        for ax in axes.flat:
            ax.set_xlabel("")
        self.Helper.save_chart(figure, "univariate.png")

        self.Context.trace(f"Skewness: {data[PipelineContext.NUMERIC_COLS].skew().round(2).to_dict()}")
        self.Context.trace(f"Class balance: {data[PipelineContext.TARGET].value_counts(normalize=True).round(3).to_dict()}")
        self.Context.trace(f"Bookings by hotel: {data['hotel'].value_counts().to_dict()}")
        self.Context.trace("@@@ UnivariateAnalysis End @@@")

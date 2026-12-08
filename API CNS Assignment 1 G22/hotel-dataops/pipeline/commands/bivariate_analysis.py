import matplotlib.pyplot as plt
import seaborn as sns

from pipeline.utils.helper import Helper
from pipeline.utils.pipeline_context import PipelineContext


class BivariateAnalysis:
    """
    1.4 Bivariate charts: each feature against the booking outcome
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
        self.Context.trace("@@@ BivariateAnalysis Start @@@")
        data = self.Context.CleanData
        target = PipelineContext.TARGET
        months = PipelineContext.MONTHS
        chart_data = data.assign(outcome=data[target].map({0: "Kept", 1: "Cancelled"}))
        palette = {"Kept": Helper.LIGHT_BLUE, "Cancelled": Helper.RED}

        figure, axes = plt.subplots(2, 3, figsize=(16, 9))
        sns.boxplot(x="outcome", y="lead_time", data=chart_data, ax=axes[0][0], hue="outcome", palette=palette, legend=False)
        axes[0][0].set_title("Lead time by outcome")
        sns.boxplot(x="outcome", y="adr", data=chart_data, ax=axes[0][1], hue="outcome", palette=palette, legend=False)
        axes[0][1].set_title("ADR by outcome")
        self.Helper.get_cancel_rate(data, "deposit_type").plot.bar(ax=axes[0][2], color=Helper.RED)
        axes[0][2].set_title("Cancellation % by deposit type")
        self.Helper.get_cancel_rate(data, "market_segment").sort_values().plot.barh(ax=axes[1][0], color=Helper.RED)
        axes[1][0].set_title("Cancellation % by market segment")
        monthly = (data.groupby(["arrival_date_month", "hotel"])[target].mean() * 100).unstack().reindex(months)
        monthly.index = [m[:3] for m in months]
        monthly.plot(ax=axes[1][1], marker="o", color=[Helper.BLUE, Helper.RED])
        axes[1][1].set_title("Cancellation % by arrival month and hotel")
        sns.boxplot(x="outcome", y="total_of_special_requests", data=chart_data, ax=axes[1][2], hue="outcome", palette=palette, legend=False)
        axes[1][2].set_title("Special requests by outcome")
        for ax in axes.flat:
            ax.set_xlabel("")
            ax.tick_params(axis="x", rotation=0)
        self.Helper.save_chart(figure, "bivariate.png")

        for column_name in ["hotel", "deposit_type", "is_repeated_guest", "room_changed"]:
            self.Context.trace(f"Cancellation rate (%) by {column_name}: {self.Helper.get_cancel_rate(data, column_name).to_dict()}")
        self.Context.trace("@@@ BivariateAnalysis End @@@")

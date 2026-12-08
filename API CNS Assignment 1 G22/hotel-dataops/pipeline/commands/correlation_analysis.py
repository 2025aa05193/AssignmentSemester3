import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from prefect.artifacts import create_markdown_artifact, create_table_artifact

from pipeline.utils.helper import Helper
from pipeline.utils.pipeline_context import PipelineContext


class CorrelationAnalysis:
    """
    1.4 Correlation between numeric features and association of categorical features with cancellation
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
        self.Context.trace("@@@ CorrelationAnalysis Start @@@")
        data = self.Context.CleanData
        target = PipelineContext.TARGET

        # numeric <-> numeric and numeric <-> target
        columns = PipelineContext.NUMERIC_COLS + [target]
        pearson = data[columns].corr(method="pearson").round(3)
        spearman = data[columns].corr(method="spearman").round(3)
        target_corr = pearson[target].drop(target).sort_values(key=abs, ascending=False)
        self.Context.trace(f"Pearson correlation of numeric features with {target}:\n{target_corr.to_string()}")

        # categorical <-> target
        categorical = []
        for column_name in data.select_dtypes(exclude="number").columns:
            categorical.append({
                "feature": column_name,
                "cramers_v": round(self.Helper.get_cramers_v(data[column_name], data[target]), 4),
                "chi2_p_value": float(f"{self.Helper.get_chi2_p_value(data[column_name], data[target]):.3g}"),
            })
        categorical.sort(key=lambda row: row["cramers_v"], reverse=True)
        self.Context.trace("Categorical association with cancellation (Cramér's V): "
                           + ", ".join(f"{row['feature']}={row['cramers_v']}" for row in categorical))

        self.save_chart(pearson, categorical)

        create_table_artifact(key="hotel-categorical-association", table=categorical,
                              description="Cramér's V and chi-square p-value of each categorical feature vs cancellation")
        create_markdown_artifact(
            key="hotel-correlation",
            markdown="## Pearson correlation with is_canceled\n\n" + self.Helper.get_markdown_table(target_corr.to_frame("pearson_r"))
            + "\n\n## Pearson correlation matrix\n\n" + self.Helper.get_markdown_table(pearson)
            + "\n\n## Spearman correlation matrix\n\n" + self.Helper.get_markdown_table(spearman),
            description="Correlation coefficients",
        )
        self.Context.Correlation = {"target_corr": target_corr.to_dict(), "categorical": categorical}
        self.Context.trace("@@@ CorrelationAnalysis End @@@")

    def save_chart(self, pearson, categorical):
        """
        Heatmap of Pearson correlation + bar chart of Cramer's V
        """
        figure, axes = plt.subplots(1, 2, figsize=(14, 5.5), gridspec_kw={"width_ratios": [1.4, 1]})
        sns.heatmap(pearson, annot=True, fmt=".2f", cmap="RdBu_r", vmin=-1, vmax=1, ax=axes[0], annot_kws={"size": 7})
        axes[0].set_title("Pearson correlation (numeric + target)")
        cramers_v = pd.DataFrame(categorical).set_index("feature")["cramers_v"]
        cramers_v.sort_values().plot.barh(ax=axes[1], color=Helper.BLUE)
        axes[1].set_title("Cramér's V with is_canceled (categorical)")
        self.Helper.save_chart(figure, "correlation.png")

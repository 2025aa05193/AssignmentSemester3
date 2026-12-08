import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from pipeline.utils.pipeline_context import PipelineContext


class Helper:
    """
    Common functions used by the pipeline commands
    """

    BLUE = "#3b6ea5"
    RED = "#c0504d"
    LIGHT_BLUE = "#9bb7d4"

    def get_markdown_table(self, data_frame, max_rows=40):
        """
        Convert data frame to markdown table for Prefect artifacts
        """
        data_frame = data_frame.head(max_rows)
        columns = [str(data_frame.index.name or "")] + [str(c) for c in data_frame.columns]
        lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
        for index, row in data_frame.iterrows():
            values = []
            for value in row:
                if isinstance(value, (float, np.floating)):
                    values.append(f"{value:.4f}")
                else:
                    values.append(str(value))
            lines.append("| " + " | ".join([str(index)] + values) + " |")
        return "\n".join(lines)

    def get_cancel_rate(self, data_frame, column_name):
        """
        Cancellation rate (%) for each value of the column
        """
        return (data_frame.groupby(column_name, observed=True)[PipelineContext.TARGET].mean() * 100).round(2)

    def get_cramers_v(self, column_x, column_y):
        """
        Cramer's V association between two categorical columns (0 = none, 1 = perfect)
        """
        table = pd.crosstab(column_x, column_y)
        chi2 = stats.chi2_contingency(table, correction=False)[0]
        total = table.values.sum()
        rows, cols = table.shape
        return float(np.sqrt((chi2 / total) / max(1, min(rows - 1, cols - 1))))

    def get_chi2_p_value(self, column_x, column_y):
        """
        Chi-square test p-value between two categorical columns
        """
        return float(stats.chi2_contingency(pd.crosstab(column_x, column_y))[1])

    def save_chart(self, figure, file_name):
        """
        Save chart to the outputs/charts folder and close it
        """
        path = PipelineContext.CHART_DIR / file_name
        figure.tight_layout()
        figure.savefig(path, dpi=110)
        plt.close(figure)
        return str(path)

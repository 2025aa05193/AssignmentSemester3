import pandas as pd
from prefect.artifacts import create_table_artifact

from pipeline.utils.helper import Helper
from pipeline.utils.pipeline_context import PipelineContext


class Binning:
    """
    1.4 Bin lead time, ADR and stay length and calculate the cancellation rate per bin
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
        self.Context.trace("@@@ Binning Start @@@")
        data = self.Context.CleanData.copy()
        data["lead_time_bin"] = pd.cut(data["lead_time"], bins=[-1, 7, 30, 90, 180, 365, 10000],
                                       labels=["0-7d", "8-30d", "31-90d", "91-180d", "181-365d", ">1y"])
        data["adr_bin"] = pd.qcut(data["adr"], q=4, labels=["Budget", "Standard", "Premium", "Luxury"])
        data["stay_length_bin"] = pd.cut(data["total_nights"], bins=[-1, 1, 3, 7, 14, 100],
                                         labels=["0-1n", "2-3n", "4-7n", "8-14n", ">14n"])

        for column_name in ["lead_time_bin", "adr_bin", "stay_length_bin"]:
            self.Context.trace(f"Cancellation rate (%) by {column_name}:\n{self.Helper.get_cancel_rate(data, column_name).to_string()}")

        table = []
        for bin_name, rate in self.Helper.get_cancel_rate(data, "lead_time_bin").items():
            table.append({"lead_time_bin": str(bin_name),
                          "bookings": int((data["lead_time_bin"] == bin_name).sum()),
                          "cancel_rate_pct": float(rate)})
        create_table_artifact(key="hotel-cancel-rate-by-lead-time", table=table,
                              description="Cancellation rate by lead-time bin")
        self.Context.trace("@@@ Binning End @@@")

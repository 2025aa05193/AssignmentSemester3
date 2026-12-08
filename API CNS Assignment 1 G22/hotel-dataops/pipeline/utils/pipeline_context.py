import os
from pathlib import Path

from prefect import get_run_logger


class PipelineContext:
    """
    Shared context passed to every command of the pipeline.
    Holds the settings, the data produced by each step and the logging switch.
    """

    BASE_DIR = Path(__file__).resolve().parent.parent.parent
    LOCAL_DATA = BASE_DIR / "data" / "hotel_bookings.csv"
    DATA_URL = os.getenv(
        "HOTEL_DATA_URL",
        "https://raw.githubusercontent.com/rfordatascience/tidytuesday/master/data/2020/2020-02-11/hotels.csv",
    )
    OUTPUT_DIR = Path(os.getenv("HOTEL_OUTPUT_DIR", BASE_DIR / "outputs"))
    CHART_DIR = OUTPUT_DIR / "charts"

    TARGET = "is_canceled"
    # Columns recorded after the outcome is known -> would leak the answer into the analysis
    LEAKAGE_COLS = ["reservation_status", "reservation_status_date"]
    NUMERIC_COLS = ["lead_time", "adr", "total_nights", "total_guests", "booking_changes",
                    "previous_cancellations", "days_in_waiting_list", "total_of_special_requests",
                    "required_car_parking_spaces"]
    MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
              "September", "October", "November", "December"]
    SAMPLE_FOR_MODEL = 40000  # rows used for feature importance, keeps each run well under 2 minutes

    def __init__(self, source="auto", is_write_log=True):
        self.Source = source
        self.IsWriteLog = is_write_log

        # data produced by the steps
        self.RawData = None
        self.MissingValues = None
        self.CleanData = None
        self.NormalisedData = None
        self.EncodedData = None
        self.Correlation = None
        self.FeatureImportance = None
        self.RunSummary = None

        self.CHART_DIR.mkdir(parents=True, exist_ok=True)

    def trace(self, message):
        """
        Write message to the Prefect run log (shown on the Prefect Cloud dashboard)
        """
        if self.IsWriteLog:
            get_run_logger().info(message)

    def warn(self, message):
        """
        Write warning to the Prefect run log
        """
        get_run_logger().warning(message)

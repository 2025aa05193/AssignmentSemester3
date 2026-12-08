from pipeline.utils.pipeline_context import PipelineContext


class ImputeAndClean:
    """
    1.3 Impute missing values, remove invalid bookings and add derived columns
    """

    def __init__(self, context: PipelineContext):
        self.Context = context

    def can_execute(self):
        """
        Can execute method - raw data and missing value report must be available
        """
        if self.Context.RawData is not None and self.Context.MissingValues is not None:
            return True
        else:
            return False

    def execute(self):
        """
        Execute method
        """
        self.Context.trace("@@@ ImputeAndClean Start @@@")
        data = self.Context.RawData.copy()
        row_count = len(data)

        data = self.replace_ids_with_flags(data)
        data = self.impute_numeric(data)
        data = self.impute_country(data)
        data = self.add_derived_columns(data)
        data = self.remove_invalid_bookings(data)
        data = self.cap_adr(data)
        data = self.add_room_changed(data)

        self.Context.trace(f"Rows: {row_count} -> {len(data)}; remaining missing values: {int(data.isna().sum().sum())}")
        self.Context.CleanData = data.reset_index(drop=True)
        self.Context.trace("@@@ ImputeAndClean End @@@")

    def replace_ids_with_flags(self, data):
        """
        company (~94% empty) and agent (~14% empty): missing means "booked without one",
        so keep the information as flags instead of inventing IDs
        """
        data["has_company"] = data["company"].notna().astype(int)
        data["has_agent"] = data["agent"].notna().astype(int)
        data = data.drop(columns=["company", "agent"])
        self.Context.trace("company (94% missing) and agent (14% missing) converted to has_company / has_agent flags")
        return data

    def impute_numeric(self, data):
        """
        Numeric columns: impute with median
        """
        for column_name in data.select_dtypes(include="number").columns:
            missing_count = data[column_name].isna().sum()
            if missing_count > 0:
                median_value = data[column_name].median()
                data[column_name] = data[column_name].fillna(median_value)
                self.Context.trace(f"Imputed {missing_count} missing values in numeric column '{column_name}' with median={median_value}")
        return data

    def impute_country(self, data):
        """
        Categorical column country: impute with 'Unknown'
        """
        missing_count = data["country"].isna().sum()
        data["country"] = data["country"].fillna("Unknown")
        self.Context.trace(f"Imputed {missing_count} missing values in 'country' with 'Unknown'")
        return data

    def add_derived_columns(self, data):
        """
        total_guests and total_nights
        """
        data["total_guests"] = data["adults"] + data["children"] + data["babies"]
        data["total_nights"] = data["stays_in_weekend_nights"] + data["stays_in_week_nights"]
        return data

    def add_room_changed(self, data):
        """
        room_changed = assigned room differs from the reserved one
        """
        data["room_changed"] = (data["reserved_room_type"] != data["assigned_room_type"]).astype(int)
        return data

    def remove_invalid_bookings(self, data):
        """
        Remove bookings with 0 guests or negative ADR
        """
        invalid = (data["total_guests"] == 0) | (data["adr"] < 0)
        self.Context.trace(f"Removed {int(invalid.sum())} invalid bookings (0 guests or negative ADR)")
        return data[~invalid]

    def cap_adr(self, data):
        """
        Cap extreme ADR values at the 99.9th percentile
        """
        cap_value = data["adr"].quantile(0.999)
        capped_count = int((data["adr"] > cap_value).sum())
        data["adr"] = data["adr"].clip(upper=cap_value)
        self.Context.trace(f"Capped {capped_count} extreme ADR values at the 99.9th percentile ({cap_value:.2f})")
        return data

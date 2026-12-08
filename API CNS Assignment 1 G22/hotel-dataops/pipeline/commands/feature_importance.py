import matplotlib.pyplot as plt
import pandas as pd
from prefect.artifacts import create_table_artifact
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import mutual_info_classif

from pipeline.utils.helper import Helper
from pipeline.utils.pipeline_context import PipelineContext


class FeatureImportance:
    """
    1.4 Feature importance with Random Forest and mutual information
    """

    def __init__(self, context: PipelineContext):
        self.Context = context
        self.Helper = Helper()

    def can_execute(self):
        """
        Can execute method - encoded data must be available
        """
        if self.Context.EncodedData is not None:
            return True
        else:
            return False

    def execute(self):
        """
        Execute method
        """
        self.Context.trace("@@@ FeatureImportance Start @@@")
        encoded = self.Context.EncodedData

        # scaled copies are duplicates of the original columns;
        # assigned_room_type is only final at check-in, so it is left out (room_changed is kept as a flag)
        drop_columns = []
        for column_name in encoded.columns:
            if column_name.endswith("_minmax") or column_name.endswith("_z") or column_name.startswith("assigned_room_type_"):
                drop_columns.append(column_name)

        sample = encoded.sample(n=min(PipelineContext.SAMPLE_FOR_MODEL, len(encoded)), random_state=42)
        features = sample.drop(columns=[PipelineContext.TARGET] + drop_columns)
        target = sample[PipelineContext.TARGET]

        forest = RandomForestClassifier(n_estimators=150, max_depth=12, random_state=42, n_jobs=-1)
        forest.fit(features, target)
        mutual_info = mutual_info_classif(features, target, random_state=42)

        importance = pd.DataFrame({"feature": features.columns,
                                   "rf_importance": forest.feature_importances_,
                                   "mutual_info": mutual_info})
        importance = importance.sort_values("rf_importance", ascending=False).reset_index(drop=True)
        importance[["rf_importance", "mutual_info"]] = importance[["rf_importance", "mutual_info"]].round(4)

        self.Context.trace(f"Feature importance on a {len(sample)}-row sample, {features.shape[1]} features")
        self.Context.trace(f"Top 15 features (Random Forest):\n{importance.head(15).to_string(index=False)}")

        figure, ax = plt.subplots(figsize=(8, 6))
        top = importance.head(15).iloc[::-1]
        ax.barh(top["feature"], top["rf_importance"], color=Helper.BLUE)
        ax.set_title("Top 15 features - Random Forest importance")
        self.Helper.save_chart(figure, "feature_importance.png")

        create_table_artifact(key="hotel-feature-importance", table=importance.head(15).to_dict("records"),
                              description="Top 15 features by Random Forest importance, with mutual information")
        self.Context.FeatureImportance = importance
        self.Context.trace("@@@ FeatureImportance End @@@")

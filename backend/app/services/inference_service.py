# """
# Loads the trained model + feature pipeline artifacts and runs predictions
# using the real feature engineering (feature_engineering.py) built to match
# training time exactly.

# Expects these files in ml_artifacts/ (copied from
# ml-pipeline/src/models/model_registry/ after running run_pipeline.py):
#     - xgb_model.pkl
#     - label_encoder.pkl
#     - feature_columns.pkl
#     - shap_explainer.pkl
# """

# import joblib
# import numpy as np
# from pathlib import Path
# from functools import lru_cache

# from app.core.config import settings
# from app.services.feature_engineering import build_feature_row


# class InferenceService:
#     def __init__(self, model_dir: Path):
#         self.model_dir = model_dir
#         self.model = None
#         self.label_encoder = None
#         self.feature_columns = None
#         self._load_artifacts()

#     def _load_artifacts(self):
#         try:
#             self.model = joblib.load(self.model_dir / "xgb_model.pkl")
#             self.label_encoder = joblib.load(self.model_dir / "label_encoder.pkl")
#             self.feature_columns = joblib.load(self.model_dir / "feature_columns.pkl")
#         except FileNotFoundError:
#             # Artifacts not trained yet -- API will return a clear error on /predict
#             self.model = None

#     def is_ready(self) -> bool:
#         return self.model is not None

#     def _align_to_training_columns(self, df):
#         for col in self.feature_columns:
#             if col not in df.columns:
#                 df[col] = 0
#         return df[self.feature_columns]

#     def predict(self, current_sample: dict, history_rows: list[dict]):
#         if not self.is_ready():
#             raise RuntimeError(
#                 "Model not trained yet. Run ml-pipeline/run_pipeline.py "
#                 "and copy artifacts into backend/ml_artifacts/"
#             )
#         X_full = build_feature_row(current_sample, history_rows)
#         X = self._align_to_training_columns(X_full.copy())

#         pred_encoded = self.model.predict(X)[0]
#         proba = self.model.predict_proba(X)[0]
#         predicted_class = self.label_encoder.inverse_transform([pred_encoded])[0]
#         confidence = float(np.max(proba))
#         return predicted_class, confidence, X


# @lru_cache
# def get_inference_service() -> InferenceService:
#     return InferenceService(settings.model_dir_path)


import json
import logging
 
import joblib
import numpy as np
from pathlib import Path
from functools import lru_cache
 
from app.core.config import settings
from app.services.feature_engineering import build_feature_row
 
logger = logging.getLogger(__name__)
 
LAB_PARAMS = ("bod", "fecal_coliform", "total_coliform")
LAB_FIELDS = [f"{p}_{s}" for p in LAB_PARAMS for s in ("min", "max")]
DEFAULT_ABSTAIN_THRESHOLD = 0.8
 
 
class InferenceService:
    def __init__(self, model_dir: Path):
        self.model_dir = model_dir
        self.model = None
        self.label_encoder = None
        self.feature_columns = None
        # sensor-only model (tier 3); optional until train_tiers.py has been run
        self.sensor_model = None
        self.sensor_label_encoder = None
        self.sensor_feature_columns = None
        self.abstain_threshold = DEFAULT_ABSTAIN_THRESHOLD
        self._load_artifacts()
        self._load_sensor_artifacts()
 
    def _load_artifacts(self):
        try:
            self.model = joblib.load(self.model_dir / "xgb_model.pkl")
            self.label_encoder = joblib.load(self.model_dir / "label_encoder.pkl")
            self.feature_columns = joblib.load(self.model_dir / "feature_columns.pkl")
        except FileNotFoundError:
            # Artifacts not trained yet -- API will return a clear error on /predict
            self.model = None
 
    def _load_sensor_artifacts(self):
        try:
            self.sensor_model = joblib.load(self.model_dir / "xgb_sensor_model.pkl")
            self.sensor_label_encoder = joblib.load(self.model_dir / "label_encoder_sensor.pkl")
            self.sensor_feature_columns = joblib.load(self.model_dir / "sensor_feature_columns.pkl")
        except FileNotFoundError:
            self.sensor_model = None
            logger.warning("Sensor-only model files not found in %s; samples without lab "
                           "values and without lab history cannot be predicted.", self.model_dir)
        cfg_path = self.model_dir / "tier_config.json"
        if cfg_path.exists():
            try:
                with open(cfg_path, encoding="utf-8") as f:
                    self.abstain_threshold = float(
                        json.load(f).get("abstain_threshold", DEFAULT_ABSTAIN_THRESHOLD))
            except Exception:
                logger.warning("Could not read tier_config.json; using default threshold")
 
    def is_ready(self) -> bool:
        return self.model is not None
 
    def sensor_ready(self) -> bool:
        return self.sensor_model is not None
 
    def _align_to_training_columns(self, df):
        for col in self.feature_columns:
            if col not in df.columns:
                df[col] = 0
        # training used fillna(0) on the feature matrix, so do the same here
        return df[self.feature_columns].fillna(0)
 
    def predict(self, current_sample: dict, history_rows: list[dict]):
        """Original single-model prediction (full model). Kept unchanged for
        callers that already use it."""
        if not self.is_ready():
            raise RuntimeError(
                "Model not trained yet. Run ml-pipeline/run_pipeline.py "
                "and copy artifacts into backend/ml_artifacts/"
            )
        X_full = build_feature_row(current_sample, history_rows)
        X = self._align_to_training_columns(X_full.copy())
 
        pred_encoded = self.model.predict(X)[0]
        proba = self.model.predict_proba(X)[0]
        predicted_class = self.label_encoder.inverse_transform([pred_encoded])[0]
        confidence = float(np.max(proba))
        return predicted_class, confidence, X
 
    # ------------------------------------------------------------------
    # three-tier inference
    # ------------------------------------------------------------------
    @staticmethod
    def _has_lab(sample: dict) -> bool:
        return all(sample.get(f) is not None for f in LAB_FIELDS)
 
    @staticmethod
    def _latest_lab_row(history_rows: list[dict], year):
        """Most recent EARLIER stored record of this station with all six lab fields."""
        if year is None:
            return None
        candidates = [
            r for r in history_rows
            if r.get("year") is not None and r["year"] < year
            and all(r.get(f) is not None for f in LAB_FIELDS)
        ]
        return max(candidates, key=lambda r: r["year"]) if candidates else None
 
    @staticmethod
    def _result(predicted_class, confidence, tier, lab_source_year, needs_lab_sample, X):
        return {
            "predicted_class": predicted_class,
            "confidence": confidence,
            "tier": tier,
            "lab_source_year": lab_source_year,
            "needs_lab_sample": needs_lab_sample,
            "X_row": X,
        }
 
    def predict_tiered(self, current_sample: dict, history_rows: list[dict]) -> dict:
        """
        Tier 1 'fresh_lab':        the sample has all lab values -> full model.
        Tier 2 'lab_from_history': lab values copied from the station's most recent
                                   earlier record that has them -> full model.
        Tier 3 'sensor_only':      no lab values and no lab history -> sensor-only model;
                                   needs_lab_sample is set when confidence < threshold.
        Stored data is never modified here: copied lab values are used for this prediction only.
        """
        if not self.is_ready():
            raise RuntimeError(
                "Model not trained yet. Run ml-pipeline/run_pipeline.py "
                "and copy artifacts into backend/ml_artifacts/"
            )
 
        if self._has_lab(current_sample):
            cls, conf, X = self.predict(current_sample, history_rows)
            return self._result(cls, conf, "fresh_lab", None, False, X)
 
        if any(current_sample.get(f) is not None for f in LAB_FIELDS):
            logger.warning("Incomplete lab values for station %s (all six min/max fields are "
                           "needed); ignoring them.", current_sample.get("station_id"))
 
        ref = self._latest_lab_row(history_rows, current_sample.get("year"))
        if ref is not None:
            filled = dict(current_sample)
            filled.update({f: ref[f] for f in LAB_FIELDS})
            cls, conf, X = self.predict(filled, history_rows)
            return self._result(cls, conf, "lab_from_history", ref["year"], False, X)
 
        if not self.sensor_ready():
            raise RuntimeError(
                "No lab values and no lab history for this station, and the sensor-only "
                "model files are missing. Run ml-pipeline/train_tiers.py and copy the "
                "files into backend/ml_artifacts/."
            )
        X_full = build_feature_row(current_sample, history_rows)
        X = X_full.copy()
        for col in self.sensor_feature_columns:
            if col not in X.columns:
                X[col] = 0
        X = X[self.sensor_feature_columns].fillna(0)
        pred_encoded = self.sensor_model.predict(X)[0]
        proba = self.sensor_model.predict_proba(X)[0]
        cls = self.sensor_label_encoder.inverse_transform([pred_encoded])[0]
        conf = float(np.max(proba))
        return self._result(cls, conf, "sensor_only", None, conf < self.abstain_threshold, X)
 
 
@lru_cache
def get_inference_service() -> InferenceService:
    return InferenceService(settings.model_dir_path)

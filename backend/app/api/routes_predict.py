# from fastapi import APIRouter, Depends, HTTPException
# from sqlalchemy.orm import Session

# from app.models.schemas import WaterSampleInput, PredictionResponse
# from app.services.inference_service import get_inference_service, InferenceService
# from app.core.parameters import AVAILABLE_PARAMETERS
# from app.db.database import get_db
# from app.db import crud

# import json
# import logging
# from app.services.anomaly_service import compute_anomaly

# logger = logging.getLogger(__name__)

# router = APIRouter(tags=["prediction"])


# def _reading_to_dict(reading) -> dict:
#     """Converts a stored WaterReading ORM row into the plain dict shape
#     feature_engineering.py expects (station_id, year, {param}_min/_max)."""
#     out = {"station_id": reading.station_id, "year": reading.year}
#     for p in AVAILABLE_PARAMETERS:
#         out[f"{p}_min"] = getattr(reading, f"{p}_min")
#         out[f"{p}_max"] = getattr(reading, f"{p}_max")
#     return out


# def _safe_anomaly(sample_dict: dict, history_rows: list[dict]) -> dict:
#     """compute_anomaly was written for samples with every parameter present. Samples without
#     lab values are passed without those keys, and any failure here must not block a prediction."""
#     clean = {k: v for k, v in sample_dict.items() if v is not None}
#     try:
#         return compute_anomaly(clean, history_rows)
#     except Exception as e:  # noqa: BLE001
#         logger.warning("compute_anomaly failed for station %s: %s", sample_dict.get("station_id"), e)
#         return {"is_anomaly": False, "anomalies": []}


# @router.post("/predict", response_model=PredictionResponse)
# def predict(
#     sample: WaterSampleInput,
#     db: Session = Depends(get_db),
#     inference: InferenceService = Depends(get_inference_service),
# ):
#     if not inference.is_ready():
#         raise HTTPException(
#             status_code=503,
#             detail="Model not trained yet. Run the ML pipeline first and copy "
#                    "artifacts into backend/ml_artifacts/.",
#         )

#     prior_readings = crud.get_readings_by_station(db, sample.station_id)
#     history_rows = [
#         _reading_to_dict(r) for r in prior_readings if r.year != sample.year
#     ]
#     sample_dict = sample.model_dump()

#     try:
#         result = inference.predict_tiered(sample_dict, history_rows)
#     except RuntimeError as e:
#         raise HTTPException(status_code=503, detail=str(e))
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=str(e))

#     anomaly = _safe_anomaly(sample_dict, history_rows)

#     # The reading is stored exactly as submitted: lab values copied from history are NOT
#     # written back, so they never get mistaken for measurements later.
#     crud.create_reading(db, {
#         **sample_dict,
#         "predicted_source": result["predicted_class"],
#         "confidence": result["confidence"],
#         "source_type": "dataset",
#         "is_anomaly": anomaly["is_anomaly"],
#         "anomaly_details": json.dumps(anomaly["anomalies"]),
#     })

#     return PredictionResponse(
#         station_id=sample.station_id,
#         year=sample.year,
#         predicted_source=result["predicted_class"],
#         confidence=result["confidence"],
#         tier=result["tier"],
#         lab_source_year=result["lab_source_year"],
#         needs_lab_sample=result["needs_lab_sample"],
#     )

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.models.schemas import WaterSampleInput, PredictionResponse
from app.services.inference_service import get_inference_service, InferenceService
from app.core.parameters import AVAILABLE_PARAMETERS
from app.db.database import get_db
from app.db import crud

import json
import logging
from app.services.anomaly_service import compute_anomaly

logger = logging.getLogger(__name__)

router = APIRouter(tags=["prediction"])


def _reading_to_dict(reading) -> dict:
    """Converts a stored WaterReading ORM row into the plain dict shape
    feature_engineering.py expects (station_id, year, {param}_min/_max)."""
    out = {"station_id": reading.station_id, "year": reading.year}
    for p in AVAILABLE_PARAMETERS:
        out[f"{p}_min"] = getattr(reading, f"{p}_min")
        out[f"{p}_max"] = getattr(reading, f"{p}_max")
    return out


def _safe_anomaly(sample_dict: dict, history_rows: list[dict]) -> dict:
    """compute_anomaly was written for samples with every parameter present. Samples without
    lab values are passed without those keys, and any failure here must not block a prediction."""
    clean = {k: v for k, v in sample_dict.items() if v is not None}
    try:
        return compute_anomaly(clean, history_rows)
    except Exception as e:  # noqa: BLE001
        logger.warning("compute_anomaly failed for station %s: %s", sample_dict.get("station_id"), e)
        return {"is_anomaly": False, "anomalies": []}


@router.post("/predict", response_model=PredictionResponse)
def predict(
    sample: WaterSampleInput,
    db: Session = Depends(get_db),
    inference: InferenceService = Depends(get_inference_service),
):
    if not inference.is_ready():
        raise HTTPException(
            status_code=503,
            detail="Model not trained yet. Run the ML pipeline first and copy "
                   "artifacts into backend/ml_artifacts/.",
        )

    prior_readings = crud.get_readings_by_station(db, sample.station_id)
    history_rows = [
        _reading_to_dict(r) for r in prior_readings if r.year != sample.year
    ]
    sample_dict = sample.model_dump()
    # Station name / coordinates are stored with the reading but are not model inputs
    model_input = {k: v for k, v in sample_dict.items()
                   if k not in ("station_name", "latitude", "longitude")}

    try:
        result = inference.predict_tiered(model_input, history_rows)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    anomaly = _safe_anomaly(model_input, history_rows)

    # The reading is stored exactly as submitted: lab values copied from history are NOT
    # written back, so they never get mistaken for measurements later.
    # Abstained predictions are queued automatically for a lab sample.
    needs_lab = bool(result["needs_lab_sample"])
    crud.create_reading(db, {
        **sample_dict,
        "predicted_source": result["predicted_class"],
        "confidence": result["confidence"],
        "source_type": "dataset",
        "is_anomaly": anomaly["is_anomaly"],
        "anomaly_details": json.dumps(anomaly["anomalies"]),
        "tier": result["tier"],
        "lab_source_year": result["lab_source_year"],
        "needs_lab_sample": needs_lab,
        "lab_status": "pending" if needs_lab else "none",
    })

    return PredictionResponse(
        station_id=sample.station_id,
        year=sample.year,
        predicted_source=result["predicted_class"],
        confidence=result["confidence"],
        tier=result["tier"],
        lab_source_year=result["lab_source_year"],
        needs_lab_sample=result["needs_lab_sample"],
    )
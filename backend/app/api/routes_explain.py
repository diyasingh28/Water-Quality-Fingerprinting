# from fastapi import APIRouter, Depends, HTTPException
# from sqlalchemy.orm import Session

# from app.models.schemas import WaterSampleInput, ExplanationResponse
# from app.services.inference_service import get_inference_service, InferenceService
# from app.services.explanation_service import get_explanation_service, ExplanationService
# from app.api.routes_predict import _reading_to_dict
# from app.db.database import get_db
# from app.db import crud

# router = APIRouter(tags=["explanation"])


# @router.post("/explain", response_model=ExplanationResponse)
# def explain(
#     sample: WaterSampleInput,
#     db: Session = Depends(get_db),
#     inference: InferenceService = Depends(get_inference_service),
#     explanation: ExplanationService = Depends(get_explanation_service),
# ):
#     if not inference.is_ready() or not explanation.is_ready():
#         raise HTTPException(
#             status_code=503,
#             detail="Model/explainer not available yet. Run the ML pipeline first.",
#         )

#     prior_readings = crud.get_readings_by_station(db, sample.station_id)
#     history_rows = [
#         _reading_to_dict(r) for r in prior_readings if r.year != sample.year
#     ]

#     try:
#         predicted_class, confidence, X_row = inference.predict(sample.model_dump(), history_rows)
#         narrative, top_features = explanation.explain(X_row, predicted_class)
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=str(e))

#     return ExplanationResponse(
#         station_id=sample.station_id,
#         predicted_source=predicted_class,
#         narrative=narrative,
#         top_features=top_features,
#     )


# from fastapi import APIRouter, Depends, HTTPException
# from sqlalchemy.orm import Session

# from app.models.schemas import WaterSampleInput, ExplanationResponse
# from app.services.inference_service import get_inference_service, InferenceService
# from app.services.explanation_service import get_explanation_service, ExplanationService
# from app.api.routes_predict import _reading_to_dict
# from app.db.database import get_db
# from app.db import crud
# from app.services.treatment_service import get_recommendations

# router = APIRouter(tags=["explanation"])


# @router.post("/explain", response_model=ExplanationResponse)
# def explain(
#     sample: WaterSampleInput,
#     db: Session = Depends(get_db),
#     inference: InferenceService = Depends(get_inference_service),
#     explanation: ExplanationService = Depends(get_explanation_service),
# ):
#     if not inference.is_ready() or not explanation.is_ready():
#         raise HTTPException(
#             status_code=503,
#             detail="Model/explainer not available yet. Run the ML pipeline first.",
#         )

#     prior_readings = crud.get_readings_by_station(db, sample.station_id)
#     history_rows = [
#         _reading_to_dict(r) for r in prior_readings if r.year != sample.year
#     ]

#     try:
#         predicted_class, confidence, X_row = inference.predict(sample.model_dump(), history_rows)
#         # narrative, top_features, waterfall = explanation.explain(X_row, predicted_class)
#         narrative, top_features, waterfall, sample_values, category_ranges = explanation.explain(X_row, predicted_class)
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=str(e))

#     recommendations = get_recommendations(predicted_class,
#     top_features,
#     sample_values=sample_values,
#     category_ranges=category_ranges,
#     station_name=getattr(sample, "station_name", None) or sample.station_id,)

#     return ExplanationResponse(
#     station_id=sample.station_id,
#     predicted_source=predicted_class,
#     narrative=narrative,
#     top_features=top_features,
#     waterfall=waterfall,
#     sample_values=sample_values,
#     category_ranges=category_ranges,
#     recommendations=recommendations,
# )

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.models.schemas import (WaterSampleInput, ExplanationResponse,
                                TreatmentRecommendations)
from app.services.inference_service import get_inference_service, InferenceService
from app.services.explanation_service import get_explanation_service, ExplanationService
from app.api.routes_predict import _reading_to_dict
from app.db.database import get_db
from app.db import crud
from app.services.treatment_service import get_recommendations

logger = logging.getLogger(__name__)

router = APIRouter(tags=["explanation"])


def _fallback_recommendations(predicted_class: str, station_name: str, reason: str):
    return TreatmentRecommendations(
        predicted_class=predicted_class,
        general_recommendations=[],
        targeted_recommendations=[f"Detailed recommendations are unavailable for this reading ({reason})."],
        station_name=station_name,
    )


@router.post("/explain", response_model=ExplanationResponse)
def explain(
    sample: WaterSampleInput,
    db: Session = Depends(get_db),
    inference: InferenceService = Depends(get_inference_service),
    explanation: ExplanationService = Depends(get_explanation_service),
):
    if not inference.is_ready() or not explanation.is_ready():
        raise HTTPException(
            status_code=503,
            detail="Model/explainer not available yet. Run the ML pipeline first.",
        )

    prior_readings = crud.get_readings_by_station(db, sample.station_id)
    history_rows = [
        _reading_to_dict(r) for r in prior_readings if r.year != sample.year
    ]

    try:
        # Same three-tier logic as /predict, so the explanation matches the model that
        # produced the prediction (full model, or the sensor-only model when no lab values
        # and no lab history exist).
        result = inference.predict_tiered(sample.model_dump(), history_rows)
        predicted_class = result["predicted_class"]
        narrative, top_features, waterfall, sample_values, category_ranges = explanation.explain(
            result["X_row"], predicted_class,
            tier=result["tier"], lab_source_year=result["lab_source_year"],
        )
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    station_name = getattr(sample, "station_name", None) or sample.station_id
    try:
        recommendations = get_recommendations(
            predicted_class,
            top_features,
            sample_values=sample_values,
            category_ranges=category_ranges,
            station_name=station_name,
        )
    except Exception as e:  # noqa: BLE001  (e.g. a lab parameter missing from sample_values)
        logger.warning("get_recommendations failed for station %s (tier %s): %s",
                       sample.station_id, result["tier"], e)
        recommendations = _fallback_recommendations(predicted_class, station_name, type(e).__name__)

    return ExplanationResponse(
        station_id=sample.station_id,
        predicted_source=predicted_class,
        narrative=narrative,
        top_features=top_features,
        waterfall=waterfall,
        sample_values=sample_values,
        category_ranges=category_ranges,
        recommendations=recommendations,
    )
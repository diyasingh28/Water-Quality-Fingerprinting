from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.parameters import AVAILABLE_PARAMETERS
from app.db.database import get_db
from app.services.inference_service import get_inference_service, InferenceService

from app.models.db_models import WaterReading

router = APIRouter(prefix="/lab-queue", tags=["lab-queue"])

# !! These must match the keys in app/core/parameters.py. Fails loudly at
# startup if they don't, instead of silently writing to the wrong columns.
LAB_PARAMS = ["bod", "fecal_coliform", "total_coliform"]
_missing = [p for p in LAB_PARAMS if p not in AVAILABLE_PARAMETERS]
assert not _missing, (
    f"routes_lab_queue.LAB_PARAMS {_missing} not found in AVAILABLE_PARAMETERS "
    f"{list(AVAILABLE_PARAMETERS)} - rename them in LAB_PARAMS."
)


class LabValuesInput(BaseModel):
    bod_min: float = Field(ge=0)
    bod_max: float = Field(ge=0)
    fecal_coliform_min: float = Field(ge=0)
    fecal_coliform_max: float = Field(ge=0)
    total_coliform_min: float = Field(ge=0)
    total_coliform_max: float = Field(ge=0)


def _reading_to_dict(reading) -> dict:
    out = {"station_id": reading.station_id, "year": reading.year}
    for p in AVAILABLE_PARAMETERS:
        out[f"{p}_min"] = getattr(reading, f"{p}_min")
        out[f"{p}_max"] = getattr(reading, f"{p}_max")
    return out


def _queue_item(r: WaterReading) -> dict:
    return {
        "id": r.id,
        "station_id": r.station_id,
        "station_name": r.station_name,
        "year": r.year,
        "status": r.lab_status,
        "confidence": r.confidence,
        "tier": r.tier,
        "predicted_source": r.predicted_source,
        "before": {
            "predicted_source": r.prev_predicted_source,
            "confidence": r.prev_confidence,
            "tier": r.prev_tier,
        } if r.lab_status == "completed" else None,
        "completed_at": r.lab_completed_at.isoformat() if r.lab_completed_at else None,
    }


@router.get("")
def list_queue(status: str | None = None, db: Session = Depends(get_db)):
    """status: 'pending' | 'completed' | omitted (both)."""
    q = db.query(WaterReading).filter(WaterReading.lab_status.in_(["pending", "completed"]))
    if status in ("pending", "completed"):
        q = q.filter(WaterReading.lab_status == status)
    rows = q.order_by(WaterReading.lab_status.desc(), WaterReading.confidence.asc()).all()
    return [_queue_item(r) for r in rows]


@router.post("/{reading_id}/lab-values")
def submit_lab_values(
    reading_id: int,
    lab: LabValuesInput,
    db: Session = Depends(get_db),
    inference: InferenceService = Depends(get_inference_service),
):
    reading = db.query(WaterReading).filter(WaterReading.id == reading_id).first()
    if reading is None:
        raise HTTPException(status_code=404, detail="Reading not found")
    if reading.lab_status != "pending":
        raise HTTPException(status_code=409, detail="This reading is not waiting for a lab sample")
    if lab.bod_min > lab.bod_max or lab.fecal_coliform_min > lab.fecal_coliform_max \
            or lab.total_coliform_min > lab.total_coliform_max:
        raise HTTPException(status_code=422, detail="Each min must be <= its max")

    # Remember the "before" result
    before = {
        "predicted_source": reading.predicted_source,
        "confidence": reading.confidence,
        "tier": reading.tier,
    }

    # These are real measurements, so they are stored on the row
    for p in LAB_PARAMS:
        setattr(reading, f"{p}_min", getattr(lab, f"{p}_min"))
        setattr(reading, f"{p}_max", getattr(lab, f"{p}_max"))

    history_rows = [
        _reading_to_dict(r)
        for r in db.query(WaterReading).filter(WaterReading.station_id == reading.station_id).all()
        if r.id != reading.id and r.year != reading.year
    ]

    try:
        result = inference.predict_tiered(_reading_to_dict(reading), history_rows)
    except Exception as e:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

    reading.prev_predicted_source = before["predicted_source"]
    reading.prev_confidence = before["confidence"]
    reading.prev_tier = before["tier"]
    reading.predicted_source = result["predicted_class"]
    reading.confidence = result["confidence"]
    reading.tier = result["tier"]
    reading.lab_source_year = result["lab_source_year"]
    reading.needs_lab_sample = bool(result["needs_lab_sample"])
    reading.lab_status = "completed"
    reading.lab_completed_at = datetime.utcnow()
    db.commit()
    db.refresh(reading)

    return {
        "id": reading.id,
        "station_id": reading.station_id,
        "year": reading.year,
        "before": before,
        "after": {
            "predicted_source": reading.predicted_source,
            "confidence": reading.confidence,
            "tier": reading.tier,
        },
    }
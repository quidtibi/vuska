from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from typing import List, Optional
from sqlalchemy import func
from datetime import timezone
from ..database import get_db
from ..schemas import station as station_schemas
from ..models.station import Station
from ..models.measurement import Measurement
from ..exceptions import NotFoundError
from ..measurements_database import ensure_measurements_db_exists, get_measurements_session_maker

router = APIRouter(prefix="/stations", tags=["stations"])

# Support both /stations and /stations/ to avoid redirect 307
@router.get("", response_model=List[station_schemas.Station], include_in_schema=False)
@router.get("/", response_model=List[station_schemas.Station])
async def list_stations(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    abilitata: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    """Lista tutte le stazioni"""
    query = db.query(Station)

    if abilitata is not None:
        query = query.filter(Station.abilitata == abilitata)

    stations = query.offset(skip).limit(limit).all()
    _attach_last_measurement(stations)
    return stations

@router.get("/{station_identifier}", response_model=station_schemas.Station)
async def get_station(
    station_identifier: str,
    db: Session = Depends(get_db)
):
    """
    Dettagli di una stazione specifica.

    Supporta sia ID numerico che slug:
    - GET /stations/1 (ID numerico)
    - GET /stations/monte-gargano (slug)
    """
    station = None

    # Prova prima come ID numerico
    if station_identifier.isdigit():
        station_id = int(station_identifier)
        station = db.query(Station).filter(Station.id == station_id).first()

    # Se non trovato, prova come slug
    if not station:
        station = db.query(Station).filter(Station.slug == station_identifier).first()

    if not station:
        raise NotFoundError(f"Stazione '{station_identifier}' non trovata")

    _attach_last_measurement([station])
    return station


def _attach_last_measurement(stations: list[Station]) -> None:
    """
    Popola l'attributo last_measurement_at per le stazioni fornite.
    """
    if not stations:
        return

    ensure_measurements_db_exists()
    MeasurementsSessionLocal = get_measurements_session_maker()
    measurements_db = MeasurementsSessionLocal()

    try:
        station_ids = [s.id for s in stations]
        rows = measurements_db.query(
            Measurement.station_id,
            func.max(Measurement.timestamp)
        ).filter(
            Measurement.station_id.in_(station_ids)
        ).group_by(
            Measurement.station_id
        ).all()

        ts_by_station = {sid: ts for sid, ts in rows}

        for s in stations:
            ts = ts_by_station.get(s.id)
            if ts:
                ts = ts.replace(tzinfo=timezone.utc)
            setattr(s, "last_measurement_at", ts)
    finally:
        measurements_db.close()

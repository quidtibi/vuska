from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime, timedelta
from ..database import get_db
from ..services import ConsolidationService
from ..exceptions import NotFoundError
from ..security import require_root
from ..models import User
from ..yearly_database import list_available_years

router = APIRouter(prefix="/consolidation", tags=["consolidation"])

@router.post("/station/{station_id}")
async def consolidate_station(
    station_id: int,
    start_date: Optional[datetime] = Query(None, description="Data inizio (default: ieri a mezzanotte)"),
    end_date: Optional[datetime] = Query(None, description="Data fine (default: oggi a mezzanotte)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_root)
):
    """
    Consolida i dati di una stazione a cascata per tutti gli intervalli.
    measurements → 5min → 1h → 12h → 1day → 1month

    Se start_date e end_date non sono specificati, consolida l'ultimo giorno completo.
    """
    # Default: ultimo giorno completo (da ieri a mezzanotte a oggi a mezzanotte)
    if not end_date:
        end_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    if not start_date:
        start_date = end_date - timedelta(days=1)

    try:
        results = ConsolidationService.consolidate_station_cascade(
            db, station_id, start_date, end_date
        )
        return {
            "status": "success",
            "message": f"Consolidamento completato per stazione {station_id}",
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "results": results
        }
    except Exception as e:
        raise NotFoundError(str(e))

@router.post("/all-stations")
async def consolidate_all_stations(
    start_date: Optional[datetime] = Query(None, description="Data inizio (default: ieri a mezzanotte)"),
    end_date: Optional[datetime] = Query(None, description="Data fine (default: oggi a mezzanotte)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_root)
):
    """
    Consolida i dati di TUTTE le stazioni abilitate.
    Utile per esecuzione notturna batch.
    """
    from ..models import Station

    # Default: ultimo giorno completo
    if not end_date:
        end_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    if not start_date:
        start_date = end_date - timedelta(days=1)

    # Trova tutte le stazioni abilitate
    stations = db.query(Station).filter(Station.abilitata == True).all()

    all_results = []
    errors = []

    for station in stations:
        try:
            result = ConsolidationService.consolidate_station_cascade(
                db, station.id, start_date, end_date
            )
            all_results.append(result)
        except Exception as e:
            errors.append({
                "station_id": station.id,
                "station_name": station.nome,
                "error": str(e)
            })

    return {
        "status": "completed",
        "message": f"Consolidamento completato per {len(all_results)} stazioni",
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "stations_processed": len(all_results),
        "stations_failed": len(errors),
        "results": all_results,
        "errors": errors if errors else None
    }

@router.post("/cleanup")
async def cleanup_old_data(
    retention_days_measurements: int = Query(30, description="Giorni di retention per measurements raw (-1 = mantieni per sempre)"),
    retention_days_5min: int = Query(180, description="Giorni di retention per consolidated 5min (-1 = mantieni per sempre)"),
    retention_days_1h: int = Query(730, description="Giorni di retention per consolidated 1h (-1 = mantieni per sempre)"),
    retention_days_12h: int = Query(730, description="Giorni di retention per consolidated 12h (-1 = mantieni per sempre)"),
    retention_days_1day: int = Query(-1, description="Giorni di retention per consolidated 1day (-1 = mantieni per sempre)"),
    retention_days_1month: int = Query(-1, description="Giorni di retention per consolidated 1month (-1 = mantieni per sempre)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_root)
):
    """
    Cancella automaticamente dati vecchi secondo retention policy.

    Default:
    - measurements: 30 giorni
    - 5min: 180 giorni (6 mesi)
    - 1h: 730 giorni (2 anni)
    - 12h: 730 giorni (2 anni)
    - 1day: mantieni per sempre
    - 1month: mantieni per sempre

    Usa -1 per mantenere i dati per sempre.
    """
    result = ConsolidationService.cleanup_old_data(
        db,
        retention_days_measurements=retention_days_measurements,
        retention_days_5min=retention_days_5min,
        retention_days_1h=retention_days_1h,
        retention_days_12h=retention_days_12h,
        retention_days_1day=retention_days_1day,
        retention_days_1month=retention_days_1month
    )

    return {
        "status": result['status'],
        "message": f"Cleanup completato: {result['total_deleted']} record eliminati",
        "deleted_records": result['deleted_records'],
        "total_deleted": result['total_deleted'],
        "years_processed": result.get('years_processed', [])
    }

@router.get("/available-years", response_model=List[int])
async def get_available_years():
    """
    Ottieni la lista degli anni per cui esistono dati.
    Utile per la UI per mostrare gli anni disponibili nel selector.
    """
    years = list_available_years()
    return years

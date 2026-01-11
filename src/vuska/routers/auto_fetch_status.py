"""
Router per monitorare lo stato del servizio auto_fetch
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import Dict, Any
from datetime import datetime, timezone

from ..database import get_db
from ..models import Station, AutoFetchConfig, User
from ..services.auto_fetch_service import auto_fetch_service
from ..security import require_root

router = APIRouter(tags=["auto_fetch"])


@router.get("/auto-fetch/status")
async def get_auto_fetch_status(
    db: Session = Depends(get_db),
    _: User = Depends(require_root)
) -> Dict[str, Any]:
    """
    Ritorna lo stato del servizio auto_fetch (solo ROOT).

    Mostra:
    - Se lo scheduler è attivo
    - Quante stazioni hanno auto_fetch abilitato
    - Statistiche per ogni stazione
    - Prossima esecuzione schedulata
    """
    # Controlla se lo scheduler è attivo
    scheduler_running = auto_fetch_service.scheduler.running if auto_fetch_service.scheduler else False

    # Conta stazioni con auto_fetch abilitato
    enabled_stations = db.query(Station).join(AutoFetchConfig).filter(
        Station.enabled == True,
        AutoFetchConfig.enabled == True
    ).all()

    # Prepara info sulle stazioni
    stations_info = []
    for station in enabled_stations:
        config = station.auto_fetch_config_rel
        stats = auto_fetch_service.stats.get(station.id, {})

        # Calcola tempo dal ultimo fetch
        time_since_last = None
        if config.last_fetch:
            time_since_last = (datetime.now(timezone.utc) - config.last_fetch).total_seconds() / 60

        stations_info.append({
            "station_id": station.id,
            "station_name": station.name,
            "station_slug": station.slug,
            "url": config.url,
            "source_type": config.source_type,
            "interval_minutes": config.interval_minutes,
            "last_fetch": config.last_fetch.isoformat() if config.last_fetch else None,
            "minutes_since_last_fetch": round(time_since_last, 2) if time_since_last else None,
            "should_fetch_soon": time_since_last >= config.interval_minutes if time_since_last else True,
            "total_fetches": stats.get('total_fetches', 0),
            "last_error": stats.get('last_error'),
        })

    # Info sui job schedulati
    jobs_info = []
    if auto_fetch_service.scheduler:
        for job in auto_fetch_service.scheduler.get_jobs():
            next_run = job.next_run_time
            jobs_info.append({
                "job_id": job.id,
                "next_run": next_run.isoformat() if next_run else None,
                "trigger": str(job.trigger),
            })

    return {
        "health": auto_fetch_service.get_health_info(),
        "scheduler_running": scheduler_running,
        "enabled_stations_count": len(enabled_stations),
        "stations": stations_info,
        "scheduled_jobs": jobs_info,
        "stats": auto_fetch_service.get_stats(),
    }


@router.post("/auto-fetch/trigger")
async def trigger_auto_fetch(
    db: Session = Depends(get_db),
    _: User = Depends(require_root)
) -> Dict[str, Any]:
    """
    Trigger manuale del check per tutte le stazioni (solo ROOT).
    Utile per testare senza aspettare i 5 minuti.
    """
    await auto_fetch_service._check_all_stations(lambda: db)

    return {
        "message": "Auto-fetch check triggered manually",
        "stats": auto_fetch_service.get_stats()
    }

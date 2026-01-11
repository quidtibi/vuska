#!/usr/bin/env python3
"""
Script per testare il servizio auto_fetch senza avviare l'intera API.
"""
import asyncio
import logging
from vuska.database import SessionLocal
from vuska.models import Station, AutoFetchConfig
from vuska.services.auto_fetch_service import auto_fetch_service

# Configura logging dettagliato
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

async def test_fetch():
    """Testa il fetch automatico per tutte le stazioni abilitate"""
    db = SessionLocal()
    try:
        # Query stazioni con auto_fetch abilitato
        stations = db.query(Station).join(AutoFetchConfig).filter(
            Station.enabled == True,
            AutoFetchConfig.enabled == True
        ).all()

        logger.info(f"Trovate {len(stations)} stazioni con auto-fetch abilitato")

        for station in stations:
            config = station.auto_fetch_config_rel
            logger.info(f"\nStazione: {station.name}")
            logger.info(f"  URL: {config.url}")
            logger.info(f"  Tipo: {config.source_type}")
            logger.info(f"  Intervallo: {config.interval_minutes} minuti")
            logger.info(f"  Ultimo fetch: {config.last_fetch}")

            try:
                await auto_fetch_service.fetch_and_store(station, db)
                logger.info(f"  ✓ Fetch completato con successo")
            except Exception as e:
                logger.error(f"  ✗ Errore: {e}")

        # Mostra statistiche
        stats = auto_fetch_service.get_stats()
        if stats:
            logger.info("\n=== Statistiche ===")
            for station_id, stat in stats.items():
                logger.info(f"Station ID {station_id}:")
                logger.info(f"  Total fetches: {stat['total_fetches']}")
                logger.info(f"  Last fetch: {stat['last_fetch']}")
                logger.info(f"  Last error: {stat['last_error']}")

    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(test_fetch())

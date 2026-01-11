"""
Servizio per fetch automatico dati da URL esterni.

Gira in background e aggiorna periodicamente le stazioni configurate
fetchando dati da URL esterni (es. wddailylog, Davis WeatherLink, ecc.)
"""

import asyncio
import logging
import httpx
from datetime import datetime
from typing import Dict, Any, Callable
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy.orm import Session

from ..models import Station, AutoFetchConfig
from ..schemas.measurement import ReadingBatch, Measurement
from .data_parsers import parser_registry

logger = logging.getLogger(__name__)


class AutoFetchService:
    """
    Servizio per fetch automatico da URL esterni.
    Gira in background e aggiorna periodicamente le stazioni configurate.
    """

    def __init__(self, fetch_timeout: int = 30, cycle_timeout: int = 300):
        self.scheduler = AsyncIOScheduler()
        self.stats: Dict[int, Dict[str, Any]] = {}  # station_id -> stats
        self.consecutive_errors = 0  # Conta errori consecutivi globali
        self.fetch_timeout = fetch_timeout  # Timeout per singolo fetch in secondi
        self.cycle_timeout = cycle_timeout  # Timeout per intero ciclo in secondi

    async def fetch_and_store(self, station: Station, metadata_db: Session):
        """
        Fetcha dati per una stazione e li salva nel database.

        Usa il parser registry condiviso e la funzione _validate_and_store()
        per riutilizzare la stessa logica di validazione dell'API pubblica.

        Args:
            station: Oggetto Station con auto_fetch_config_rel
            metadata_db: Session del DB principale (per metadati)
        """
        config = station.auto_fetch_config_rel
        if not config:
            config = metadata_db.query(AutoFetchConfig).filter(
                AutoFetchConfig.station_id == station.id
            ).first()

        if not config or not config.enabled:
            return

        station_id = station.id
        if station_id not in self.stats:
            self.stats[station_id] = {
                'total_fetches': 0,
                'successful_fetches': 0,
                'failed_fetches': 0,
                'consecutive_errors': 0,
                'last_error': None,
                'last_fetch': None,
                'last_success': None
            }

        try:
            # Wrappa tutto con timeout per il singolo fetch
            async with asyncio.timeout(self.fetch_timeout):
                # 1. Fetch dati HTTP
                headers = {}
                parser_conf = parser_registry.get_fetcher_config(config.source_type) or {}
                if config.source_type == "weatherlink":
                    api_secret = (config.fetcher_options or {}).get("weatherlink_api_secret")
                    if api_secret:
                        headers["X-Api-Secret"] = api_secret

                async with httpx.AsyncClient(timeout=self.fetch_timeout) as client:
                    response = await client.get(config.url, headers=headers)
                    response.raise_for_status()
                    raw_data = response.json() if parser_conf.get("expects_json") else response.text

                # 2. Parse usando il registry condiviso
                parsed_measurements = parser_registry.parse(
                    config.source_type,
                    raw_data
                )

                if not parsed_measurements:
                    logger.warning(f"No measurements parsed for {station.name}")
                    return

                # 3. Converti in lista di ReadingBatch (raggruppa per timestamp)
                from collections import defaultdict

                batches_by_timestamp = defaultdict(list)
                for pm in parsed_measurements:
                    batches_by_timestamp[pm.timestamp].append(
                        Measurement(
                            measure_type_id=pm.measure_type_id,
                            value=pm.valore
                        )
                    )

                reading_batches = [
                    ReadingBatch(
                        timestamp=ts,
                        measurements=measurements
                    )
                    for ts, measurements in batches_by_timestamp.items()
                ]

                # 4. Usa la funzione condivisa per validazione e storage
                # (stessa logica dell'API pubblica!)
                from ..routers.measurements import _validate_and_store

                created_measurements = _validate_and_store(station, reading_batches, metadata_db)

                logger.info(
                    f"Auto-fetch: Station '{station.name}' - "
                    f"Stored {len(created_measurements)} new measurements (see DEBUG for insert/skip counts)"
                )

                # Aggiorna last_fetch nella config
                config.last_fetch = datetime.utcnow()
                metadata_db.commit()

                # Aggiorna stats - successo
                self.stats[station_id]['total_fetches'] += 1
                self.stats[station_id]['successful_fetches'] += 1
                self.stats[station_id]['consecutive_errors'] = 0
                self.stats[station_id]['last_fetch'] = datetime.utcnow()
                self.stats[station_id]['last_success'] = datetime.utcnow()
                self.stats[station_id]['last_error'] = None
                self.consecutive_errors = 0  # Reset errori globali

        except asyncio.TimeoutError:
            error_msg = f"Timeout fetching station '{station.name}' after {self.fetch_timeout}s"
            logger.error(error_msg)

            # Aggiorna stats - timeout
            self.stats[station_id]['total_fetches'] += 1
            self.stats[station_id]['failed_fetches'] += 1
            self.stats[station_id]['consecutive_errors'] += 1
            self.stats[station_id]['last_error'] = f"Timeout after {self.fetch_timeout}s"
            self.stats[station_id]['last_fetch'] = datetime.utcnow()

            if self.stats[station_id]['consecutive_errors'] >= 5:
                logger.warning(
                    f"Station '{station.name}' has {self.stats[station_id]['consecutive_errors']} "
                    f"consecutive errors (including timeouts)"
                )

        except Exception as e:
            import traceback
            error_msg = f"Error fetching for station '{station.name}': {str(e)}"
            logger.error(error_msg)
            logger.debug(f"Traceback: {traceback.format_exc()}")

            # Aggiorna stats - errore
            self.stats[station_id]['total_fetches'] += 1
            self.stats[station_id]['failed_fetches'] += 1
            self.stats[station_id]['consecutive_errors'] += 1
            self.stats[station_id]['last_error'] = str(e)
            self.stats[station_id]['last_fetch'] = datetime.utcnow()

            # Allarme se troppi errori consecutivi
            if self.stats[station_id]['consecutive_errors'] >= 5:
                logger.warning(
                    f"Station '{station.name}' has {self.stats[station_id]['consecutive_errors']} "
                    f"consecutive errors. Last error: {str(e)}"
                )

    def start(self, db_session_factory: Callable, check_interval: int = 5):
        """
        Avvia lo scheduler.

        Args:
            db_session_factory: Factory per creare sessioni DB (es. SessionLocal)
            check_interval: Intervallo in minuti per controllare le stazioni (default: 5)
        """
        # Controlla tutte le stazioni ad intervalli regolari
        # (ogni stazione ha il suo interval_minutes nella config)
        self.scheduler.add_job(
            self._check_all_stations,
            trigger=IntervalTrigger(minutes=check_interval),
            args=[db_session_factory],
            id='auto_fetch_check',
            replace_existing=True
        )

        self.scheduler.start()
        logger.info(f"AutoFetchService started - checking every {check_interval} minute(s)")

    def stop(self):
        """Ferma lo scheduler"""
        if self.scheduler.running:
            self.scheduler.shutdown()
            logger.info("AutoFetchService stopped")

    async def _check_all_stations(self, db_session_factory: Callable):
        """
        Controlla tutte le stazioni e fetcha quelle che hanno bisogno di aggiornamento.

        Args:
            db_session_factory: Factory per creare sessioni DB
        """
        db = db_session_factory()
        try:
            # Wrappa il ciclo completo con timeout
            async with asyncio.timeout(self.cycle_timeout):
                # Query stazioni con auto_fetch_config_rel non null e abilitata
                stations = db.query(Station).join(AutoFetchConfig).filter(
                    Station.enabled == True,
                    AutoFetchConfig.enabled == True
                ).all()

                if len(stations) > 0:
                    logger.info(f"Checking {len(stations)} stations with auto-fetch enabled")

                fetch_count = 0
                error_count = 0

                for station in stations:
                    config = station.auto_fetch_config_rel
                    if not config:
                        continue

                    # Controlla se è ora di fetchare
                    should_fetch = True
                    if config.last_fetch:
                        elapsed_minutes = (datetime.utcnow() - config.last_fetch).total_seconds() / 60
                        should_fetch = elapsed_minutes >= config.interval_minutes

                    if should_fetch:
                        logger.info(f"Fetching data for station '{station.name}'")
                        try:
                            await self.fetch_and_store(station, db)
                            fetch_count += 1
                        except Exception as e:
                            error_count += 1
                            logger.error(f"Failed to fetch station '{station.name}': {e}")

                if fetch_count > 0:
                    logger.info(f"Auto-fetch cycle completed: {fetch_count} stations fetched, {error_count} errors")

                # Traccia errori globali consecutivi
                if error_count > 0 and fetch_count == 0:
                    self.consecutive_errors += 1
                    if self.consecutive_errors >= 3:
                        logger.error(
                            f"WARNING: Auto-fetch has failed {self.consecutive_errors} times in a row. "
                            f"Check database connection and network."
                        )
                else:
                    self.consecutive_errors = 0

        except asyncio.TimeoutError:
            logger.error(f"Auto-fetch cycle timeout after {self.cycle_timeout}s - some stations may not have been checked")
            self.consecutive_errors += 1

        except Exception as e:
            import traceback
            logger.error(f"Critical error in _check_all_stations: {e}")
            logger.debug(f"Traceback: {traceback.format_exc()}")
            self.consecutive_errors += 1
        finally:
            db.close()

    def get_stats(self) -> Dict[int, Dict[str, Any]]:
        """Ritorna statistiche del servizio"""
        return self.stats

    def is_healthy(self) -> bool:
        """
        Controlla se il servizio è in salute.

        Returns:
            True se lo scheduler è attivo e non ci sono troppi errori consecutivi
        """
        if not self.scheduler or not self.scheduler.running:
            return False

        # Se ci sono troppi errori globali consecutivi, non è healthy
        if self.consecutive_errors >= 5:
            return False

        return True

    def get_health_info(self) -> Dict[str, Any]:
        """
        Ritorna informazioni sullo stato di salute del servizio.

        Returns:
            Dict con info dettagliate sullo stato
        """
        return {
            "healthy": self.is_healthy(),
            "scheduler_running": self.scheduler.running if self.scheduler else False,
            "consecutive_global_errors": self.consecutive_errors,
            "total_stations": len(self.stats),
            "stations_with_errors": sum(
                1 for s in self.stats.values()
                if s.get('consecutive_errors', 0) > 0
            ),
        }


# Istanza globale singleton (parametri configurati in main.py)
auto_fetch_service: AutoFetchService = None  # type: ignore

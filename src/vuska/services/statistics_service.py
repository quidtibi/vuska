from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta
from typing import Optional
from ..models import Measurement, Station, MeasureType, ConsolidatedMeasure, IntervalType
from ..schemas.statistics import StatisticsByMeasureType, StationStatistics
from ..yearly_database import get_yearly_session_maker, ensure_yearly_db_exists
from ..measurements_database import get_measurements_session_maker, ensure_measurements_db_exists

class StatisticsService:

    @staticmethod
    def _choose_optimal_interval(start_date: Optional[datetime], end_date: Optional[datetime]) -> Optional[IntervalType]:
        """
        Sceglie il livello di consolidamento ottimale in base al range temporale:
        - Range < 2 ore → raw measurements
        - Range < 2 giorni → 15min
        - Range < 30 giorni → 1h
        - Range < 60 giorni → 1day
        - Range < 1 anno → 1week
        - Range >= 1 anno → 1month
        """
        if not start_date or not end_date:
            return None

        delta = end_date - start_date

        if delta < timedelta(hours=2):
            return None  # Usa raw measurements
        elif delta < timedelta(days=2):
            return IntervalType.FIFTEEN_MINUTES
        elif delta < timedelta(days=30):
            return IntervalType.ONE_HOUR
        elif delta < timedelta(days=60):
            return IntervalType.ONE_DAY
        elif delta < timedelta(days=365):
            return IntervalType.ONE_WEEK
        else:
            return IntervalType.ONE_MONTH

    @staticmethod
    def get_station_statistics(
        year: int,
        metadata_db: Session,
        station_id: int,
        measure_type_id: Optional[int] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        force_raw: bool = False
    ) -> StationStatistics:
        """
        Calcola statistiche aggregate per una stazione.
        Usa automaticamente dati consolidati quando appropriato per performance ottimali.

        Args:
            year: Anno dei dati da interrogare (mantienuto per compatibilità API)
            metadata_db: Session del DB principale (per metadati)
            station_id: ID della stazione
            measure_type_id: Filtra per tipo specifico (opzionale)
            start_date: Data inizio range (opzionale)
            end_date: Data fine range (opzionale)
            force_raw: se True, forza l'uso dei dati raw anche per range lunghi

        NOTA:
        - measurements vengono letti da measurements.db (tutti gli anni)
        - consolidated_samples vengono letti da vuska_{year}.db
        """
        # Sceglie automaticamente la fonte ottimale
        if not force_raw:
            optimal_interval = StatisticsService._choose_optimal_interval(start_date, end_date)
            if optimal_interval:
                # Usa consolidated_samples dal database annuale
                ensure_yearly_db_exists(year)
                YearlySessionLocal = get_yearly_session_maker(year)
                yearly_db = YearlySessionLocal()

                try:
                    return StatisticsService._get_statistics_from_consolidated(
                        yearly_db, metadata_db, station_id, measure_type_id,
                        start_date, end_date, optimal_interval
                    )
                finally:
                    yearly_db.close()

        # Usa measurements da measurements.db
        ensure_measurements_db_exists()
        MeasurementsSessionLocal = get_measurements_session_maker()
        measurements_db = MeasurementsSessionLocal()

        try:
            return StatisticsService._get_statistics_from_measurements(
                measurements_db, metadata_db, station_id, measure_type_id, start_date, end_date
            )
        finally:
            measurements_db.close()

    @staticmethod
    def _get_statistics_from_measurements(
        measurements_db: Session,
        metadata_db: Session,
        station_id: int,
        measure_type_id: Optional[int] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None
    ) -> StationStatistics:
        """
        Calcola statistiche dai dati raw (measurements).

        Args:
            measurements_db: Session del database measurements.db
            metadata_db: Session del DB principale (contiene station e sample_types)
        """
        # Query sui measurements (DA MEASUREMENTS.DB)
        query = measurements_db.query(
            Measurement.measure_type_id,
            func.count(Measurement.id).label('count'),
            func.min(Measurement.valore).label('min_value'),
            func.max(Measurement.valore).label('max_value'),
            func.avg(Measurement.valore).label('avg_value'),
            func.min(Measurement.timestamp).label('first_timestamp'),
            func.max(Measurement.timestamp).label('last_timestamp')
        ).filter(
            Measurement.station_id == station_id
        )

        if measure_type_id:
            query = query.filter(Measurement.measure_type_id == measure_type_id)

        if start_date:
            query = query.filter(Measurement.timestamp >= start_date)

        if end_date:
            query = query.filter(Measurement.timestamp <= end_date)

        query = query.group_by(Measurement.measure_type_id)
        results = query.all()

        # Ottieni station e sample_types dal DB principale
        station = metadata_db.query(Station).filter(Station.id == station_id).first()

        # Crea mappa measure_type_id → nome
        measure_type_ids = [r.measure_type_id for r in results]
        sample_types_map = {}
        if measure_type_ids:
            sample_types = metadata_db.query(MeasureType).filter(
                MeasureType.id.in_(measure_type_ids)
            ).all()
            sample_types_map = {st.id: st.name for st in sample_types}

        # Merge i risultati
        statistics = [
            StatisticsByMeasureType(
                measure_type_id=r.measure_type_id,
                measure_type_name=sample_types_map.get(r.measure_type_id, "Unknown"),
                count=r.count,
                min_value=r.min_value,
                max_value=r.max_value,
                avg_value=r.avg_value,
                first_timestamp=r.first_timestamp,
                last_timestamp=r.last_timestamp
            ) for r in results
        ]

        return StationStatistics(
            station_id=station_id,
            station_name=station.nome if station else "Unknown",
            statistics=statistics
        )

    @staticmethod
    def _get_statistics_from_consolidated(
        yearly_db: Session,
        metadata_db: Session,
        station_id: int,
        measure_type_id: Optional[int],
        start_date: datetime,
        end_date: datetime,
        interval_type: IntervalType
    ) -> StationStatistics:
        """
        Calcola statistiche dai dati consolidati (molto più veloce per range lunghi).

        Args:
            yearly_db: Session del database annuale (contiene consolidated_samples)
            metadata_db: Session del DB principale (contiene station e sample_types)
        """
        # Query sui consolidated samples (dal database annuale)
        query = yearly_db.query(
            ConsolidatedMeasure.measure_type_id,
            func.sum(ConsolidatedMeasure.sample_count).label('count'),
            func.min(ConsolidatedMeasure.min_value).label('min_value'),
            func.max(ConsolidatedMeasure.max_value).label('max_value'),
            func.avg(ConsolidatedMeasure.avg_value).label('avg_value'),
            func.min(ConsolidatedMeasure.timestamp_start).label('first_timestamp'),
            func.max(ConsolidatedMeasure.timestamp_start).label('last_timestamp')
        ).filter(
            ConsolidatedMeasure.station_id == station_id,
            ConsolidatedMeasure.interval_type == interval_type
        )

        if measure_type_id:
            query = query.filter(ConsolidatedMeasure.measure_type_id == measure_type_id)

        if start_date:
            query = query.filter(ConsolidatedMeasure.timestamp_start >= start_date)

        if end_date:
            query = query.filter(ConsolidatedMeasure.timestamp_start <= end_date)

        query = query.group_by(ConsolidatedMeasure.measure_type_id)
        results = query.all()

        # Ottieni station e sample_types dal DB principale
        station = metadata_db.query(Station).filter(Station.id == station_id).first()

        # Crea mappa measure_type_id → nome
        measure_type_ids = [r.measure_type_id for r in results]
        sample_types_map = {}
        if measure_type_ids:
            sample_types = metadata_db.query(MeasureType).filter(
                MeasureType.id.in_(measure_type_ids)
            ).all()
            sample_types_map = {st.id: st.name for st in sample_types}

        # Merge i risultati
        statistics = [
            StatisticsByMeasureType(
                measure_type_id=r.measure_type_id,
                measure_type_name=sample_types_map.get(r.measure_type_id, "Unknown"),
                count=r.count,
                min_value=r.min_value,
                max_value=r.max_value,
                avg_value=r.avg_value,
                first_timestamp=r.first_timestamp,
                last_timestamp=r.last_timestamp
            ) for r in results
        ]

        return StationStatistics(
            station_id=station_id,
            station_name=station.nome if station else "Unknown",
            statistics=statistics
        )

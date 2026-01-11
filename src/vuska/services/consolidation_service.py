from sqlalchemy.orm import Session
from sqlalchemy import func, and_
from datetime import datetime, timedelta
from typing import Optional
from ..models import Measurement, ConsolidatedMeasure, IntervalType, Station, MeasureType
from ..exceptions import ValidationError
from ..yearly_database import (
    get_yearly_session_maker,
    ensure_yearly_db_exists,
    list_available_years
)
from ..measurements_database import (
    get_measurements_session_maker,
    ensure_measurements_db_exists
)

class ConsolidationService:
    """
    Servizio per consolidamento a cascata dei dati meteo:
    measurements → 15min → 1h → 12h → 1day → 1week → 1month

    NOTA: Opera su database annuali separati (vuska_YYYY.db)
    """

    # Mappa degli intervalli in ordine gerarchico (0=15min, 1=1h, 2=12h, 3=1day, 4=1week, 5=1month)
    INTERVALS = [
        IntervalType.FIFTEEN_MINUTES,
        IntervalType.ONE_HOUR,
        IntervalType.TWELVE_HOURS,
        IntervalType.ONE_DAY,
        IntervalType.ONE_WEEK,
        IntervalType.ONE_MONTH,
    ]

    @staticmethod
    def _round_timestamp(timestamp: datetime, interval_type: IntervalType) -> datetime:
        """Arrotonda il timestamp all'inizio dell'intervallo appropriato"""
        if interval_type == IntervalType.FIFTEEN_MINUTES:
            minute = (timestamp.minute // 15) * 15
            return timestamp.replace(minute=minute, second=0, microsecond=0)
        elif interval_type == IntervalType.ONE_HOUR:
            return timestamp.replace(minute=0, second=0, microsecond=0)
        elif interval_type == IntervalType.TWELVE_HOURS:
            hour = (timestamp.hour // 12) * 12
            return timestamp.replace(hour=hour, minute=0, second=0, microsecond=0)
        elif interval_type == IntervalType.ONE_DAY:
            return timestamp.replace(hour=0, minute=0, second=0, microsecond=0)
        elif interval_type == IntervalType.ONE_WEEK:
            # Arrotonda al lunedì (weekday 0)
            days_since_monday = timestamp.weekday()
            monday = timestamp - timedelta(days=days_since_monday)
            return monday.replace(hour=0, minute=0, second=0, microsecond=0)
        elif interval_type == IntervalType.ONE_MONTH:
            return timestamp.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        raise ValidationError(f"Interval type {interval_type} non supportato")

    @staticmethod
    def _get_interval_end(timestamp_start: datetime, interval_type: IntervalType) -> datetime:
        """Calcola la fine dell'intervallo"""
        if interval_type == IntervalType.FIFTEEN_MINUTES:
            return timestamp_start + timedelta(minutes=15)
        elif interval_type == IntervalType.ONE_HOUR:
            return timestamp_start + timedelta(hours=1)
        elif interval_type == IntervalType.TWELVE_HOURS:
            return timestamp_start + timedelta(hours=12)
        elif interval_type == IntervalType.ONE_DAY:
            return timestamp_start + timedelta(days=1)
        elif interval_type == IntervalType.ONE_WEEK:
            return timestamp_start + timedelta(days=7)
        elif interval_type == IntervalType.ONE_MONTH:
            if timestamp_start.month == 12:
                return timestamp_start.replace(year=timestamp_start.year + 1, month=1)
            else:
                return timestamp_start.replace(month=timestamp_start.month + 1)
        raise ValidationError(f"Interval type {interval_type} non supportato")

    @staticmethod
    def _consolidate_from_measurements(
        measurements_db: Session,
        yearly_db: Session,
        metadata_db: Session,
        station_id: int,
        measure_type_id: int,
        timestamp_start: datetime
    ) -> Optional[ConsolidatedMeasure]:
        """
        Consolida da measurements → 15min (primo livello)

        Args:
            measurements_db: Session del database measurements.db (legge)
            yearly_db: Session del database annuale (scrive consolidated_samples)
            metadata_db: Session del database principale (per leggere aggregation_type)
        """
        interval_type = IntervalType.FIFTEEN_MINUTES
        ts_start = ConsolidationService._round_timestamp(timestamp_start, interval_type)
        ts_end = ConsolidationService._get_interval_end(ts_start, interval_type)

        # Ottieni sample_type per conoscere aggregation_type
        measure_type = metadata_db.query(MeasureType).filter(MeasureType.id == measure_type_id).first()
        if not sample_type:
            return None

        aggregation_type = measure_type.aggregation_type

        # Query base per i dati nell'intervallo
        base_query = measurements_db.query(Measurement).filter(
            and_(
                Measurement.station_id == station_id,
                Measurement.measure_type_id == measure_type_id,
                Measurement.timestamp >= ts_start,
                Measurement.timestamp < ts_end
            )
        )

        # Conta i campioni
        sample_count = base_query.count()
        if sample_count == 0:
            return None

        # Aggregazione basata su tipo
        min_value = None
        max_value = None
        avg_value = None
        sum_value = None

        if aggregation_type == 'standard':
            # Calcola avg, min, max
            result = base_query.with_entities(
                func.min(Measurement.valore).label('min_value'),
                func.max(Measurement.valore).label('max_value'),
                func.avg(Measurement.valore).label('avg_value')
            ).first()
            min_value = result.min_value
            max_value = result.max_value
            avg_value = result.avg_value

        elif aggregation_type == 'counter':
            # Per counter: sum (differenza ultimo - primo), max (valore finale)
            measurements = base_query.order_by(Measurement.timestamp.asc()).all()
            if len(measurements) > 0:
                first_value = measurements[0].valore
                last_value = measurements[-1].valore
                max_value = last_value  # Valore finale
                sum_value = last_value - first_value  # Incremento nel periodo

        elif aggregation_type == 'only_max':
            # Solo massimo
            result = base_query.with_entities(
                func.max(Measurement.valore).label('max_value')
            ).first()
            max_value = result.max_value

        return ConsolidationService._upsert_consolidated(
            yearly_db, station_id, measure_type_id, interval_type, ts_start,
            min_value, max_value, avg_value, sum_value, sample_count
        )

    @staticmethod
    def _consolidate_from_previous_level(
        yearly_db: Session,
        metadata_db: Session,
        station_id: int,
        measure_type_id: int,
        interval_type: IntervalType,
        timestamp_start: datetime
    ) -> Optional[ConsolidatedMeasure]:
        """
        Consolida da livello precedente (es: 15min → 1h, 1h → 12h, ecc.)

        Args:
            yearly_db: Session del database annuale contenente i dati consolidati
            metadata_db: Session del database principale (per leggere aggregation_type)
        """
        # Trova l'intervallo precedente
        try:
            current_idx = ConsolidationService.INTERVALS.index(interval_type)
            if current_idx == 0:
                raise ValidationError("Non c'è livello precedente per 15min")
            previous_interval = ConsolidationService.INTERVALS[current_idx - 1]
        except ValueError:
            raise ValidationError(f"Interval type {interval_type} non valido")

        ts_start = ConsolidationService._round_timestamp(timestamp_start, interval_type)
        ts_end = ConsolidationService._get_interval_end(ts_start, interval_type)

        # Ottieni sample_type per conoscere aggregation_type
        measure_type = metadata_db.query(MeasureType).filter(MeasureType.id == measure_type_id).first()
        if not sample_type:
            return None

        aggregation_type = measure_type.aggregation_type

        # Query base per i dati consolidati del livello precedente
        base_query = yearly_db.query(ConsolidatedMeasure).filter(
            and_(
                ConsolidatedMeasure.station_id == station_id,
                ConsolidatedMeasure.measure_type_id == measure_type_id,
                ConsolidatedMeasure.interval_type == previous_interval,
                ConsolidatedMeasure.timestamp_start >= ts_start,
                ConsolidatedMeasure.timestamp_start < ts_end
            )
        )

        # Conta i campioni totali
        sample_count_result = base_query.with_entities(
            func.sum(ConsolidatedMeasure.sample_count).label('total_count')
        ).first()

        if not sample_count_result or sample_count_result.total_count == 0:
            return None

        sample_count = sample_count_result.total_count

        # Aggregazione basata su tipo
        min_value = None
        max_value = None
        avg_value = None
        sum_value = None

        if aggregation_type == 'standard':
            # Calcola avg, min, max dai livelli precedenti
            result = base_query.with_entities(
                func.min(ConsolidatedMeasure.min_value).label('min_value'),
                func.max(ConsolidatedMeasure.max_value).label('max_value'),
                func.avg(ConsolidatedMeasure.avg_value).label('avg_value')
            ).first()
            min_value = result.min_value
            max_value = result.max_value
            avg_value = result.avg_value

        elif aggregation_type == 'counter':
            # Per counter: somma i sum_value, max è il valore finale
            result = base_query.with_entities(
                func.sum(ConsolidatedMeasure.sum_value).label('sum_value'),
                func.max(ConsolidatedMeasure.max_value).label('max_value')
            ).first()
            sum_value = result.sum_value
            max_value = result.max_value

        elif aggregation_type == 'only_max':
            # Solo massimo
            result = base_query.with_entities(
                func.max(ConsolidatedMeasure.max_value).label('max_value')
            ).first()
            max_value = result.max_value

        return ConsolidationService._upsert_consolidated(
            yearly_db, station_id, measure_type_id, interval_type, ts_start,
            min_value, max_value, avg_value, sum_value, sample_count
        )

    @staticmethod
    def _upsert_consolidated(
        yearly_db: Session,
        station_id: int,
        measure_type_id: int,
        interval_type: IntervalType,
        timestamp_start: datetime,
        min_value: Optional[float],
        max_value: float,
        avg_value: Optional[float],
        sum_value: Optional[float],
        sample_count: int
    ) -> ConsolidatedMeasure:
        """
        INSERT o UPDATE di un record consolidato (come nel codice PHP di riferimento)

        Args:
            yearly_db: Session del database annuale dove scrivere i dati consolidati
            min_value: Può essere NULL per counter e only_max
            avg_value: Può essere NULL per counter e only_max
            sum_value: Usato per counter (pioggia cumulata), NULL altrimenti
        """
        existing = yearly_db.query(ConsolidatedMeasure).filter(
            and_(
                ConsolidatedMeasure.station_id == station_id,
                ConsolidatedMeasure.measure_type_id == measure_type_id,
                ConsolidatedMeasure.interval_type == interval_type,
                ConsolidatedMeasure.timestamp_start == timestamp_start
            )
        ).first()

        if existing:
            # UPDATE
            existing.min_value = min_value
            existing.max_value = max_value
            existing.avg_value = avg_value
            existing.sum_value = sum_value
            existing.sample_count = sample_count
            yearly_db.commit()
            yearly_db.refresh(existing)
            return existing
        else:
            # INSERT
            consolidated = ConsolidatedMeasure(
                station_id=station_id,
                measure_type_id=measure_type_id,
                interval_type=interval_type,
                timestamp_start=timestamp_start,
                min_value=min_value,
                max_value=max_value,
                avg_value=avg_value,
                sum_value=sum_value,
                sample_count=sample_count
            )
            yearly_db.add(consolidated)
            yearly_db.commit()
            yearly_db.refresh(consolidated)
            return consolidated

    @staticmethod
    def consolidate_station_cascade(
        metadata_db: Session,
        station_id: int,
        start_date: datetime,
        end_date: datetime
    ) -> dict:
        """
        Consolida tutti i dati di una stazione a cascata per tutti gli intervalli.
        measurements (measurements.db) → 15min → 1h → 12h → 1day → 1week → 1month (vuska_YYYY.db)

        Args:
            metadata_db: Session del DB principale (per leggere metadati della stazione)
            station_id: ID della stazione da consolidare
            start_date: Data inizio consolidamento
            end_date: Data fine consolidamento

        NOTA: Legge da measurements.db e scrive su database annuali.
        """
        # Verifica che start_date e end_date siano nello stesso anno
        if start_date.year != end_date.year:
            raise ValidationError(
                f"Il consolidamento deve operare su un singolo anno. "
                f"start_date ({start_date.year}) e end_date ({end_date.year}) sono in anni diversi."
            )

        year = start_date.year

        # Verifica stazione (da DB principale)
        station = metadata_db.query(Station).filter(Station.id == station_id).first()
        if not station:
            raise ValidationError(f"Station {station_id} non trovata")

        # Assicura che i database esistano
        ensure_measurements_db_exists()
        ensure_yearly_db_exists(year)

        # Ottieni sessions per measurements e yearly
        MeasurementsSessionLocal = get_measurements_session_maker()
        measurements_db = MeasurementsSessionLocal()

        YearlySessionLocal = get_yearly_session_maker(year)
        yearly_db = YearlySessionLocal()

        try:
            results = {
                'station_id': station_id,
                'station_name': station.nome,
                'year': year,
                'consolidated': {}
            }

            # Per ogni measure_type abilitato nella stazione
            for measure_type in station.measure_types:
                results['consolidated'][measure_type.name] = {}

                # 1. measurements → 15min (LEGGE DA MEASUREMENTS.DB)
                fifteen_min_count = ConsolidationService._consolidate_level_range(
                    measurements_db, yearly_db, metadata_db, station_id, measure_type.id,
                    IntervalType.FIFTEEN_MINUTES,
                    start_date, end_date,
                    from_measurements=True
                )
                results['consolidated'][measure_type.name]['15min'] = fifteen_min_count

                # 2. 15min → 1h (LEGGE E SCRIVE SU YEARLY_DB)
                one_hour_count = ConsolidationService._consolidate_level_range(
                    measurements_db, yearly_db, metadata_db, station_id, measure_type.id,
                    IntervalType.ONE_HOUR,
                    start_date, end_date,
                    from_measurements=False
                )
                results['consolidated'][measure_type.name]['1h'] = one_hour_count

                # 3. 1h → 12h
                twelve_hour_count = ConsolidationService._consolidate_level_range(
                    measurements_db, yearly_db, metadata_db, station_id, measure_type.id,
                    IntervalType.TWELVE_HOURS,
                    start_date, end_date,
                    from_measurements=False
                )
                results['consolidated'][measure_type.name]['12h'] = twelve_hour_count

                # 4. 12h → 1day
                one_day_count = ConsolidationService._consolidate_level_range(
                    measurements_db, yearly_db, metadata_db, station_id, measure_type.id,
                    IntervalType.ONE_DAY,
                    start_date, end_date,
                    from_measurements=False
                )
                results['consolidated'][measure_type.name]['1day'] = one_day_count

                # 5. 1day → 1week
                one_week_count = ConsolidationService._consolidate_level_range(
                    measurements_db, yearly_db, metadata_db, station_id, measure_type.id,
                    IntervalType.ONE_WEEK,
                    start_date, end_date,
                    from_measurements=False
                )
                results['consolidated'][measure_type.name]['1week'] = one_week_count

                # 6. 1week → 1month
                one_month_count = ConsolidationService._consolidate_level_range(
                    measurements_db, yearly_db, metadata_db, station_id, measure_type.id,
                    IntervalType.ONE_MONTH,
                    start_date, end_date,
                    from_measurements=False
                )
                results['consolidated'][measure_type.name]['1month'] = one_month_count

            return results

        finally:
            measurements_db.close()
            yearly_db.close()

    @staticmethod
    def _consolidate_level_range(
        measurements_db: Session,
        yearly_db: Session,
        metadata_db: Session,
        station_id: int,
        measure_type_id: int,
        interval_type: IntervalType,
        start_date: datetime,
        end_date: datetime,
        from_measurements: bool = False
    ) -> int:
        """
        Consolida un range di date per un singolo livello

        Args:
            measurements_db: Session del database measurements.db
            yearly_db: Session del database annuale
            metadata_db: Session del database principale (per leggere aggregation_type)
        """
        count = 0
        current = ConsolidationService._round_timestamp(start_date, interval_type)

        while current < end_date:
            if from_measurements:
                result = ConsolidationService._consolidate_from_measurements(
                    measurements_db, yearly_db, metadata_db, station_id, measure_type_id, current
                )
            else:
                result = ConsolidationService._consolidate_from_previous_level(
                    yearly_db, metadata_db, station_id, measure_type_id, interval_type, current
                )

            if result:
                count += 1

            current = ConsolidationService._get_interval_end(current, interval_type)

        return count

    @staticmethod
    def cleanup_old_data(
        metadata_db: Session,
        retention_days_measurements: int = 30,
        retention_days_15min: int = 180,
        retention_days_1h: int = 730,
        retention_days_12h: int = 730,
        retention_days_1day: int = -1,
        retention_days_1week: int = -1,
        retention_days_1month: int = -1
    ) -> dict:
        """
        Cancella automaticamente dati vecchi secondo retention policy:
        - measurements: default 30 giorni (da measurements.db)
        - 15min: default 180 giorni (6 mesi)
        - 1h: default 730 giorni (2 anni)
        - 12h: default 730 giorni (2 anni)
        - 1day: default -1 (mantieni per sempre)
        - 1week: default -1 (mantieni per sempre)
        - 1month: default -1 (mantieni per sempre)

        retention_days = -1 significa "mantieni per sempre"

        NOTA:
        - measurements vengono cancellati da measurements.db (database singolo)
        - consolidated_samples vengono cancellati dai database annuali

        Args:
            metadata_db: Session del DB principale (non usato, ma mantenuto per compatibilità)
        """
        now = datetime.utcnow()
        deleted = {
            'measurements': 0,
            '15min': 0,
            '1h': 0,
            '12h': 0,
            '1day': 0,
            '1week': 0,
            '1month': 0
        }

        # Cleanup measurements da measurements.db (singolo DB per tutti gli anni)
        if retention_days_measurements > 0:
            ensure_measurements_db_exists()
            MeasurementsSessionLocal = get_measurements_session_maker()
            measurements_db = MeasurementsSessionLocal()

            try:
                cutoff = now - timedelta(days=retention_days_measurements)
                result = measurements_db.query(Measurement).filter(
                    Measurement.timestamp < cutoff
                ).delete(synchronize_session=False)
                deleted['measurements'] = result
                measurements_db.commit()
            finally:
                measurements_db.close()

        # Cleanup consolidated samples dai database annuali
        available_years = list_available_years()

        for year in available_years:
            YearlySessionLocal = get_yearly_session_maker(year)
            yearly_db = YearlySessionLocal()

            try:
                # Cancella consolidated samples per ogni intervallo
                intervals_retention = [
                    (IntervalType.FIFTEEN_MINUTES, retention_days_15min, '15min'),
                    (IntervalType.ONE_HOUR, retention_days_1h, '1h'),
                    (IntervalType.TWELVE_HOURS, retention_days_12h, '12h'),
                    (IntervalType.ONE_DAY, retention_days_1day, '1day'),
                    (IntervalType.ONE_WEEK, retention_days_1week, '1week'),
                    (IntervalType.ONE_MONTH, retention_days_1month, '1month'),
                ]

                for interval_type, retention_days, key in intervals_retention:
                    if retention_days > 0:
                        cutoff = now - timedelta(days=retention_days)
                        result = yearly_db.query(ConsolidatedMeasure).filter(
                            ConsolidatedMeasure.interval_type == interval_type,
                            ConsolidatedMeasure.timestamp_start < cutoff
                        ).delete(synchronize_session=False)
                        deleted[key] += result
                        yearly_db.commit()

            finally:
                yearly_db.close()

        return {
            'status': 'completed',
            'deleted_records': deleted,
            'total_deleted': sum(deleted.values()),
            'years_processed': available_years
        }

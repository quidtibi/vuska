from fastapi import APIRouter, Depends, Query, status, HTTPException, Body
import logging
import time
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from ..database import get_db
from ..measurements_database import ensure_measurements_db_exists, get_measurements_session_maker
from ..yearly_database import ensure_yearly_db_exists, get_yearly_session_maker
from ..schemas.measurement import ReadingBatch, ReadingBatchInput, Measurement, Sample, MeasurementKey, GroupedSamples, StationMeasurements, CompactMeasurementsBatch
from ..schemas.statistics import StationStatistics
from ..schemas.auto_fetch import SourceType
from ..schemas.measure_type import MeasureType as MeasureTypeSchema
from ..models import Measurement as MeasurementModel, Station, MeasureType, User
from ..models.consolidated_measure import ConsolidatedMeasure, IntervalType
from ..security import get_current_station, get_current_user, check_station_permission
from ..services import StatisticsService
from ..services.data_parsers import parser_registry
from ..exceptions import NotFoundError, ValidationError, ForbiddenError
from ..exceptions import ValidationError as VError

router = APIRouter(tags=["measurements"])
logger = logging.getLogger("uvicorn.error")


# ====================================================================
# FUNZIONE COMUNE: Validazione e inserimento measurements
# ====================================================================

def _validate_and_store(
    station: Station,
    readings: List[ReadingBatch],
    metadata_db: Session
) -> List[MeasurementModel]:
    """
    Funzione comune per validare e salvare measurements nel database.

    Usata sia da load_samples (API pubblica) che da load_external_doc (EDITOR).

    Args:
        station: Station object to save data for
        readings: List of ReadingBatch (validated Pydantic schema)
        metadata_db: Main DB session (to load measure_types)

    Returns:
        List of created MeasurementModel objects

    Raises:
        ForbiddenError: If measure_type is not enabled for the station
        ValidationError: If values are outside min/max range
    """
    # Ottieni i measure_type_ids abilitati per questa stazione
    allowed_measure_type_ids = {st.id for st in station.measure_types}

    # Ottieni i measure_type_ids con sensori rotti (da escludere)
    broken_measure_type_ids = {st.id for st in station.broken_measure_types} if hasattr(station, 'broken_measure_types') else set()

    # Raccogli tutti i measure_type_id da validare
    all_measure_type_ids = set()
    for batch in readings:
        for measurement in batch.measurements:
            all_measure_type_ids.add(measurement.measure_type_id)

    # Carica i MeasureType per validazione (dal DB principale)
    measure_types = {
        st.id: st for st in metadata_db.query(MeasureType).filter(
            MeasureType.id.in_(all_measure_type_ids)
        ).all()
    }

    # Assicura che il database measurements esista
    ensure_measurements_db_exists()
    MeasurementsSessionLocal = get_measurements_session_maker()
    measurements_db = MeasurementsSessionLocal()

    try:
        all_created_measurements = []
        insert_count = 0
        update_count = 0
        skip_count = 0

        for batch in readings:
            timestamp = batch.timestamp

            for measurement_data in batch.measurements:
                # Verifica che la stazione sia abilitata per questo tipo
                if measurement_data.measure_type_id not in allowed_measure_type_ids:
                    raise ForbiddenError(
                        f"Stazione non abilitata per measure_type_id={measurement_data.measure_type_id}"
                    )

                # Verifica che il sensore non sia rotto
                if measurement_data.measure_type_id in broken_measure_type_ids:
                    raise ForbiddenError(
                        f"Sensore rotto per measure_type_id={measurement_data.measure_type_id} su questa stazione"
                    )

                # Verifica min/max
                measure_type = measure_types.get(measurement_data.measure_type_id)
                if not measure_type:
                    raise ValidationError(
                        f"MeasureType id={measurement_data.measure_type_id} non trovato"
                    )

                if measure_type.minimum is not None and measurement_data.value < measure_type.minimum:
                    raise ValidationError(
                        f"Valore {measurement_data.value} inferiore al minimo {measure_type.minimum} "
                        f"per tipo '{measure_type.name}'"
                    )

                if measure_type.maximum is not None and measurement_data.value > measure_type.maximum:
                    raise ValidationError(
                        f"Valore {measurement_data.value} superiore al massimo {measure_type.maximum} "
                        f"per tipo '{measure_type.name}'"
                    )

                # Verifica se esiste già (comportamento UPSERT con PK composta)
                existing = measurements_db.query(MeasurementModel).filter(
                    MeasurementModel.station_id == station.id,
                    MeasurementModel.measure_type_id == measurement_data.measure_type_id,
                    MeasurementModel.timestamp == timestamp
                ).first()

                if existing:
                    # SKIP: ignora se esiste già (non aggiorna)
                    # Per abilitare UPDATE invece di SKIP, decommenta le righe sotto:
                    # existing.value = measurement_data.value
                    # all_created_measurements.append(existing)
                    # update_count += 1
                    skip_count += 1
                else:
                    # INSERT: crea nuovo measurement
                    measurement = MeasurementModel(
                        station_id=station.id,
                        measure_type_id=measurement_data.measure_type_id,
                        value=measurement_data.value,
                        timestamp=timestamp
                    )
                    measurements_db.add(measurement)
                    all_created_measurements.append(measurement)
                    insert_count += 1

        measurements_db.commit()

        # Log dettagliato per diagnostica
        if insert_count > 0 or update_count > 0 or skip_count > 0:
            from logging import getLogger
            logger = getLogger(__name__)
            logger.debug(f"Measurements processed: {insert_count} inserted, {update_count} updated, {skip_count} skipped")

        return all_created_measurements

    finally:
        measurements_db.close()


# ====================================================================
# ENDPOINT: Batch measurements (Push da stazione - richiede API key)
# ====================================================================

@router.post(
    "/measurements/batch",
    response_model=List[Sample],
    status_code=status.HTTP_201_CREATED,
    summary="Submit measurements from weather station",
    description="""
    Endpoint for weather stations to submit measurements using their API key.

    Authentication: X-API-Key header (station's unique API key)

    The request body should contain a list of reading batches, each with a timestamp
    and one or more measurements using measure type names (not IDs).

    Example:
    ```json
    {
      "readings": [
        {
          "timestamp": "2025-01-20T10:30:00",
          "measurements": [
            {"measure_type": "temperature", "value": 15.2},
            {"measure_type": "humidity", "value": 65.0}
          ]
        }
      ]
    }
    ```
    """
)
async def submit_measurements_batch(
    readings: List[ReadingBatchInput] = Body(..., min_length=1, description="Lista di batch di misurazioni"),
    current_station: Station = Depends(get_current_station),
    db: Session = Depends(get_db)
):
    """
    Carica misurazioni da una stazione meteo (Push API).

    Permette alle stazioni meteo di inviare dati direttamente usando la loro API key.
    Ogni stazione può inviare solo dati per se stessa.

    Richiede autenticazione tramite X-API-Key header.

    Args:
        readings: Lista di batch di letture (timestamp + measurements con nomi measure_type)

    Returns:
        Lista di Sample creati

    Raises:
        ForbiddenError: Se il measure_type non è abilitato per la stazione
        ValidationError: Se i valori sono fuori dal range min/max o measure_type sconosciuto
    """
    # Converti i nomi dei measure_type in ID
    # Carica tutti i measure_types dal DB
    all_measure_types = db.query(MeasureType).all()
    measure_type_name_to_id = {mt.name: mt.id for mt in all_measure_types}

    # Converti ReadingBatchInput -> ReadingBatch (nome -> ID)
    converted_readings = []
    for batch_input in readings:
        measurements_with_ids = []
        for measurement_input in batch_input.measurements:
            # Controlla che il measure_type esista
            if measurement_input.measure_type not in measure_type_name_to_id:
                raise ValidationError(
                    f"Tipo di misurazione '{measurement_input.measure_type}' non riconosciuto. "
                    f"Tipi disponibili: {', '.join(measure_type_name_to_id.keys())}"
                )

            measurements_with_ids.append(Measurement(
                measure_type_id=measure_type_name_to_id[measurement_input.measure_type],
                value=measurement_input.value
            ))

        converted_readings.append(ReadingBatch(
            timestamp=batch_input.timestamp,
            measurements=measurements_with_ids
        ))

    # Usa la funzione comune per validazione e storage
    created_measurements = _validate_and_store(current_station, converted_readings, db)

    # Converti in Sample per la risposta
    samples = [
        Sample(
            station_id=m.station_id,
            measure_type_id=m.measure_type_id,
            value=m.value,
            timestamp=m.timestamp
        )
        for m in created_measurements
    ]

    logger.info(
        f"Station {current_station.slug} (id={current_station.id}) submitted {len(samples)} measurements"
    )

    return samples


# ====================================================================
# ENDPOINT: Compact batch measurements (formato array allineati)
# ====================================================================

@router.post(
    "/measurements/compact",
    response_model=List[Sample],
    status_code=status.HTTP_201_CREATED,
    summary="Submit measurements in compact format",
    description="""
    Endpoint compatto per stazioni meteo che inviano molti dati.

    Authentication: X-API-Key header (station's unique API key)

    Formato compatto con array allineati per ridurre la dimensione del payload:
    - `measure_types`: array ordinato dei nomi dei tipi di misurazione
    - `measurements`: dizionario con timestamp come chiave e array di valori allineati

    Example:
    ```json
    {
      "measure_types": ["temperature", "humidity", "pressure"],
      "measurements": {
        "2025-12-29T10:30:00": [15.2, 65.0, 1013.2],
        "2025-12-29T10:35:00": [15.5, 64.8, 1013.1],
        "2025-12-29T10:40:00": [15.7, null, 1013.0]
      }
    }
    ```

    Note:
    - Usare `null` per valori mancanti
    - Gli array di valori devono avere la stessa lunghezza di `measure_types`
    - Timestamp in formato ISO 8601
    """
)
async def submit_measurements_compact(
    data: CompactMeasurementsBatch = Body(..., description="Dati in formato compatto"),
    current_station: Station = Depends(get_current_station),
    db: Session = Depends(get_db)
):
    """
    Carica misurazioni in formato compatto (array allineati).

    Formato più efficiente per invii con molti timestamp e measure_types.

    Args:
        data: Dati in formato compatto con measure_types e measurements allineati

    Returns:
        Lista di Sample creati

    Raises:
        ValidationError: Se gli array non sono allineati o measure_type sconosciuto
        ForbiddenError: Se il measure_type non è abilitato per la stazione
    """
    # Carica mapping measure_type name -> ID
    all_measure_types = db.query(MeasureType).all()
    measure_type_name_to_id = {mt.name: mt.id for mt in all_measure_types}

    # Valida che tutti i measure_types esistano
    for mt_name in data.measure_types:
        if mt_name not in measure_type_name_to_id:
            raise ValidationError(
                f"Tipo di misurazione '{mt_name}' non riconosciuto. "
                f"Tipi disponibili: {', '.join(measure_type_name_to_id.keys())}"
            )

    # Converti in formato ReadingBatch per usare la funzione comune
    converted_readings = []

    for timestamp_str, values in data.measurements.items():
        # Parse timestamp
        try:
            timestamp = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
        except ValueError as e:
            raise ValidationError(f"Timestamp '{timestamp_str}' non valido: {e}")

        # Valida lunghezza array
        if len(values) != len(data.measure_types):
            raise ValidationError(
                f"Array di valori per timestamp {timestamp_str} ha lunghezza {len(values)}, "
                f"atteso {len(data.measure_types)} (come measure_types)"
            )

        # Crea measurements (salta valori null)
        measurements_with_ids = []
        for i, value in enumerate(values):
            if value is not None:
                measurements_with_ids.append(Measurement(
                    measure_type_id=measure_type_name_to_id[data.measure_types[i]],
                    value=value
                ))

        # Salta timestamp se tutti i valori sono null
        if measurements_with_ids:
            converted_readings.append(ReadingBatch(
                timestamp=timestamp,
                measurements=measurements_with_ids
            ))

    # Usa la funzione comune per validazione e storage
    created_measurements = _validate_and_store(current_station, converted_readings, db)

    # Converti in Sample per la risposta
    samples = [
        Sample(
            station_id=m.station_id,
            measure_type_id=m.measure_type_id,
            value=m.value,
            timestamp=m.timestamp
        )
        for m in created_measurements
    ]

    logger.info(
        f"Station {current_station.slug} (id={current_station.id}) submitted {len(samples)} measurements "
        f"in compact format ({len(data.measurements)} timestamps, {len(data.measure_types)} types)"
    )

    return samples


# ====================================================================
# ENDPOINT: Load external data (Manuale EDITOR - richiede JWT)
# ====================================================================

@router.post(
    "/stations/{station_id}/load-external",
    response_model=List[Sample],
    status_code=status.HTTP_201_CREATED
)
async def load_external_doc(
    station_id: int,
    source_type: SourceType = Body(..., description="Tipo parser registrato"),
    raw_data: str = Body(..., description="Dati grezzi da parsare"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Carica dati da documento esterno (manuale, per EDITOR).

    Permette agli utenti EDITOR di importare manualmente dati da fonti esterne
    (file wddailylog, export CSV, ecc.) specificando il parser da usare.

    Richiede autenticazione JWT e permessi EDITOR sulla stazione.

    Args:
        station_id: ID della stazione
        source_type: Tipo parser (wddailylog, davis_weatherlink, custom_format, ecc.)
        raw_data: Dati grezzi da parsare (contenuto file, CSV, ecc.)

    Returns:
        Lista di measurements creati
    """
    # Verifica permessi
    check_station_permission(current_user, station_id)

    # Carica la stazione
    station = db.query(Station).filter(Station.id == station_id).first()
    if not station:
        raise NotFoundError(f"Stazione id={station_id} non trovata")

    # Parse dati usando il registry
    try:
        parsed_measurements = parser_registry.parse(source_type.value, raw_data)
    except ValueError as e:
        raise ValidationError(str(e))

    if not parsed_measurements:
        raise ValidationError("Nessun dato valido trovato nel documento")

    # Converti in lista di ReadingBatch (raggruppa per timestamp)
    from collections import defaultdict
    from ..schemas.measurement import ReadingBatch, Measurement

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

    # Usa funzione comune per validazione e storage
    return _validate_and_store(station, reading_batches, db)


@router.get(
    "/measurements",
    response_model=Dict[str, StationMeasurements]
)
async def get_measurements(
    stations: Optional[List[str]] = Query(
        None,
        description="Lista di slug stazioni (es: ['stazione-roma', 'stazione-milano']). Se NULL: tutte le stazioni abilitate. Slug invalidi vengono ignorati"
    ),
    measure_types: Optional[List[str]] = Query(
        None,
        description="Lista di nomi di measure_types da includere. Se NULL non viene applicato il filtro."
    ),
    interval_type: Optional[IntervalType] = Query(
        None,
        description="Intervallo di consolidamento: 0=15min, 1=1h, 2=12h, 3=1day, 4=1week, 5=1month. Se NULL: misure grezze (raw)"
    ),
    start_date: Optional[datetime] = Query(
        None,
        description="Lower bound timestamp. Use with end_date, or omit when providing delta_minutes with end_date."
    ),
    end_date: Optional[datetime] = Query(
        None,
        description="Upper bound timestamp. Use with start_date, or omit when providing delta_minutes with start_date."
    ),
    delta_minutes: Optional[int] = Query(
        None,
        ge=1,
        le=31 * 24 * 60,
        description="Duration in minutes; with start_date or end_date set it builds the missing bound, with both missing it uses [now - delta_minutes, now]"
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(1000, ge=1, le=10000, description="Limite misurazioni totali"),
    db: Session = Depends(get_db)
):
    """
    Get measurements grouped by station_slug and measure_type.

    Data source:
    - interval_type=null: raw measurements (misure grezze)
    - interval_type=0: consolidated 15min
    - interval_type=1: consolidated 1h
    - interval_type=2: consolidated 12h
    - interval_type=3: consolidated 1day
    - interval_type=4: consolidated 1week
    - interval_type=5: consolidated 1month

    Allowed time filters:
    - start_date AND end_date
    - end_date + delta_minutes (start_date omitted)
    - start_date + delta_minutes (end_date omitted)
    - delta_minutes only (both dates omitted): uses [now - delta_minutes, now]
    """

    # Allowed combinations:
    # 1) start_date != NULL and end_date != NULL
    # 2) start_date == NULL and delta_minutes != NULL (end_date required)
    # 3) end_date == NULL and delta_minutes != NULL (start_date required)
    # 4) start_date == NULL and end_date == NULL and delta_minutes != NULL → last delta_minutes ending now
    if delta_minutes is None:
        if not start_date or not end_date:
            raise ValidationError("Provide both start_date and end_date, or use delta_minutes with exactly one bound")
    else:
        if start_date and end_date:
            raise ValidationError("With delta_minutes you must provide exactly one between start_date and end_date")
        if not start_date and not end_date:
            end_date = datetime.utcnow()
            start_date = end_date - timedelta(minutes=delta_minutes)
        elif start_date is None:
            start_date = end_date - timedelta(minutes=delta_minutes)
        else:
            end_date = start_date + timedelta(minutes=delta_minutes)

    # Determina quali stazioni caricare
    t_start = time.perf_counter()
    if stations:
        stations_query = db.query(Station).filter(Station.slug.in_(stations))
    else:
        stations_query = db.query(Station).filter(Station.enabled == True)

    stations_list = stations_query.all()

    if not stations_list:
        raise NotFoundError("Nessuna stazione trovata con i criteri specificati")

    # Mappa measure_type_id -> name per filtri e denominazioni
    measure_type_name_by_id = {mt.id: mt.name for s in stations_list for mt in s.measure_types}

    # Filtro per lista di nomi measure_type (se fornita)
    measure_type_ids = None
    if measure_types:
        measure_type_ids = [
            mt_id for mt_id, mt_name in measure_type_name_by_id.items()
            if mt_name in measure_types
        ]

    # Dispatcher per interval_type
    # Tracciamo tempi per individuare colli di bottiglia
    t_dispatch = time.perf_counter()

    if interval_type is None:
        # Raw measurements
        result = await _get_raw_measurements_grouped(stations_list, measure_type_ids, start_date, end_date, skip, limit, db)
    else:
        # Consolidated measurements con intervallo specificato
        result = await _get_consolidated_measurements_grouped(stations_list, measure_type_ids, interval_type, start_date, end_date, skip, limit, db)

    t_after_query = time.perf_counter()

    elapsed_ms = int((time.perf_counter() - t_start) * 1000)
    dispatch_ms = int((t_dispatch - t_start) * 1000)
    query_ms = int((t_after_query - t_dispatch) * 1000)
    total_points = sum(
        len(entries)
        for station_map in result.values()
        for entries in station_map.values()
    )

    logger.info(
        "GET /measurements interval_type=%s stations=%s mt_filter=%s range=[%s,%s] skip=%s limit=%s elapsed_ms=%s dispatch_ms=%s query_ms=%s points=%s",
        interval_type.name if interval_type else "raw",
        len(stations_list),
        len(measure_type_ids) if measure_type_ids else 0,
        start_date,
        end_date,
        skip,
        limit,
        elapsed_ms,
        dispatch_ms,
        query_ms,
        total_points
    )

    return result


async def _get_raw_measurements_grouped(
    stations_list: List[Station],
    measure_type_ids: Optional[List[int]],
    start_date: Optional[datetime],
    end_date: Optional[datetime],
    skip: int,
    limit: int,
    db: Session
) -> Dict[str, StationMeasurements]:
    """OPTIMIZED: Uses raw SQL with tuple access, no datetime conversions"""
    ensure_measurements_db_exists()
    MeasurementsSessionLocal = get_measurements_session_maker()
    measurements_db = MeasurementsSessionLocal()

    try:
        from sqlalchemy import text
        from collections import defaultdict

        station_id_list = [s.id for s in stations_list]
        slug_by_id = {s.id: s.slug for s in stations_list}
        measure_type_name_by_id = {mt.id: mt.name for s in stations_list for mt in s.measure_types}

        # Costruisci WHERE clause dinamicamente
        where_clauses = [f"station_id IN ({','.join(map(str, station_id_list))})"]
        params = {"skip": skip, "limit": limit}

        if measure_type_ids:
            where_clauses.append(f"measure_type_id IN ({','.join(map(str, measure_type_ids))})")

        if start_date:
            where_clauses.append("timestamp >= :start_date")
            params["start_date"] = start_date

        if end_date:
            where_clauses.append("timestamp <= :end_date")
            params["end_date"] = end_date

        where_clause = " AND ".join(where_clauses)

        # Query raw SQL ottimizzata
        query_sql = text(f"""
            SELECT station_id, measure_type_id, timestamp, value
            FROM measurements
            WHERE {where_clause}
            ORDER BY timestamp DESC
            LIMIT :limit
            OFFSET :skip
        """)

        t_qstart = time.perf_counter()
        result = measurements_db.execute(query_sql, params)
        rows = result.fetchall()
        t_qend = time.perf_counter()

        # OTTIMIZZAZIONE: Raggruppa con defaultdict, no datetime conversions
        # response[station_slug][mt_name] = [{"timestamp_str": value}, ...]
        response = defaultdict(lambda: defaultdict(list))

        for row in rows:
            # row = (station_id, measure_type_id, timestamp_str, value)
            station_slug = slug_by_id.get(row[0])
            mt_name = measure_type_name_by_id.get(row[1])

            if not station_slug or not mt_name:
                continue

            # Timestamp è stringa ISO, aggiungi Z per UTC se mancante
            ts_str = row[2]
            ts_key = ts_str if ts_str.endswith('Z') or '+' in ts_str else ts_str + 'Z'
            response[station_slug][mt_name].append({
                ts_key: row[3]  # {timestamp_str: value}
            })

        # Converti defaultdict in dict normale per Pydantic
        response = {k: dict(v) for k, v in response.items()}

        logger.debug(
            "measurements/raw db_ms=%s rows=%s",
            int((t_qend - t_qstart) * 1000),
            len(rows)
        )

        return response

    finally:
        measurements_db.close()


async def _get_consolidated_measurements_grouped(
    stations_list: List[Station],
    measure_type_ids: Optional[List[int]],
    interval_type: IntervalType,
    start_date: Optional[datetime],
    end_date: Optional[datetime],
    skip: int,
    limit: int,
    db: Session
) -> Dict[str, StationMeasurements]:
    # Infer year from date range
    year = _infer_year_from_range(None, start_date, end_date)

    ensure_yearly_db_exists(year)
    YearlySessionLocal = get_yearly_session_maker(year)
    yearly_db = YearlySessionLocal()

    try:
        response: Dict[str, Dict[str, List[Dict[str, float | None]]]] = {}

        for station in stations_list:
            mt_name_by_id = {mt.id: mt.name for mt in station.measure_types}

            query = yearly_db.query(ConsolidatedMeasure).filter(
                ConsolidatedMeasure.station_id == station.id,
                ConsolidatedMeasure.interval_type == interval_type
            )

            if measure_type_ids:
                query = query.filter(ConsolidatedMeasure.measure_type_id.in_(measure_type_ids))
            if start_date:
                query = query.filter(ConsolidatedMeasure.timestamp_start >= start_date)
            if end_date:
                query = query.filter(ConsolidatedMeasure.timestamp_start <= end_date)

            samples = query.order_by(ConsolidatedMeasure.timestamp_start.desc()).offset(skip).limit(limit).all()

            if not samples:
                continue

            for s in samples:
                mt_name = mt_name_by_id.get(s.measure_type_id)
                if not mt_name:
                    continue

                if station.slug not in response:
                    response[station.slug] = {}
                if mt_name not in response[station.slug]:
                    response[station.slug][mt_name] = []

                response[station.slug][mt_name].append({
                    s.timestamp_start.replace(tzinfo=timezone.utc).isoformat(): s.avg_value
                })

        return response

    finally:
        yearly_db.close()


def _determine_interval_type(start_date: Optional[datetime], end_date: Optional[datetime], year: int) -> IntervalType:
    """
    Determina automaticamente il livello di consolidamento appropriato
    in base alla grandezza dell'intervallo temporale.

    Logica:
    - < 1 giorno → 15min
    - < 7 giorni → 1h
    - < 30 giorni → 12h
    - < 60 giorni → 1day
    - < 180 giorni → 1week
    - >= 180 giorni → 1month
    """
    # Calcola intervallo effettivo
    if start_date and end_date:
        interval_days = (end_date - start_date).total_seconds() / 86400
    elif start_date:
        # Solo start_date: fino alla fine dell'anno
        year_end = datetime(year + 1, 1, 1)
        interval_days = (year_end - start_date).total_seconds() / 86400
    elif end_date:
        # Solo end_date: dall'inizio dell'anno
        year_start = datetime(year, 1, 1)
        interval_days = (end_date - year_start).total_seconds() / 86400
    else:
        # Nessun filtro: tutto l'anno
        interval_days = 365

    # Determina interval_type
    if interval_days < 1:
        return IntervalType.FIFTEEN_MINUTES
    elif interval_days < 7:
        return IntervalType.ONE_HOUR
    elif interval_days < 30:
        return IntervalType.TWELVE_HOURS
    elif interval_days < 60:
        return IntervalType.ONE_DAY
    elif interval_days < 180:
        return IntervalType.ONE_WEEK
    else:
        return IntervalType.ONE_MONTH


def _infer_year_from_range(
    year: Optional[int],
    start_date: Optional[datetime],
    end_date: Optional[datetime]
) -> int:
    """
    Determina l'anno a partire da year esplicito o dal range start/end.
    Se l'intervallo attraversa più anni → ValidationError.
    """
    if year:
        return year
    if start_date and end_date:
        if start_date.year != end_date.year:
            raise ValidationError("Intervallo multi-anno non supportato; specificare year o un range nello stesso anno")
        return start_date.year
    if start_date:
        return start_date.year
    if end_date:
        return end_date.year
    raise ValidationError("year mancante; specificare year oppure start_date/end_date nello stesso anno")


@router.get(
    "/samples",
    response_model=Dict[str, GroupedSamples]
)
async def get_grouped_samples(
    interval_type: Optional[IntervalType] = Query(
        None,
        description="Intervallo di consolidamento: 0=15min, 1=1h, 2=12h, 3=1day, 4=1week, 5=1month. Se NULL: misure grezze (raw)"
    ),
    stations: Optional[List[str]] = Query(
        None,
        description="Lista di slug stazioni; se omesso carica tutte le stazioni abilitate"
    ),
    measure_types: Optional[str] = Query(None, description="Comma-separated list of measure type names (e.g., temperature,humidity)"),
    start_date: Optional[datetime] = Query(
        None,
        description="Lower bound timestamp. Use together with end_date, or with delta_minutes when end_date is omitted."
    ),
    end_date: Optional[datetime] = Query(
        None,
        description="Upper bound timestamp. Use together with start_date, or with delta_minutes when start_date is omitted."
    ),
    delta_minutes: Optional[int] = Query(
        None,
        ge=1,
        le=31 * 24 * 60,
        description="Duration in minutes; with start_date or end_date set it builds the missing bound, with both missing it uses [now - delta_minutes, now]"
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(1000, ge=1, le=10000, description="Limite di timestamp distinti"),
    db: Session = Depends(get_db)
):
    """
    Unified endpoint returning grouped data per timestamp for one or more stations.

    Data source:
    - interval_type=null: raw measurements (misure grezze)
    - interval_type=0: consolidated 15min
    - interval_type=1: consolidated 1h
    - interval_type=2: consolidated 12h
    - interval_type=3: consolidated 1day
    - interval_type=4: consolidated 1week
    - interval_type=5: consolidated 1month

    Allowed time filters:
    - start_date AND end_date both provided
    - end_date plus delta_minutes (start_date omitted)
    - start_date plus delta_minutes (end_date omitted)
    - neither start_date nor end_date with delta_minutes: uses [now - delta_minutes, now]

    Notes:
    - stations: list of slugs; if omitted, all enabled stations are used
    - measure_types: comma-separated measure type names (optional)
    - skip, limit: pagination over distinct timestamps
    """
    # Validate range combinations and derive missing bound using delta_minutes
    if delta_minutes is None:
        if not start_date or not end_date:
            raise ValidationError("Provide both start_date and end_date, or use delta_minutes with exactly one bound")
    else:
        if start_date and end_date:
            raise ValidationError("With delta_minutes you must provide exactly one between start_date and end_date")
        if not start_date and not end_date:
            end_date = datetime.utcnow()
            start_date = end_date - timedelta(minutes=delta_minutes)
        elif start_date is None:
            start_date = end_date - timedelta(minutes=delta_minutes)
        else:
            end_date = start_date + timedelta(minutes=delta_minutes)

    # PROFILING: Inizio endpoint
    t_endpoint_start = time.perf_counter()

    # Stazioni da processare
    t_db_start = time.perf_counter()
    station_query = db.query(Station)
    if stations:
        station_query = station_query.filter(Station.slug.in_(stations))
    else:
        station_query = station_query.filter(Station.enabled == True)

    station_list = station_query.all()
    if not station_list:
        raise NotFoundError("Nessuna stazione trovata per i criteri indicati")

    # Convert measure_types names to ids if provided
    measure_type_ids = None
    if measure_types:
        names = [s.strip() for s in measure_types.split(',')]
        measure_type_objs = db.query(MeasureType).filter(MeasureType.name.in_(names)).all()
        if not measure_type_objs:
            raise ValidationError(f"No measure types found for names: {measure_types}")
        measure_type_ids = [mt.id for mt in measure_type_objs]

    t_db_end = time.perf_counter()
    logger.debug(f"DB queries (station+measure_types): {(t_db_end - t_db_start)*1000:.2f}ms")

    results: Dict[str, GroupedSamples] = {}
    t_start = time.perf_counter()

    for station in station_list:
        if interval_type is None:
            # Raw measurements
            grouped = await _get_raw_grouped_data(
                station, measure_type_ids, start_date, end_date, skip, limit
            )
        else:
            # Consolidated measurements con intervallo specificato
            grouped = await _get_consolidated_grouped_data(
                station, interval_type, measure_type_ids, start_date, end_date, skip, limit
            )
        results[station.slug] = grouped

    elapsed_ms = int((time.perf_counter() - t_start) * 1000)

    # PROFILING: Tempo prima di serializzare
    t_before_return = time.perf_counter()
    endpoint_elapsed_ms = int((t_before_return - t_endpoint_start) * 1000)

    logger.debug(f"Endpoint logic complete: {endpoint_elapsed_ms}ms")
    logger.info(
        "GET /samples interval_type=%s stations=%s mt_filter=%s range=[%s,%s] skip=%s limit=%s data_processing=%sms endpoint_total=%sms",
        interval_type.name if interval_type else "raw",
        len(station_list),
        len(measure_type_ids) if measure_type_ids else 0,
        start_date,
        end_date,
        skip,
        limit,
        elapsed_ms,
        endpoint_elapsed_ms
    )

    return results


async def _get_raw_grouped_data(
    station: Station,
    measure_type_ids: Optional[List[int]],
    start_date: Optional[datetime],
    end_date: Optional[datetime],
    skip: int,
    limit: int
) -> GroupedSamples:
    """Helper per ottenere measurements grezzi raggruppati (OPTIMIZED: single query with JOIN)"""
    import time as time_module
    from sqlalchemy import text

    t_start = time_module.perf_counter()

    ensure_measurements_db_exists()
    MeasurementsSessionLocal = get_measurements_session_maker()
    measurements_db = MeasurementsSessionLocal()

    try:
        t_query_start = time_module.perf_counter()

        # OTTIMIZZAZIONE: Singola query con JOIN invece di 2 query separate
        # Questo evita il lento "timestamp IN (1000 valori)"

        # Costruisci condizioni WHERE per la subquery
        subquery_where = ["station_id = :station_id"]
        params = {"station_id": station.id, "skip": skip, "limit": limit}

        if measure_type_ids:
            subquery_where.append(f"measure_type_id IN ({','.join(map(str, measure_type_ids))})")
        if start_date:
            subquery_where.append("timestamp >= :start_date")
            params["start_date"] = start_date
        if end_date:
            subquery_where.append("timestamp <= :end_date")
            params["end_date"] = end_date

        subquery_where_clause = " AND ".join(subquery_where)

        # Costruisci WHERE per query principale (stesso filtro measure_type)
        main_where = ["m.station_id = :station_id"]
        if measure_type_ids:
            main_where.append(f"m.measure_type_id IN ({','.join(map(str, measure_type_ids))})")
        main_where_clause = " AND ".join(main_where)

        # Query con JOIN
        query = text(f"""
            SELECT m.station_id, m.measure_type_id, m.timestamp, m.value
            FROM measurements m
            INNER JOIN (
                SELECT timestamp
                FROM measurements
                WHERE {subquery_where_clause}
                GROUP BY timestamp
                ORDER BY timestamp DESC
                LIMIT :limit
                OFFSET :skip
            ) ts ON m.timestamp = ts.timestamp AND m.station_id = :station_id
            WHERE {main_where_clause}
            ORDER BY m.timestamp DESC
        """)

        result = measurements_db.execute(query, params)
        rows = result.fetchall()

        t_query_end = time_module.perf_counter()
        logger.debug(f"Single JOIN query: {(t_query_end - t_query_start)*1000:.2f}ms - {len(rows)} rows")

        if not rows:
            return GroupedSamples(measure_types=[], samples={})

        # OTTIMIZZAZIONE FINALE: Lavora direttamente con tuple, no conversioni
        # row = (station_id, measure_type_id, timestamp_str, value)
        t_group_start = time_module.perf_counter()

        # Prepara ordine measure_types e mapping id->position
        ordered_measure_types = [
            mt.name for mt in station.measure_types
            if not measure_type_ids or mt.id in measure_type_ids
        ]

        mt_id_to_pos = {}
        for mt in station.measure_types:
            if not measure_type_ids or mt.id in measure_type_ids:
                try:
                    pos = ordered_measure_types.index(mt.name)
                    mt_id_to_pos[mt.id] = pos
                except ValueError:
                    pass

        # Raggruppa direttamente dalle tuple (no conversioni datetime)
        from collections import OrderedDict, defaultdict
        grouped = OrderedDict()

        # Usa defaultdict per evitare il check "if ts_key not in grouped"
        temp_grouped = defaultdict(lambda: [None] * len(ordered_measure_types))

        for row in rows:
            # row[0]=station_id, row[1]=measure_type_id, row[2]=timestamp_str, row[3]=value
            measure_type_id = row[1]

            # Salta measure types non richiesti
            if measure_type_id not in mt_id_to_pos:
                continue

            # Timestamp è stringa ISO, aggiungi Z per UTC se mancante
            ts_str = row[2]
            ts_key = ts_str if ts_str.endswith('Z') or '+' in ts_str else ts_str + 'Z'
            pos = mt_id_to_pos[measure_type_id]
            temp_grouped[ts_key][pos] = row[3]

        # Converti in OrderedDict mantenendo l'ordine dei timestamp (già ordinati DESC dalla query)
        grouped = OrderedDict((k, temp_grouped[k]) for k in sorted(temp_grouped.keys(), reverse=True))

        t_group_end = time_module.perf_counter()
        t_total = time_module.perf_counter() - t_start
        logger.debug(f"Grouping: {(t_group_end - t_group_start)*1000:.2f}ms")
        logger.debug(f"_get_raw_grouped_data TOTAL: {t_total*1000:.2f}ms (station={station.slug}, timestamps={len(grouped)}, measurements={len(rows)})")

        return GroupedSamples(measure_types=ordered_measure_types, samples=grouped)

    finally:
        measurements_db.close()


async def _get_consolidated_grouped_data(
    station: Station,
    interval_type: IntervalType,
    measure_type_ids: Optional[List[int]],
    start_date: Optional[datetime],
    end_date: Optional[datetime],
    skip: int,
    limit: int
) -> GroupedSamples:
    """Helper per ottenere dati consolidati raggruppati"""
    # Infer year from date range
    year = _infer_year_from_range(None, start_date, end_date)

    ensure_yearly_db_exists(year)
    YearlySessionLocal = get_yearly_session_maker(year)
    yearly_db = YearlySessionLocal()

    try:
        # Query timestamp distinti
        timestamp_query = yearly_db.query(
            ConsolidatedMeasure.timestamp_start.distinct()
        ).filter(
            ConsolidatedMeasure.station_id == station.id,
            ConsolidatedMeasure.interval_type == interval_type
        )

        # Filter measure types
        if measure_type_ids:
            timestamp_query = timestamp_query.filter(
                ConsolidatedMeasure.measure_type_id.in_(measure_type_ids)
            )

        # Filtro date
        if start_date:
            timestamp_query = timestamp_query.filter(
                ConsolidatedMeasure.timestamp_start >= start_date
            )
        if end_date:
            timestamp_query = timestamp_query.filter(
                ConsolidatedMeasure.timestamp_start <= end_date
            )

        # Paginazione
        timestamps = [
            row[0] for row in
            timestamp_query.order_by(ConsolidatedMeasure.timestamp_start.desc())
            .offset(skip).limit(limit).all()
        ]

        if not timestamps:
            return GroupedSamples(measure_types=[], samples={})

        # Carica consolidated samples
        samples_query = yearly_db.query(ConsolidatedMeasure).filter(
            ConsolidatedMeasure.station_id == station.id,
            ConsolidatedMeasure.interval_type == interval_type,
            ConsolidatedMeasure.timestamp_start.in_(timestamps)
        )

        if measure_type_ids:
            samples_query = samples_query.filter(
                ConsolidatedMeasure.measure_type_id.in_(measure_type_ids)
            )

        samples = samples_query.order_by(
            ConsolidatedMeasure.timestamp_start.desc()
        ).all()

        # Prepara ordine measure_types basato su quelli della stazione (filtrati se richiesto)
        ordered_measure_types = [
            mt.name for mt in station.measure_types
            if not measure_type_ids or mt.id in measure_type_ids
        ]

        # Raggruppa (usa avg_value per compatibilità)
        from collections import OrderedDict
        grouped = OrderedDict()
        id_to_name = {mt.id: mt.name for mt in station.measure_types}

        for s in samples:
            ts_key = s.timestamp_start.replace(tzinfo=timezone.utc).isoformat()
            if ts_key not in grouped:
                grouped[ts_key] = [None] * len(ordered_measure_types)

            if measure_type_ids and s.measure_type_id not in measure_type_ids:
                continue

            mt_name = id_to_name.get(s.measure_type_id)
            if not mt_name:
                continue
            try:
                pos = ordered_measure_types.index(mt_name)
            except ValueError:
                continue

            grouped[ts_key][pos] = s.avg_value

        return GroupedSamples(measure_types=ordered_measure_types, samples=grouped)

    finally:
        yearly_db.close()


@router.get(
    "/stations/{station_id}/statistics",
    response_model=StationStatistics
)
async def get_station_statistics(
    station_id: int,
    year: int = Query(..., description="Anno dei dati (obbligatorio)"),
    measure_type_id: Optional[int] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    db: Session = Depends(get_db)  # DB principale per metadati
):
    """
    Ottieni statistiche aggregate per una stazione in un anno specifico.

    NOTA: Il parametro 'year' è obbligatorio. Statistiche limitate a un singolo anno.
    """
    # Verifica che la stazione esista
    station = db.query(Station).filter(Station.id == station_id).first()
    if not station:
        raise NotFoundError(f"Stazione id={station_id} non trovata")

    # Valida che start_date e end_date siano nello stesso anno se specificati
    if start_date and start_date.year != year:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"start_date deve essere nell'anno {year}"
        )

    if end_date and end_date.year != year:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"end_date deve essere nell'anno {year}"
        )

    statistics = StatisticsService.get_station_statistics(
        year, db, station_id, measure_type_id, start_date, end_date
    )

    return statistics


@router.delete(
    "/measurements",
    status_code=status.HTTP_204_NO_CONTENT
)
async def delete_measurement(
    station_id: int = Query(..., description="ID della stazione"),
    measure_type_id: int = Query(..., description="ID del tipo di campione"),
    timestamp: datetime = Query(..., description="Timestamp della misurazione"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Elimina una misurazione usando la chiave composta (station_id, measure_type_id, timestamp).

    Richiede autenticazione JWT.
    - ROOT: può eliminare qualsiasi misurazione
    - EDITOR: può eliminare solo misurazioni delle proprie stazioni

    NOTA: Le misurazioni vengono eliminate dal database measurements.db
    """
    # Verifica permessi sulla stazione
    check_station_permission(current_user, station_id)

    # Assicura che measurements DB esista
    ensure_measurements_db_exists()
    MeasurementsSessionLocal = get_measurements_session_maker()
    measurements_db = MeasurementsSessionLocal()

    try:
        # Trova la misurazione usando la chiave composta
        measurement = measurements_db.query(MeasurementModel).filter(
            MeasurementModel.station_id == station_id,
            MeasurementModel.measure_type_id == measure_type_id,
            MeasurementModel.timestamp == timestamp
        ).first()

        if not measurement:
            raise NotFoundError(
                f"Misurazione non trovata per station_id={station_id}, "
                f"measure_type_id={measure_type_id}, timestamp={timestamp}"
            )

        # Elimina la misurazione
        measurements_db.delete(measurement)
        measurements_db.commit()

        return None

    finally:
        measurements_db.close()


@router.post(
    "/measurements/batch-delete",
    status_code=status.HTTP_200_OK
)
async def batch_delete_measurements(
    measurements: List[MeasurementKey] = Body(
        ...,
        min_length=1,
        description="Lista di chiavi composte (station_id, measure_type_id, timestamp)"
    ),
    current_user: User = Depends(get_current_user)
):
    """
    Elimina measurements in batch usando chiavi composte.

    Richiede autenticazione JWT.
    - ROOT: può eliminare qualsiasi misurazione
    - EDITOR: può eliminare solo misurazioni delle proprie stazioni

    Returns:
        Dict con numero di measurements eliminati
    """
    # Assicura che measurements DB esista
    ensure_measurements_db_exists()
    MeasurementsSessionLocal = get_measurements_session_maker()
    measurements_db = MeasurementsSessionLocal()

    try:
        # Verifica permessi per tutte le stazioni coinvolte
        station_ids = {m.station_id for m in measurements}
        for station_id in station_ids:
            check_station_permission(current_user, station_id)

        # Elimina ogni misurazione
        deleted_count = 0
        for mkey in measurements:
            result = measurements_db.query(MeasurementModel).filter(
                MeasurementModel.station_id == mkey.station_id,
                MeasurementModel.measure_type_id == mkey.measure_type_id,
                MeasurementModel.timestamp == mkey.timestamp
            ).delete(synchronize_session=False)
            deleted_count += result

        measurements_db.commit()

        return {"deleted": deleted_count, "requested": len(measurements)}

    finally:
        measurements_db.close()


@router.get(
    "/measure-types",
    response_model=List[MeasureTypeSchema]
)
async def list_measure_types(
    db: Session = Depends(get_db)
):
    """
    List all available measure types.

    Public endpoint to get the list of measure types available in the system.
    """
    measure_types = db.query(MeasureType).all()
    return measure_types

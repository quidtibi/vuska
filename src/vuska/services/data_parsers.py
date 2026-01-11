"""
Registry di parser per formati dati esterni.

Permette di registrare parser custom per diversi formati (wddailylog, Davis, Ecowitt, ecc.)
e convertirli in un formato standard per l'inserimento nel database.
"""

import json
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List, Callable, Optional
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

# Cache per il mapping measure_type_name -> measure_type_id
_measure_type_cache: Optional[Dict[str, int]] = None


def _load_measure_type_mapping() -> Dict[str, int]:
    """
    Carica il mapping measure_type_name -> measure_type_id dal database.
    Chiamata una sola volta all'avvio del modulo.
    """
    # Import qui per evitare circular imports
    from ..database import SessionLocal
    from ..models import MeasureType

    db = SessionLocal()
    try:
        types = db.query(MeasureType).all()
        mapping = {mt.name: mt.id for mt in types}
        logger.debug(f"Loaded measure type mapping: {mapping}")
        return mapping
    finally:
        db.close()


# Inizializza il mapping all'importazione del modulo
try:
    _measure_type_cache = _load_measure_type_mapping()
except Exception as e:
    logger.warning(f"Could not load measure type mapping at import time: {e}")
    _measure_type_cache = {}


def _parse_optional_float(value: Any) -> float | None:
    """Converte in float gestendo stringhe vuote/None."""
    if value is None:
        return None
    try:
        return float(str(value).strip().replace(',', '.'))
    except (ValueError, TypeError):
        return None


def _parse_timestamp(ts_opt: Any) -> datetime:
    """
    Normalizza timestamp in datetime (UTC-like, naive).
    Supporta datetime, epoch seconds, stringhe ISO; fallback: now.
    """
    if ts_opt is None:
        return datetime.utcnow()
    if isinstance(ts_opt, datetime):
        return ts_opt
    if isinstance(ts_opt, (int, float)):
        return datetime.utcfromtimestamp(ts_opt)
    if isinstance(ts_opt, str):
        try:
            return datetime.fromisoformat(ts_opt)
        except ValueError:
            return datetime.utcnow()
    return datetime.utcnow()


class ParsedMeasurement:
    """
    Rappresentazione standard di una misurazione parsata da fonte esterna.
    """
    def __init__(self, measure_type_id: int, valore: float, timestamp: datetime):
        self.measure_type_id = measure_type_id
        self.valore = valore
        self.timestamp = timestamp

    def to_dict(self) -> Dict[str, Any]:
        return {
            'measure_type_id': self.measure_type_id,
            'valore': self.valore,
            'timestamp': self.timestamp
        }


class DataParserRegistry:
    """
    Registry per parser di dati esterni.

    Esempio uso:
        # Registra parser custom
        @parser_registry.register('custom_format')
        def parse_custom(raw_data: str, options: dict) -> List[ParsedMeasurement]:
            # ... parsing logic
            return measurements

        # Usa parser
        measurements = parser_registry.parse('custom_format', raw_data, options)
    """

    def __init__(self):
        self._parsers: Dict[str, Callable] = {}
        self._fetcher_config: Dict[str, Dict[str, Any]] = {}

    def register(self, source_type: str, expects_json: bool = False):
        """
        Decorator per registrare un parser.

        Usage:
            @parser_registry.register('my_format', expects_json=True)
            def parse_my_format(raw_data: str, options: dict) -> List[ParsedMeasurement]:
                ...
        """
        def decorator(func: Callable):
            self._parsers[source_type] = func
            self._fetcher_config[source_type] = {"expects_json": expects_json}
            logger.info(f"Registered parser: {source_type}")
            return func
        return decorator

    def get_fetcher_config(self, source_type: str) -> Optional[Dict[str, Any]]:
        return self._fetcher_config.get(source_type)

    def parse(self, source_type: str, raw_data: Any) -> List[ParsedMeasurement]:
        """
        Parsa dati usando il parser registrato per il source_type.

        Args:
            source_type: Tipo di sorgente (es. "wddailylog", "davis_weatherlink")
            raw_data: Dati grezzi da parsare

        Returns:
            Lista di ParsedMeasurement

        Raises:
            ValueError: Se il parser non è registrato
        """
        logger.debug(f"[REGISTRY] Calling parser '{source_type}'")
        if source_type not in self._parsers:
            available = ', '.join(self._parsers.keys())
            raise ValueError(
                f"Parser '{source_type}' non registrato. "
                f"Parser disponibili: {available}"
            )

        options = {}
        parser_func = self._parsers[source_type]
        config = self._fetcher_config.get(source_type, {})

        payload = raw_data
        if config.get("expects_json") and isinstance(raw_data, str):
            try:
                payload = json.loads(raw_data)
            except Exception as e:
                logger.error(f"Errore parsing JSON per parser '{source_type}': {e}")
                raise

        try:
            results = parser_func(payload, options)
            logger.debug(f"Parser '{source_type}' ha estratto {len(results)} measurements")
            return results
        except Exception as e:
            logger.error(f"Errore nel parser '{source_type}': {e}")
            raise

    def list_parsers(self) -> List[str]:
        """Ritorna lista di parser registrati"""
        return list(self._parsers.keys())


# Istanza globale singleton
parser_registry = DataParserRegistry()


# ====================================================================
# PARSER BUILTIN: wddailylog
# ====================================================================

@parser_registry.register('wddailylog')
def parse_wddailylog(raw_data: str, options: Dict[str, Any]) -> List[ParsedMeasurement]:
    """
    Parser per formato wddailylog (WeatherDisplay Daily Log).

    Formato esempio:
        2025-01-20 10:30  15.2  65  1013.2
        [data] [ora] [temp] [humidity] [pressure]

    NOTA: Questo è un parser di esempio. Personalizza il mapping in base al formato reale!

    Args:
        raw_data: Dati raw da parsare
        options: Opzioni configurabili:
            - timezone: Timezone dati (default: UTC)
            - encoding: Encoding file (default: utf-8)
            - measure_type_mapping: Dict personalizzato per mapping colonne → measure_type_id

    Returns:
        Lista di ParsedMeasurement
    """
    measurements = []
    lines = raw_data.strip().split('\n')

    # Mapping colonne → measure_type_id (PERSONALIZZA in base al tuo formato!)
    default_mapping = {
        2: 1,  # Colonna 2 → Temperatura (measure_type_id=1)
        3: 2,  # Colonna 3 → Umidità (measure_type_id=2)
        4: 3,  # Colonna 4 → Pressione (measure_type_id=3)
    }
    measure_type_mapping = options.get('measure_type_mapping', default_mapping)

    for line in lines:
        line = line.strip()
        if not line or line.startswith('#'):
            continue

        try:
            # Esempio parsing: "2025-01-20 10:30  15.2  65  1013.2"
            parts = line.split()

            if len(parts) < 3:
                logger.debug(f"Riga ignorata (troppo corta): {line}")
                continue

            # Parse timestamp (colonne 0 e 1)
            timestamp_str = f"{parts[0]} {parts[1]}"
            timestamp = datetime.fromisoformat(timestamp_str)

            # Parse valori in base al mapping
            for col_idx, measure_type_id in measure_type_mapping.items():
                if col_idx < len(parts):
                    try:
                        valore = float(parts[col_idx])
                        measurements.append(ParsedMeasurement(
                            measure_type_id=measure_type_id,
                            valore=valore,
                            timestamp=timestamp
                        ))
                    except ValueError as e:
                        logger.debug(f"Valore non numerico in colonna {col_idx}: {parts[col_idx]}")
                        continue

        except (ValueError, IndexError) as e:
            logger.debug(f"Failed to parse line '{line}': {e}")
            continue

    return measurements


# ====================================================================
# PARSER BUILTIN: wview (client.txt-like, campi separati da '|')
# ====================================================================

@parser_registry.register('wview')
def parse_wview(raw_data: str, options: Dict[str, Any]) -> List[ParsedMeasurement]:
    """
    Parser per file client.txt prodotti da wview (campi pipe-separated).

    Emula lo script di esempio: https://www.meteosgr.it/dati/client.txt
    Mapping di default (indice campo → variabile):
        5:  temperatura
        19: umidità
        23: pressione
        26: vento medio
        27: direzione vento (es: NNW(305))
        28: raffica (primo token prima di eventuali unità)
        35: pioggia anno

    Opzioni:
        - measure_type_mapping: dict chiave logica → measure_type_id
            default: {
                "temperature": 1,
                "humidity": 2,
                "pressure": 3,
                "wind_avg": 4,
                "wind_gust": 5,
                "wind_dir": 6,
                "rain_year": 7,
            }
        - timestamp: datetime | ISO string | epoch seconds; default now (UTC)

    Ritorna una lista di ParsedMeasurement.
    """
    logger.debug(f"[WVIEW] Raw data length: {len(raw_data) if raw_data else 0}")
    logger.debug(f"[WVIEW] Raw data preview: {raw_data[:500] if raw_data else 'EMPTY'}")

    if not raw_data:
        return []

    lines = raw_data.strip().splitlines()
    if not lines:
        return []

    # Usa solo la prima riga come fa il client.txt
    fields = lines[0].split('|')
    logger.debug(f"[WVIEW] Total fields: {len(fields)}")

    def field(idx: int) -> str | None:
        try:
            return fields[idx].strip()
        except IndexError:
            return None

    def parse_wview_timestamp() -> datetime:
        """
        Parsa il timestamp dal campo 2 nel formato "HH:MM del DD/MM/YYYY"
        Esempio: "16:42 del 28/12/2025"
        """
        # Usa options.timestamp se specificato
        opt_ts = options.get('timestamp')
        if opt_ts is not None:
            return _parse_timestamp(opt_ts)

        # Prova a parsare dal campo 2
        datetime_str = field(2)
        if datetime_str:
            try:
                # Formato: "HH:MM del DD/MM/YYYY"
                import re
                match = re.match(r'(\d{1,2}):(\d{2})\s+del\s+(\d{1,2})/(\d{1,2})/(\d{4})', datetime_str)
                if match:
                    hh, mm, dd, mon, yyyy = match.groups()
                    h = int(hh)
                    m = int(mm)
                    d = int(dd)
                    month = int(mon)
                    y = int(yyyy)

                    # Crea timestamp naive in timezone locale
                    local_time = datetime(y, month, d, h, m, 0)

                    # Converti a UTC usando il timezone dalla config
                    from ..config import get_settings
                    settings = get_settings()
                    try:
                        tz = ZoneInfo(settings.local_timezone)
                        # Localizza e converti a UTC
                        local_aware = local_time.replace(tzinfo=tz)
                        utc_aware = local_aware.astimezone(ZoneInfo("UTC"))
                        # Ritorna naive UTC
                        return utc_aware.replace(tzinfo=None)
                    except Exception as e:
                        logger.warning(f"[WVIEW] Failed to convert timezone: {e}, using naive time")
                        return local_time
            except Exception as e:
                logger.warning(f"[WVIEW] Failed to parse timestamp from field 2 '{datetime_str}': {e}")

        # Fallback a now UTC
        return datetime.utcnow()

    timestamp = parse_wview_timestamp()
    logger.debug(f"[WVIEW] Parsed timestamp: {timestamp}")

    # Mapping logico → measure_type_id (usa cache caricata all'avvio)
    default_mapping = {
        "temperature": _measure_type_cache.get("temperature"),
        "humidity": _measure_type_cache.get("humidity"),
        "pressure": _measure_type_cache.get("pressure"),
        "wind_avg": _measure_type_cache.get("wind-speed"),
        "wind_dir": _measure_type_cache.get("wind-dir"),
        "wind_gust": _measure_type_cache.get("wind-gust"),
        "rain_year": _measure_type_cache.get("rain-year"),
    }
    measure_type_mapping = options.get('measure_type_mapping', default_mapping)

    measurements: List[ParsedMeasurement] = []

    def add_measurement(key: str, raw_value: Any, parser: Callable[[Any], float | None]) -> None:
        mt_id = measure_type_mapping.get(key)
        if mt_id is None:
            logger.debug(f"Skipping {key}: no measure_type_id mapping")
            return
        value = parser(raw_value)
        logger.debug(f"{key}: raw='{raw_value}' -> parsed={value} (mt_id={mt_id})")
        if value is None:
            return
        measurements.append(ParsedMeasurement(
            measure_type_id=mt_id,
            valore=value,
            timestamp=timestamp
        ))

    def parse_wind_dir(val: Any) -> float | None:
        if val is None:
            return None
        text = str(val)
        if '(' in text:
            text = text.split('(', 1)[1]
        if ')' in text:
            text = text.split(')', 1)[0]
        text = text.strip()
        return _parse_optional_float(text)

    add_measurement("temperature", field(5), _parse_optional_float)
    add_measurement("humidity", field(19), _parse_optional_float)
    add_measurement("pressure", field(23), _parse_optional_float)
    add_measurement("wind_avg", field(26), _parse_optional_float)
    add_measurement("wind_gust", (field(28) or "").split()[0], _parse_optional_float)
    add_measurement("wind_dir", field(27), parse_wind_dir)
    add_measurement("rain_year", field(35), _parse_optional_float)

    logger.debug(f"[WVIEW] Parsed {len(measurements)} measurements")
    return measurements


# ====================================================================
# PARSER BUILTIN: WeatherDisplay (clientraw.txt, campi separati da spazio)
# ====================================================================

@parser_registry.register('weatherdisplay')
def parse_weatherdisplay(raw_data: str, options: Dict[str, Any]) -> List[ParsedMeasurement]:
    """
    Parser per clientraw.txt di WeatherDisplay (campi space-separated).

    Mapping default (script di esempio):
        4:  temperatura
        5:  umidità
        6:  pressione
        1:  vento medio in nodi → km/h (x1.852)
        140: raffica in nodi → km/h (x1.852)
        3:  direzione vento (gradi)
        9:  pioggia anno

    Timestamp:
        usa campi 29,30,31 (hh, mm, ss) e campo 74 (dd/mm/YYYY) se presenti,
        altrimenti fallback a options.timestamp o now.
    """
    logger.debug(f"[WEATHERDISPLAY] Raw data length: {len(raw_data) if raw_data else 0}")
    logger.debug(f"[WEATHERDISPLAY] Raw data preview: {raw_data[:500] if raw_data else 'EMPTY'}")

    if not raw_data:
        return []

    parts = raw_data.strip().split()
    if not parts:
        return []

    logger.debug(f"[WEATHERDISPLAY] Total fields: {len(parts)}")

    def field(idx: int) -> str | None:
        try:
            return parts[idx].strip()
        except IndexError:
            return None

    def build_timestamp() -> datetime:
        # options.timestamp vince sempre
        opt_ts = options.get('timestamp')
        if opt_ts is not None:
            return _parse_timestamp(opt_ts)

        date_str = field(74)
        hh = field(29)
        mm = field(30)
        ss = field(31)

        if date_str and hh and mm and ss:
            for fmt in ("%d/%m/%Y", "%d/%m/%y"):
                try:
                    base_date = datetime.strptime(date_str, fmt)
                    h = int(float(hh))
                    m = int(float(mm))
                    s = int(float(ss))
                    if 0 <= h <= 23 and 0 <= m <= 59 and 0 <= s <= 59:
                        # Crea timestamp naive in timezone locale
                        local_time = base_date.replace(hour=h, minute=m, second=s)

                        # Converti a UTC usando il timezone dalla config
                        from ..config import get_settings
                        settings = get_settings()
                        try:
                            tz = ZoneInfo(settings.local_timezone)
                            # Localizza (aggiungi timezone info) e converti a UTC
                            local_aware = local_time.replace(tzinfo=tz)
                            utc_aware = local_aware.astimezone(ZoneInfo("UTC"))
                            # Ritorna naive UTC (rimuovi tzinfo)
                            return utc_aware.replace(tzinfo=None)
                        except Exception as e:
                            logger.warning(f"Failed to convert timezone: {e}, using naive time")
                            return local_time
                except Exception:
                    continue

        return datetime.utcnow()

    timestamp = build_timestamp()

    # Mapping logico → measure_type_id (usa cache caricata all'avvio)
    default_mapping = {
        "temperature": _measure_type_cache.get("temperature"),
        "humidity": _measure_type_cache.get("humidity"),
        "pressure": _measure_type_cache.get("pressure"),
        "wind_avg": _measure_type_cache.get("wind-speed"),
        "wind_dir": _measure_type_cache.get("wind-dir"),
        "wind_gust": _measure_type_cache.get("wind-gust"),
        "rain_year": _measure_type_cache.get("rain-year"),
    }
    measure_type_mapping = options.get('measure_type_mapping', default_mapping)

    measurements: List[ParsedMeasurement] = []

    def add_measurement(key: str, raw_value: Any, parser: Callable[[Any], float | None]) -> None:
        mt_id = measure_type_mapping.get(key)
        if mt_id is None:
            logger.debug(f"Skipping {key}: no measure_type_id mapping")
            return
        value = parser(raw_value)
        logger.debug(f"{key}: raw='{raw_value}' -> parsed={value} (mt_id={mt_id})")
        if value is None:
            return
        measurements.append(ParsedMeasurement(
            measure_type_id=mt_id,
            valore=value,
            timestamp=timestamp
        ))

    def parse_wind_kmh(val: Any) -> float | None:
        base = _parse_optional_float(val)
        if base is None:
            return None
        return round(base * 1.852, 1)

    add_measurement("temperature", field(4), _parse_optional_float)
    add_measurement("humidity", field(5), _parse_optional_float)
    add_measurement("pressure", field(6), _parse_optional_float)
    add_measurement("wind_avg", field(1), parse_wind_kmh)
    add_measurement("wind_gust", field(140), parse_wind_kmh)
    add_measurement("wind_dir", field(3), _parse_optional_float)
    add_measurement("rain_year", field(9), _parse_optional_float)

    logger.debug(f"[WEATHERDISPLAY] Parsed {len(measurements)} measurements")
    return measurements


# ====================================================================
# PARSER BUILTIN: WeatherLink v2 API
# ====================================================================

@parser_registry.register('weatherlink', expects_json=True)
def parse_weatherlink(raw_data: str | Dict[str, Any], options: Dict[str, Any]) -> List[ParsedMeasurement]:
    """
    Parser per risposta JSON dell'API WeatherLink v2 (/current/{station_id}).

    Opzioni:
        - measure_type_mapping: dict chiave logica → measure_type_id
            default: temperature, humidity, pressure, wind_avg, wind_gust, wind_dir, rain_year
        - pressure_offset: float (default 0.48) da sommare a bar_absolute prima della conversione a hPa
    """
    logger.debug(f"[WEATHERLINK] Raw data type: {type(raw_data)}")
    if isinstance(raw_data, str):
        logger.debug(f"[WEATHERLINK] Raw data preview: {raw_data[:500]}")
    else:
        logger.debug(f"[WEATHERLINK] Raw data (dict): {json.dumps(raw_data, indent=2)[:500]}")

    if not raw_data:
        return []

    payload = raw_data
    if isinstance(raw_data, str):
        try:
            payload = json.loads(raw_data)
        except Exception:
            logger.error("parse_weatherlink: JSON non valido")
            return []

    sensors = payload.get('sensors') or []
    logger.debug(f"[WEATHERLINK] Number of sensors: {len(sensors)}")

    def get_packet(idx: int) -> Dict[str, Any]:
        try:
            sensor = sensors[idx]
            records = sensor.get('data') or []
            return records[0] if records else {}
        except Exception:
            return {}

    # Cerca prima nel formato multi-sensore (indici 3 e 1)
    packet_a = get_packet(3)
    packet_b = get_packet(1)

    # Se non trova dati, prova formato single-sensore (indice 0)
    if not packet_a and not packet_b and len(sensors) > 0:
        logger.debug(f"[WEATHERLINK] Using single-sensor format (sensor[0])")
        packet = get_packet(0)
        # Per single-sensor usa lo stesso packet per entrambi
        packet_a = packet
        packet_b = packet
        logger.debug(f"[WEATHERLINK] packet (sensor[0]): {packet}")
    else:
        logger.debug(f"[WEATHERLINK] packet_a (sensor[3]): {packet_a}")
        logger.debug(f"[WEATHERLINK] packet_b (sensor[1]): {packet_b}")

    ts = packet_b.get('ts') or packet_a.get('ts')
    timestamp = _parse_timestamp(ts)
    logger.debug(f"[WEATHERLINK] Timestamp: {timestamp}")

    # Mapping logico → measure_type_id (usa cache caricata all'avvio)
    default_mapping = {
        "temperature": _measure_type_cache.get("temperature"),
        "humidity": _measure_type_cache.get("humidity"),
        "pressure": _measure_type_cache.get("pressure"),
        "wind_avg": _measure_type_cache.get("wind-speed"),
        "wind_dir": _measure_type_cache.get("wind-dir"),
        "wind_gust": _measure_type_cache.get("wind-gust"),
        "rain_year": _measure_type_cache.get("rain-year"),
    }
    measure_type_mapping = options.get('measure_type_mapping', default_mapping)
    pressure_offset = options.get('pressure_offset', 0.48)

    measurements: List[ParsedMeasurement] = []

    def add_measurement(key: str, raw_value: Any, parser: Callable[[Any], float | None]) -> None:
        mt_id = measure_type_mapping.get(key)
        if mt_id is None:
            logger.debug(f"Skipping {key}: no measure_type_id mapping")
            return
        value = parser(raw_value)
        logger.debug(f"{key}: raw='{raw_value}' -> parsed={value} (mt_id={mt_id})")
        if value is None:
            return
        measurements.append(ParsedMeasurement(
            measure_type_id=mt_id,
            valore=value,
            timestamp=timestamp
        ))

    def f_to_c(val: Any) -> float | None:
        base = _parse_optional_float(val)
        if base is None:
            return None
        return round((base - 32) / 1.8, 1)

    def mph_to_kmh(val: Any) -> float | None:
        base = _parse_optional_float(val)
        if base is None:
            return None
        return round(base * 1.61, 1)

    def pressure_to_hpa(val: Any, use_offset: bool = True) -> float | None:
        base = _parse_optional_float(val)
        if base is None:
            return None
        offset = pressure_offset if use_offset else 0
        return round((base + offset) * 33.864, 1)

    # Supporta entrambi i formati: multi-sensore e single-sensore
    # Multi-sensore: temp, hum, bar_absolute, wind_speed_last, wind_speed_hi_last_2_min, wind_dir_last, rainfall_year_mm
    # Single-sensore: temp_out, hum_out, bar, wind_speed, wind_gust_10_min, wind_dir, rain_year_mm

    temp_val = packet_b.get('temp') or packet_b.get('temp_out')
    hum_val = packet_b.get('hum') or packet_b.get('hum_out')
    bar_val = packet_a.get('bar_absolute') or packet_b.get('bar')
    wind_avg_val = packet_b.get('wind_speed_last') or packet_b.get('wind_speed')
    wind_gust_val = packet_b.get('wind_speed_hi_last_2_min') or packet_b.get('wind_gust_10_min')
    wind_dir_val = packet_b.get('wind_dir_last') or packet_b.get('wind_dir')
    rain_val = packet_b.get('rainfall_year_mm') or packet_b.get('rain_year_mm')

    # Pressione: usa offset solo per bar_absolute, non per bar
    use_pressure_offset = 'bar_absolute' in packet_a or 'bar_absolute' in packet_b

    add_measurement("temperature", temp_val, f_to_c)
    add_measurement("humidity", hum_val, _parse_optional_float)
    add_measurement("pressure", bar_val, lambda v: pressure_to_hpa(v, use_pressure_offset))
    add_measurement("wind_avg", wind_avg_val, mph_to_kmh)
    add_measurement("wind_gust", wind_gust_val, mph_to_kmh)
    add_measurement("wind_dir", wind_dir_val, _parse_optional_float)
    add_measurement("rain_year", rain_val, _parse_optional_float)

    logger.debug(f"[WEATHERLINK] Parsed {len(measurements)} measurements")
    return measurements


# ====================================================================
# ESEMPIO: Come registrare un parser custom
# ====================================================================

# @parser_registry.register('davis_weatherlink')
# def parse_davis_weatherlink(raw_data: str, options: Dict[str, Any]) -> List[ParsedMeasurement]:
#     """Parser per Davis WeatherLink JSON API"""
#     import json
#     data = json.loads(raw_data)
#     measurements = []
#
#     # Esempio parsing JSON Davis
#     for record in data.get('sensors', []):
#         timestamp = datetime.fromtimestamp(record['ts'])
#         measurements.append(ParsedMeasurement(
#             measure_type_id=1,  # Temp
#             valore=record['temp'],
#             timestamp=timestamp
#         ))
#
#     return measurements


# @parser_registry.register('ecowitt')
# def parse_ecowitt(raw_data: str, options: Dict[str, Any]) -> List[ParsedMeasurement]:
#     """Parser per Ecowitt protocol"""
#     # Implementa parsing Ecowitt
#     pass

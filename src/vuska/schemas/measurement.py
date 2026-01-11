from pydantic import BaseModel, Field, field_validator, RootModel
from typing import List, Dict
from datetime import datetime

class Measurement(BaseModel):
    """Single measurement input (without individual timestamp) - internal use"""
    measure_type_id: int
    value: float

class MeasurementInput(BaseModel):
    """Single measurement from weather station API - uses measure type name"""
    measure_type: str = Field(..., description="Nome del tipo di misurazione (es. 'temperature', 'humidity')")
    value: float = Field(..., description="Valore misurato")

class ReadingBatch(BaseModel):
    """Reading batch: one timestamp with N measurements - internal use"""
    timestamp: datetime
    measurements: List[Measurement] = Field(..., min_length=1)

    @field_validator('timestamp')
    def validate_timestamp(cls, v):
        if v > datetime.utcnow():
            raise ValueError('timestamp cannot be in the future')
        return v

class ReadingBatchInput(BaseModel):
    """Reading batch from weather station API - uses measure type names"""
    timestamp: datetime = Field(..., description="Timestamp ISO 8601 (es. '2025-12-29T10:30:00')")
    measurements: List[MeasurementInput] = Field(..., min_length=1, description="Lista di misurazioni")

    @field_validator('timestamp')
    def validate_timestamp(cls, v):
        if v > datetime.utcnow():
            raise ValueError('timestamp cannot be in the future')
        return v

class CompactMeasurementsBatch(BaseModel):
    """
    Compact format for batch measurements with aligned arrays.

    Example:
    {
        "measure_types": ["temperature", "humidity", "pressure"],
        "measurements": {
            "2025-12-29T10:30:00": [15.2, 65.0, 1013.2],
            "2025-12-29T10:35:00": [15.5, 64.8, 1013.1]
        }
    }
    """
    measure_types: List[str] = Field(
        ...,
        min_length=1,
        description="Array ordinato di nomi dei measure_type"
    )
    measurements: Dict[str, List[float | None]] = Field(
        ...,
        min_length=1,
        description="Dizionario con timestamp ISO 8601 come chiave e array di valori allineati a measure_types"
    )

class Sample(BaseModel):
    """Schema for single measurement in response"""
    station_id: int
    measure_type_id: int
    value: float
    timestamp: datetime

    class Config:
        from_attributes = True

class MeasurementKey(BaseModel):
    """Composite key to identify a measurement"""
    station_id: int
    measure_type_id: int
    timestamp: datetime

class GroupedSamples(BaseModel):
    """
    Measurements grouped by timestamp, using measure type names instead of numeric IDs.

    Structure:
    {
        "measure_types": ["temperature", "humidity", "wind-speed"],
        "samples": {
            "2025-01-01T12:00:00": [20.5, 75.3, 10.2],
            "2025-01-01T12:05:00": [20.7, 74.8, 12.1]
        }
    }
    """
    measure_types: List[str] = Field(
        ...,
        description="Ordered list of measure type names (slugs) corresponding to values positions"
    )
    samples: Dict[str, List[float | None]] = Field(
        ...,
        description="Dictionary with ISO timestamp as key and list of values aligned to measure_types order"
    )

class StationMeasurements(RootModel[Dict[str, List[Dict[str, float | None]]]]):
    """
    Measurements for a single station, grouped by measure type.

    Structure:
    {
        "temperature": [
            {"2025-01-01T12:00:00Z": 20.5},
            {"2025-01-01T12:05:00Z": 20.7}
        ],
        "humidity": [
            {"2025-01-01T12:00:00Z": 75.3},
            {"2025-01-01T12:05:00Z": 74.8}
        ]
    }

    - First level (Dict key): measure type name
    - Second level (List): measurement points as timestamp-value pairs
    - Timestamp: ISO 8601 string (e.g., "2025-01-01T12:00:00Z")
    """
    root: Dict[str, List[Dict[str, float | None]]]

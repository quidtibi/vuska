from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
from ..models.consolidated_measure import IntervalType

class ConsolidatedMeasure(BaseModel):
    """
    Schema per misura consolidata

    Campi nullable dipendono da aggregation_type del MeasureType:
    - standard: avg_value, min_value, max_value presenti, sum_value NULL
    - counter: sum_value, max_value presenti, avg_value e min_value NULL
    - only_max: solo max_value presente, altri NULL
    """
    id: int
    station_id: int
    measure_type_id: int
    interval_type: IntervalType
    timestamp_start: datetime
    min_value: Optional[float] = Field(None, description="NULL per counter e only_max")
    max_value: float = Field(..., description="Sempre presente")
    avg_value: Optional[float] = Field(None, description="NULL per counter e only_max")
    sum_value: Optional[float] = Field(None, description="Usato per counter (es. pioggia cumulata)")
    sample_count: int
    created_at: datetime

    class Config:
        from_attributes = True


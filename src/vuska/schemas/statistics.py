from pydantic import BaseModel
from typing import List
from datetime import datetime

class StatisticsByMeasureType(BaseModel):
    """Statistiche aggregate per measure type (da dati grezzi)"""
    measure_type_id: int
    measure_type_name: str
    count: int
    min_value: float
    max_value: float
    avg_value: float
    first_timestamp: datetime
    last_timestamp: datetime

class StationStatistics(BaseModel):
    """Statistiche complete di una stazione"""
    station_id: int
    station_name: str
    statistics: List[StatisticsByMeasureType]

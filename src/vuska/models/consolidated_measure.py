from sqlalchemy import Column, Integer, Float, DateTime, Index, SmallInteger
from datetime import datetime
import enum
from .base import Base

class IntervalType(int, enum.Enum):
    """Interval types for aggregation (stored as TINYINT in database)"""
    FIFTEEN_MINUTES = 0
    ONE_HOUR = 1
    TWELVE_HOURS = 2
    ONE_DAY = 3
    ONE_WEEK = 4
    ONE_MONTH = 5

class ConsolidatedMeasure(Base):
    __tablename__ = "consolidated_measures"

    id = Column(Integer, primary_key=True, index=True)
    # NOTE: station_id and measure_type_id are simple integers without FK
    # because the stations and measure_types tables are in a different database (vuska.db)
    station_id = Column(Integer, nullable=False, index=True)
    measure_type_id = Column(Integer, nullable=False, index=True)
    interval_type = Column(SmallInteger, nullable=False)  # TINYINT: 0=15min, 1=1h, 2=12h, 3=1day, 4=1week, 5=1month
    timestamp_start = Column(DateTime, nullable=False, index=True)
    min_value = Column(Float, nullable=True)  # NULL for counter and only_max
    max_value = Column(Float, nullable=False)  # Always present
    avg_value = Column(Float, nullable=True)  # NULL for counter and only_max
    sum_value = Column(Float, nullable=True)  # Used for counter (e.g. cumulative rainfall)
    sample_count = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Composite indices for performance and uniqueness
    __table_args__ = (
        Index('idx_station_measuretype_interval_time',
              'station_id', 'measure_type_id', 'interval_type', 'timestamp_start',
              unique=True),
        Index('idx_interval_time', 'interval_type', 'timestamp_start'),
    )

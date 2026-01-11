from sqlalchemy import Column, Integer, Float, DateTime, Index, PrimaryKeyConstraint
from .base import Base

class Measurement(Base):
    __tablename__ = "measurements"

    # NOTE: station_id and measure_type_id are simple integers without FK
    # because the stations and measure_types tables are in a different database (vuska.db)
    station_id = Column(Integer, nullable=False)
    measure_type_id = Column(Integer, nullable=False)
    timestamp = Column(DateTime, nullable=False)
    value = Column(Float, nullable=False)

    # Composite primary key and indexes
    __table_args__ = (
        PrimaryKeyConstraint('station_id', 'measure_type_id', 'timestamp', name='pk_measurement'),
        Index('idx_timestamp_cleanup', 'timestamp'),  # For efficient cleanup
        Index('idx_station_mt_ts', 'station_id', 'measure_type_id', 'timestamp'),  # Query speed for time series with measure_type filter
        Index('idx_station_ts', 'station_id', 'timestamp')  # OPTIMIZED: for DISTINCT timestamp queries without measure_type filter
    )

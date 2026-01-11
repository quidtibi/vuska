from sqlalchemy import Column, Integer, String, Float, Text
from sqlalchemy.orm import relationship, validates
from .base import Base, TimestampMixin
import re

class MeasureType(Base, TimestampMixin):
    __tablename__ = "measure_types"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    unit = Column(String(20), nullable=True)  # Unit of measurement (e.g., "°C", "hPa", "%", "mm")
    minimum = Column(Float, nullable=True)
    maximum = Column(Float, nullable=True)
    aggregation_type = Column(String(20), nullable=False, default='standard')
    # Possible values:
    # - 'standard': calculate avg, min, max (e.g. temperature, humidity)
    # - 'counter': cumulative data that increases (e.g. rainfall) - only sum and max
    # - 'only_max': only maximum value is relevant (e.g. wind_gust) - only max

    @validates('name')
    def validate_name(self, key, name):
        """Validate that name contains only letters, numbers and dashes (a-z, A-Z, 0-9, -)"""
        if not name:
            raise ValueError("Name cannot be empty")

        if not re.match(r'^[a-zA-Z0-9-]+$', name):
            raise ValueError("Name can only contain letters (a-z, A-Z), numbers (0-9) and dashes (-)")

        if name.startswith('-') or name.endswith('-'):
            raise ValueError("Name cannot start or end with a dash")

        if '--' in name:
            raise ValueError("Name cannot contain consecutive dashes")

        return name

    @validates('aggregation_type')
    def validate_aggregation_type(self, key, aggregation_type):
        """Valida il tipo di aggregazione"""
        allowed = ['standard', 'counter', 'only_max']
        if aggregation_type not in allowed:
            raise ValueError(f"aggregation_type deve essere uno tra: {', '.join(allowed)}")
        return aggregation_type

    # Relationships
    # NOTA: measurements ora sta in database separati per anno, quindi non c'è relationship
    stations = relationship("Station", secondary="station_measure_types", back_populates="measure_types")

    def __str__(self) -> str:
        """Readable representation in forms/admin."""
        return self.name or f"MeasureType {self.id}"

    def __repr__(self) -> str:
        return f"<MeasureType id={self.id} name={self.name!r}>"

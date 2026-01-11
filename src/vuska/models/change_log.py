from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from .base import Base

class ChangeLog(Base):
    """
    Table to track hardware/sensor changes for stations.
    Replaces the text field registro_modifiche in Station.
    """
    __tablename__ = "change_log"

    id = Column(Integer, primary_key=True, index=True)
    station_id = Column(Integer, ForeignKey('stations.id', ondelete='CASCADE'), nullable=False, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    user = Column(String(100), nullable=True, comment="User who made the change")
    action = Column(String(50), nullable=False, comment="Type of change (e.g. 'sensor_added', 'sensor_removed', 'calibration', 'maintenance')")
    details = Column(Text, nullable=False, comment="Detailed description of the change")

    # Relationship
    station = relationship("Station", back_populates="change_log_records")

    def __repr__(self) -> str:
        return f"<ChangeLog id={self.id} station_id={self.station_id} action={self.action!r} timestamp={self.timestamp}>"

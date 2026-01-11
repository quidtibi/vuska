"""
Modello per configurazione auto-fetch delle stazioni.
"""
from sqlalchemy import Column, Integer, String, Boolean, DateTime, JSON, ForeignKey
from sqlalchemy.orm import relationship
from .base import Base, TimestampMixin


class AutoFetchConfig(Base, TimestampMixin):
    """
    Configurazione per fetch automatico da URL esterni.

    Relazione one-to-one con Station.
    """
    __tablename__ = "auto_fetch_configs"

    id = Column(Integer, primary_key=True)
    station_id = Column(Integer, ForeignKey("stations.id", ondelete="CASCADE"), unique=True, nullable=False)

    # Configurazione base
    enabled = Column(Boolean, default=False, nullable=False, comment="Abilita/disabilita auto-fetch")
    source_type = Column(String(50), nullable=False, comment="Tipo parser (wddailylog, davis_weatherlink, ecc.)")
    url = Column(String(500), nullable=False, comment="URL da cui fetchare i dati")
    interval_minutes = Column(Integer, default=15, nullable=False, comment="Intervallo fetch in minuti")

    # Stato runtime
    last_fetch = Column(DateTime, nullable=True, comment="Timestamp ultimo fetch")

    # Opzioni fetcher/parser (JSON flessibile)
    fetcher_options = Column(JSON, nullable=True, default={}, comment="Opzioni specifiche per il fetch/parser")

    # Relationship
    station = relationship("Station", back_populates="auto_fetch_config_rel")

    def __repr__(self):
        return f"<AutoFetchConfig(station_id={self.station_id}, source_type={self.source_type}, enabled={self.enabled})>"

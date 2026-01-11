from sqlalchemy import Table, Column, Integer, ForeignKey
from .base import Base

# Tabella di associazione many-to-many tra Station e MeasureType
station_measure_types = Table(
    'station_measure_types',
    Base.metadata,
    Column('station_id', Integer, ForeignKey('stations.id', ondelete='CASCADE'), primary_key=True),
    Column('measure_type_id', Integer, ForeignKey('measure_types.id', ondelete='CASCADE'), primary_key=True)
)

# Tabella di associazione per tenere traccia dei sensori rotti
# Se un measure_type è in questa tabella per una stazione, il sensore è guasto
station_broken_measure_types = Table(
    'station_broken_measure_types',
    Base.metadata,
    Column('station_id', Integer, ForeignKey('stations.id', ondelete='CASCADE'), primary_key=True),
    Column('measure_type_id', Integer, ForeignKey('measure_types.id', ondelete='CASCADE'), primary_key=True)
)

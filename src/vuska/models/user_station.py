from sqlalchemy import Table, Column, Integer, ForeignKey
from .base import Base

# Tabella di associazione many-to-many tra User e Station
# Gli editor hanno accesso solo alle stazioni assegnate
user_stations = Table(
    'user_stations',
    Base.metadata,
    Column('user_id', Integer, ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
    Column('station_id', Integer, ForeignKey('stations.id', ondelete='CASCADE'), primary_key=True)
)

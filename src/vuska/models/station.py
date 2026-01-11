from sqlalchemy import Column, Integer, String, Boolean, Float, Text, JSON, event
from sqlalchemy.orm import relationship
import secrets
import re
import unicodedata
from .base import Base, TimestampMixin

class Station(Base, TimestampMixin):
    __tablename__ = "stations"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    api_key = Column(String(64), unique=True, nullable=False, index=True)
    enabled = Column(Boolean, default=True, nullable=False)

    # Geographic and descriptive metadata
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    altitude = Column(Float, nullable=True, comment="Altitude in meters")
    description = Column(Text, nullable=True, comment="Detailed station description")

    # Relationships
    # NOTA: measurements ora sta in database separati per anno, quindi non c'è relationship
    measure_types = relationship("MeasureType", secondary="station_measure_types", back_populates="stations")
    broken_measure_types = relationship("MeasureType", secondary="station_broken_measure_types",
                                        primaryjoin="Station.id == station_broken_measure_types.c.station_id",
                                        secondaryjoin="MeasureType.id == station_broken_measure_types.c.measure_type_id",
                                        viewonly=True)
    users = relationship("User", secondary="user_stations", back_populates="stations")
    auto_fetch_config_rel = relationship("AutoFetchConfig", back_populates="station", uselist=False, cascade="all, delete-orphan")
    change_log_records = relationship("ChangeLog", back_populates="station", cascade="all, delete-orphan", order_by="ChangeLog.timestamp.desc()")

    @staticmethod
    def generate_api_key():
        """Genera una API key sicura"""
        return secrets.token_urlsafe(32)

    @staticmethod
    def generate_slug(name: str) -> str:
        """
        Generate SEO-friendly slug from name.

        Example: "Monte Sant'Angelo" -> "monte-santangelo"
        """
        # Normalize unicode (decompose accented characters)
        slug = unicodedata.normalize('NFD', name)
        # Remove accents
        slug = slug.encode('ascii', 'ignore').decode('ascii')
        # Lowercase
        slug = slug.lower()
        # Replace spaces and special characters with -
        slug = re.sub(r'[^a-z0-9]+', '-', slug)
        # Remove leading/trailing -
        slug = slug.strip('-')
        return slug


# Event listener: auto-generate slug before insert if not specified
@event.listens_for(Station, 'before_insert')
def generate_slug_on_insert(mapper, connection, target):
    """Auto-generate slug from name if not specified"""
    if not target.slug and target.name:
        target.slug = Station.generate_slug(target.name)


# Event listener: update slug if name changes
@event.listens_for(Station, 'before_update')
def update_slug_on_name_change(mapper, connection, target):
    """Update slug if name changes"""
    # Get previous state
    history = target.__dict__.get('_sa_instance_state')
    if history:
        old_name = history.dict.get('name')
        if old_name and old_name != target.name:
            # Name changed, regenerate slug
            target.slug = Station.generate_slug(target.name)

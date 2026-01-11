"""
Gestione database SQLite separato per measurements.

Architettura:
- measurements.db: tutti i measurements di tutti gli anni in un unico database
- Separato dai database annuali che contengono solo consolidated_samples
"""

import os
from pathlib import Path
from typing import Optional
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool
from .config import get_settings

settings = get_settings()

# Engine e session maker globali per measurements DB
_measurements_engine = None
_measurements_session_maker = None


def get_measurements_db_path() -> str:
    """Ritorna il path del database measurements"""
    measurements_path = Path(settings.measurements_db_path)
    measurements_path.parent.mkdir(parents=True, exist_ok=True)
    return str(measurements_path)


def get_measurements_engine():
    """
    Ottieni o crea l'engine per il database measurements.
    L'engine viene cachato per performance.
    """
    global _measurements_engine, _measurements_session_maker

    if _measurements_engine is None:
        db_path = get_measurements_db_path()
        db_url = f"sqlite:///{db_path}"

        _measurements_engine = create_engine(
            db_url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            echo=False
        )

        _measurements_session_maker = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=_measurements_engine
        )

    return _measurements_engine


def get_measurements_session_maker() -> sessionmaker:
    """Ottieni il session maker per measurements"""
    get_measurements_engine()  # Assicura che engine esista
    return _measurements_session_maker


def get_measurements_db() -> Session:
    """
    Dependency per FastAPI che fornisce una sessione DB per measurements.

    Usage in router:
        @router.get("/data")
        def get_data(measurements_db: Session = Depends(get_measurements_db)):
            ...
    """
    SessionLocal = get_measurements_session_maker()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_measurements_schema():
    """
    Crea lo schema del database measurements.
    Crea solo la tabella measurements (non consolidated_samples).
    """
    from .models.base import Base
    from .models.measurement import Measurement

    engine = get_measurements_engine()

    # Crea solo la tabella measurements
    tables_to_create = [Measurement.__table__]
    Base.metadata.create_all(bind=engine, tables=tables_to_create)


def ensure_measurements_db_exists():
    """
    Assicura che il database measurements esista e abbia lo schema corretto.
    """
    db_path = get_measurements_db_path()

    # Se il file non esiste, crealo con lo schema
    if not os.path.exists(db_path):
        create_measurements_schema()

    # Verifica che l'engine sia inizializzato
    get_measurements_engine()


def close_measurements_engine():
    """
    Chiudi l'engine measurements.
    Utile per shutdown graceful dell'applicazione.
    """
    global _measurements_engine, _measurements_session_maker

    if _measurements_engine:
        _measurements_engine.dispose()
        _measurements_engine = None
        _measurements_session_maker = None

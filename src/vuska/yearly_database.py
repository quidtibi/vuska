"""
Gestione database SQLite separati per anno.

Architettura:
- vuska.db: metadati (users, stations, measure_types)
- measurements.db: TUTTI i measurements (tutti gli anni)
- vuska_2025.db: consolidated_measures 2025
- vuska_2024.db: consolidated_measures 2024
- etc.

NOTA: A partire dalla nuova architettura, i measurements non sono più
nei database annuali ma in un database separato (measurements.db)
"""
import os
from pathlib import Path
from typing import Dict
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool
from .config import get_settings

settings = get_settings()

# Cache degli engine per anno
_yearly_engines: Dict[int, any] = {}
_yearly_session_makers: Dict[int, sessionmaker] = {}


def get_yearly_db_path(year: int) -> str:
    """Ritorna il path del database per un anno specifico"""
    yearly_path = Path(settings.yearly_db_path)
    yearly_path.mkdir(parents=True, exist_ok=True)
    return str(yearly_path / f"vuska_{year}.db")


def get_yearly_engine(year: int):
    """
    Ottieni o crea l'engine per un database annuale.
    Gli engine vengono cachati per performance.
    """
    if year not in _yearly_engines:
        db_path = get_yearly_db_path(year)
        db_url = f"sqlite:///{db_path}"

        # Crea engine con le stesse configurazioni del DB principale
        engine = create_engine(
            db_url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            echo=False
        )

        _yearly_engines[year] = engine
        _yearly_session_makers[year] = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=engine
        )

    return _yearly_engines[year]


def get_yearly_session_maker(year: int) -> sessionmaker:
    """Ottieni il session maker per un anno specifico"""
    # Assicurati che l'engine esista
    get_yearly_engine(year)
    return _yearly_session_makers[year]


def get_yearly_db(year: int) -> Session:
    """
    Dependency per FastAPI che fornisce una sessione DB per un anno specifico.

    Usage in router:
        @router.get("/data")
        def get_data(year: int, db: Session = Depends(lambda: get_yearly_db(year))):
            ...
    """
    SessionLocal = get_yearly_session_maker(year)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_yearly_schema(year: int):
    """
    Crea lo schema del database per un anno.
    Viene chiamato automaticamente quando si accede a un anno per la prima volta.

    NOTA: A partire dalla nuova architettura, crea SOLO:
    - consolidated_measures

    La tabella measurements è ora in un database separato (measurements.db)
    """
    from .models.base import Base
    from .models.consolidated_measure import ConsolidatedMeasure

    engine = get_yearly_engine(year)

    # Crea solo consolidated_measures (non più measurements)
    tables_to_create = [
        ConsolidatedMeasure.__table__
    ]

    # Crea solo queste tabelle specifiche
    Base.metadata.create_all(bind=engine, tables=tables_to_create)


def ensure_yearly_db_exists(year: int):
    """
    Assicura che il database per un anno esista e abbia lo schema corretto.
    """
    db_path = get_yearly_db_path(year)

    # Se il file non esiste, crealo con lo schema
    if not os.path.exists(db_path):
        create_yearly_schema(year)

    # Verifica che l'engine sia inizializzato
    get_yearly_engine(year)


def list_available_years() -> list[int]:
    """
    Ritorna la lista degli anni per cui esiste un database.
    Utile per UI che mostra gli anni disponibili.
    """
    yearly_path = Path(settings.yearly_db_path)

    if not yearly_path.exists():
        return []

    years = []
    for db_file in yearly_path.glob("vuska_*.db"):
        try:
            # Estrai anno dal nome file: vuska_2025.db -> 2025
            year_str = db_file.stem.split('_')[1]
            year = int(year_str)
            years.append(year)
        except (IndexError, ValueError):
            continue

    return sorted(years, reverse=True)


def close_all_yearly_engines():
    """
    Chiudi tutti gli engine annuali.
    Utile per shutdown graceful dell'applicazione.
    """
    for engine in _yearly_engines.values():
        engine.dispose()

    _yearly_engines.clear()
    _yearly_session_makers.clear()

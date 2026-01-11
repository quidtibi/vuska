#!/usr/bin/env python3
"""
Script per inizializzare il database con dati di esempio
"""
import sys
import os

# Aggiungi src al path per importare vuska
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from sqlalchemy.orm import Session
from vuska.database import SessionLocal, engine
from vuska.models.base import Base
from vuska.models.measure_type import MeasureType
from vuska.models.station import Station
from vuska.models.user import User, UserRole
from vuska.auth import get_password_hash

def init_measure_types(db: Session):
    """Crea tipi di sample di esempio con diverse strategie di aggregazione"""
    measure_types = [
        MeasureType(
            name="temperature",
            description="Temperature in degrees Celsius",
            unit="°C",
            minimum=-50.0,
            maximum=60.0,
            aggregation_type="standard"  # Calcola avg, min, max
        ),
        MeasureType(
            name="humidity",
            description="Relative humidity percentage",
            unit="%",
            minimum=0.0,
            maximum=100.0,
            aggregation_type="standard"  # Calcola avg, min, max
        ),
        MeasureType(
            name="pressure",
            description="Atmospheric pressure",
            unit="hPa",
            minimum=900.0,
            maximum=1100.0,
            aggregation_type="standard"  # Calcola avg, min, max
        ),
        MeasureType(
            name="wind-speed",
            description="Wind speed",
            unit="km/h",
            minimum=0.0,
            maximum=200.0,
            aggregation_type="standard"  # Calcola avg, min, max
        ),
        MeasureType(
            name="rain-year",
            description="Cumulative rainfall",
            unit="mm",
            minimum=0.0,
            maximum=2000.0,
            aggregation_type="only_max"  # Solo max (valore finale)
        ),
        MeasureType(
            name="wind-gust",
            description="Maximum wind gust",
            unit="km/h",
            minimum=0.0,
            maximum=250.0,
            aggregation_type="only_max"  # Solo valore massimo
        )
    ]

    for st in measure_types:
        existing = db.query(MeasureType).filter(MeasureType.name == st.name).first()
        if not existing:
            db.add(st)
            print(f"  Created sample type: {st.name} (aggregation: {st.aggregation_type})")

    db.commit()
    print("Sample types created successfully")

def create_root_user(db: Session):
    """Crea utente root di default"""
    # Verifica se esiste già
    existing_root = db.query(User).filter(User.username == "root").first()
    if existing_root:
        print("Utente root già esistente")
        return existing_root

    # Crea utente root con password di default
    default_password = "admin123"
    root_user = User(
        username="root",
        password_hash=get_password_hash(default_password),
        role=UserRole.ROOT.value,
        is_active=True
    )

    db.add(root_user)
    db.commit()
    db.refresh(root_user)

    print(f"\nUtente ROOT creato:")
    print(f"  Username: {root_user.username}")
    print(f"  Password: {default_password}")
    print(f"  Role: {root_user.role}")
    print(f"\n⚠️  IMPORTANTE: Cambia la password dopo il primo login!")

    return root_user

def create_example_station(db: Session, station: Station):
    """Crea una stazione di esempio"""
    # Ottieni tutti i sample types
    measure_types = db.query(MeasureType).all()

    # Crea stazione
    api_key = Station.generate_api_key()
    station.measure_types = measure_types  # Abilita tutti i tipi

    db.add(station)
    db.commit()
    db.refresh(station)

    print(f"\nStazione creata:")
    print(f"  ID: {station.id}")
    print(f"  Nome: {station.name}")
    print(f"  API Key: {api_key}")
    print(f"  Sample Types abilitati: {len(station.measure_types)}")
    print(f"\nSalva questa API key per autenticazione!")

    return station


def create_sample_measurements(station: Station, measure_types_dict: dict):
    """
    Crea misurazioni di esempio per 2 giorni.

    Args:
        station: Stazione per cui creare i dati
        measure_types_dict: Dict {tipo: measure_type_id}
    """
    from datetime import datetime, timedelta, timezone
    import random
    from vuska.measurements_database import ensure_measurements_db_exists, get_measurements_session_maker
    from vuska.models.measurement import Measurement

    print(f"\nCreating sample measurements for station '{station.name}'...")

    # Assicura che measurements DB esista
    ensure_measurements_db_exists()
    MeasurementsSessionLocal = get_measurements_session_maker()
    measurements_db = MeasurementsSessionLocal()

    try:
        # Genera dati per 15 giorni, ogni 5 minuti (ridotto per limitare uso disco)
        now = datetime.now(timezone.utc)  # Always use UTC for consistency
        start_time = now - timedelta(days=15)

        # Funzioni per generare valori realistici con variazione giornaliera
        def get_temperature(timestamp):
            """Temperatura che varia tra 10-25°C con pattern giornaliero"""
            hour = timestamp.hour
            # Minimo alle 6, massimo alle 14
            base_temp = 17.5
            daily_variation = 7.5 * (-1 if hour < 6 or hour > 20 else 1)
            hourly_offset = abs(hour - 14) / 10 * daily_variation
            return base_temp + daily_variation - hourly_offset + random.uniform(-2, 2)

        def get_humidity(temp):
            """Umidità inversamente correlata alla temperatura"""
            base_humidity = 85 - (temp - 10) * 2
            return max(30, min(95, base_humidity + random.uniform(-10, 10)))

        def get_pressure():
            """Pressione atmosferica stabile con piccole variazioni"""
            return 1013.25 + random.uniform(-5, 5)

        def get_wind_speed():
            """Velocità vento 0-30 km/h"""
            return max(0, random.gauss(10, 5))

        def get_wind_gust(wind_speed):
            """Raffica di vento sempre maggiore della velocità media"""
            return wind_speed + random.uniform(5, 15)

        def get_rainfall():
            """Precipitazioni rare (10% probabilità)"""
            return random.uniform(0, 5) if random.random() < 0.1 else 0.0

        # Genera misurazioni ogni 5 minuti
        current_time = start_time
        measurements_created = 0

        while current_time <= now:
            temp = get_temperature(current_time)
            wind_speed = get_wind_speed()

            # Crea una misurazione per ogni tipo
            measurements = [
                Measurement(
                    station_id=station.id,
                    measure_type_id=measure_types_dict['temperature'],
                    value=round(temp, 2),
                    timestamp=current_time
                ),
                Measurement(
                    station_id=station.id,
                    measure_type_id=measure_types_dict['humidity'],
                    value=round(get_humidity(temp), 2),
                    timestamp=current_time
                ),
                Measurement(
                    station_id=station.id,
                    measure_type_id=measure_types_dict['pressure'],
                    value=round(get_pressure(), 2),
                    timestamp=current_time
                ),
                Measurement(
                    station_id=station.id,
                    measure_type_id=measure_types_dict['wind-speed'],
                    value=round(wind_speed, 2),
                    timestamp=current_time
                ),
                Measurement(
                    station_id=station.id,
                    measure_type_id=measure_types_dict['wind-gust'],
                    value=round(get_wind_gust(wind_speed), 2),
                    timestamp=current_time
                ),
                Measurement(
                    station_id=station.id,
                    measure_type_id=measure_types_dict['rain-year'],
                    value=round(get_rainfall(), 2),
                    timestamp=current_time
                )
            ]

            measurements_db.add_all(measurements)
            measurements_created += len(measurements)

            # Avanza di 5 minuti
            current_time += timedelta(minutes=1)

        measurements_db.commit()
        print(f"✓ Created {measurements_created} sample measurements")
        print(f"  Period: {start_time.strftime('%Y-%m-%d %H:%M')} to {now.strftime('%Y-%m-%d %H:%M')}")
        print(f"  Interval: 1 minutes")

    finally:
        measurements_db.close()

def create_current_year_db():
    """Crea il database per l'anno corrente"""
    from datetime import datetime
    from vuska.yearly_database import ensure_yearly_db_exists

    current_year = datetime.now().year
    print(f"\nCreating yearly database for {current_year}...")
    ensure_yearly_db_exists(current_year)
    print(f"Yearly database vuska_{current_year}.db created successfully")

def main():
    # Crea le tabelle del database principale
    print("Creating main database tables...")
    Base.metadata.create_all(bind=engine)

    # Inizializza dati nel DB principale
    db = SessionLocal()
    try:
        init_measure_types(db)
        create_root_user(db)
        for station in [
            Station(
                name="San Giovanni Rotondo FAKE",
                api_key=Station.generate_api_key(),
                enabled=True,
                latitude=41.7059,
                longitude=15.72,
                altitude=550,
                description="Stazione meteo di esempio situata a San Giovanni Rotondo."
            ),
            Station(
                name="San Marco in Lamis FAKE",
                api_key=Station.generate_api_key(),
                enabled=True,
                latitude=41.7420,
                longitude=15.5600,
                altitude=540,
                description="Stazione meteo di esempio situata a San Marco in Lamis."
            ),
            Station(
                name="Rodi Garganico FAKE",
                api_key=Station.generate_api_key(),
                enabled=True,
                latitude=41.9297,
                longitude=15.8814,
                altitude=21,
                description="Stazione meteo di esempio situata a Rodi Garganico."
            ),
        ]:
            create_example_station(db, station)

            # Ottieni mapping measure types per creare measurements
            measure_types = db.query(MeasureType).all()
            measure_types_dict = {st.name: st.id for st in measure_types}

            # Crea misurazioni di esempio
            create_sample_measurements(station, measure_types_dict)
    finally:
        db.close()

    # Crea il database per l'anno corrente
    create_current_year_db()

    print("\nDatabase initialized successfully!")
    print("You can now start the server with: vuska")

if __name__ == "__main__":
    main()

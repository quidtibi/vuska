import asyncio, requests, logging
from vuska.database import SessionLocal
from vuska.models import Station, AutoFetchConfig
from vuska.services.auto_fetch_service import auto_fetch_service

# Configura logging a livello DEBUG
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

API = "http://localhost:8000/apiV1/stations"

async def main():
    stations = requests.get(API).json()
    print(stations)
    db = SessionLocal()
    for st in stations:
        print(f"station: {st['name']}")
        slug = st["slug"]
        station_obj = (
            db.query(Station)
            .outerjoin(AutoFetchConfig)
            .filter(Station.slug == slug, AutoFetchConfig.enabled == True)
            .first()
        )
        if not station_obj:
            print(f"Skip {slug}: fetcher non abilitato o stazione non trovata")
            continue
        print(f"Fetching {station_obj.name}...")
        await auto_fetch_service.fetch_and_store(station_obj, db)

asyncio.run(main())


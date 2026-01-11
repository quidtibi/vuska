from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    # Database
    database_url: str = "sqlite:///./data/vuska.db"  # DB principale (metadati)
    yearly_db_path: str = "./data/yearly"  # Path per database annuali
    measurements_db_path: str = "./data/measurements.db"  # DB measurements (tutti gli anni)

    # API
    api_title: str = "Vuska API"
    api_version: str = "1.0.0"
    api_description: str = "Weather Station Network Frontend API"

    # Security
    api_key_header: str = "X-API-Key"
    secret_key: str = "change-this-secret-key-in-production"  # Per JWT tokens

    # Pagination
    default_page_size: int = 50
    max_page_size: int = 1000

    # Timezone
    local_timezone: str = "Europe/Rome"  # Timezone locale per parsing timestamp

    # Logging
    log_level: str = "INFO"  # DEBUG, INFO, WARNING, ERROR, CRITICAL

    # Auto-fetch service
    auto_fetch_check_interval: int = 1  # Intervallo in minuti per controllare le stazioni
    auto_fetch_timeout: int = 10  # Timeout in secondi per fetch singola stazione
    auto_fetch_cycle_timeout: int = 55  # Timeout in secondi per intero ciclo (5 minuti)

    class Config:
        env_file = ".env"
        case_sensitive = False

@lru_cache()
def get_settings():
    return Settings()

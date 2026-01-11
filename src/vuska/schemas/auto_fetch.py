from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from datetime import datetime
from enum import Enum


class SourceType(str, Enum):
    """Tipi di parser supportati per auto-fetch e import manuale"""
    WDDAILYLOG = "wddailylog"
    WVIEW = "wview"
    WEATHERDISPLAY = "weatherdisplay"
    WEATHERLINK = "weatherlink"
    # Aggiungi qui nuovi parser quando li implementi
    # DAVIS_WEATHERLINK = "davis_weatherlink"
    # ECOWITT = "ecowitt"


class AutoFetchConfig(BaseModel):
    """
    Schema per configurazione auto-fetch di una stazione.

    Esempio:
    {
        "enabled": true,
        "source_type": "wddailylog",
        "url": "http://meteo.example.com/wddailylog.txt",
        "interval_minutes": 15,
        "last_fetch": "2025-01-20T10:30:00",
        "fetcher_options": {
            "timezone": "Europe/Rome",
            "encoding": "utf-8"
        }
    }
    """
    enabled: bool = Field(default=False, description="Abilita/disabilita auto-fetch")
    source_type: SourceType = Field(
        ...,
        description="Tipo di parser registrato"
    )
    url: str = Field(..., description="URL da cui fetchare i dati")
    interval_minutes: int = Field(
        default=15,
        ge=5,
        le=1440,
        description="Intervallo fetch in minuti (min 5, max 1440=24h)"
    )
    last_fetch: Optional[datetime] = Field(
        default=None,
        description="Timestamp ultimo fetch (aggiornato automaticamente)"
    )
    fetcher_options: Dict[str, Any] = Field(
        default_factory=dict,
        description="Opzioni specifiche per fetch/parser (credenziali, header, timezone, ecc.)"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "enabled": True,
                "source_type": "weatherlink",
                "url": "https://api.weatherlink.com/v2/current/12345?api-key=API_KEY",
                "interval_minutes": 15,
                "fetcher_options": {
                    "weatherlink_api_secret": "API_SECRET"
                }
            }
        }


class AutoFetchStatus(BaseModel):
    """Status del servizio auto-fetch per una stazione"""
    station_id: int
    station_name: str
    enabled: bool
    last_fetch: Optional[datetime]
    next_fetch: Optional[datetime]
    total_fetches: int = 0
    last_error: Optional[str] = None

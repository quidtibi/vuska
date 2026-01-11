from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

class RegistroModifiche(BaseModel):
    """Schema per record di modifica stazione"""
    id: int
    station_id: int
    timestamp: datetime
    user: Optional[str] = Field(None, description="Utente che ha effettuato la modifica")
    action: str = Field(..., description="Tipo di modifica (es. sensor_added, sensor_removed, calibration)")
    details: str = Field(..., description="Descrizione dettagliata della modifica")

    class Config:
        from_attributes = True


class RegistroModificheCreate(BaseModel):
    """Schema per creazione record di modifica"""
    station_id: int
    user: Optional[str] = None
    action: str = Field(..., min_length=1, max_length=50)
    details: str = Field(..., min_length=1)


class RegistroModificheUpdate(BaseModel):
    """Schema per aggiornamento record di modifica"""
    user: Optional[str] = None
    action: Optional[str] = Field(None, min_length=1, max_length=50)
    details: Optional[str] = Field(None, min_length=1)

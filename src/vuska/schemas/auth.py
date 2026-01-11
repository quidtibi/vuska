from pydantic import BaseModel, Field, validator
from typing import Optional, List
from datetime import datetime
from ..models.user import UserRole

class Token(BaseModel):
    """JWT Token response"""
    access_token: str
    token_type: str = "bearer"

class TokenData(BaseModel):
    """Dati decodificati dal token"""
    username: Optional[str] = None
    role: Optional[str] = None

class UserLogin(BaseModel):
    """Credenziali per login"""
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6)

class ChangePassword(BaseModel):
    """Cambio password utente"""
    current_password: str = Field(..., min_length=6, description="Password corrente")
    new_password: str = Field(..., min_length=6, description="Nuova password")

class UserCreate(BaseModel):
    """Creazione nuovo utente (solo per root)"""
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6)
    role: UserRole = UserRole.EDITOR
    station_ids: Optional[List[int]] = Field(default=None, description="IDs delle stazioni assegnate (solo per EDITOR)")

    @validator('station_ids')
    def validate_station_ids_for_role(cls, v, values):
        """Gli utenti ROOT non hanno stazioni assegnate"""
        if 'role' in values and values['role'] == UserRole.ROOT:
            if v is not None and len(v) > 0:
                raise ValueError("Gli utenti ROOT non possono avere stazioni assegnate")
        return v

class UserUpdate(BaseModel):
    """Aggiornamento utente"""
    password: Optional[str] = Field(None, min_length=6)
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None
    station_ids: Optional[List[int]] = None

class UserResponse(BaseModel):
    """Risposta con dati utente"""
    id: int
    username: str
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    station_ids: List[int] = Field(default_factory=list, description="IDs delle stazioni assegnate")

    class Config:
        from_attributes = True

class UserWithStations(UserResponse):
    """Utente con dettagli completi delle stazioni"""
    stations: List[dict] = Field(default_factory=list, description="Dettagli delle stazioni assegnate")

    class Config:
        from_attributes = True

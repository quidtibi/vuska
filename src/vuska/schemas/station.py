from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from . import measure_type as measure_type_schemas

class StationBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    enabled: bool = True
    latitude: Optional[float] = Field(None, ge=-90, le=90, description="Latitude in decimal degrees")
    longitude: Optional[float] = Field(None, ge=-180, le=180, description="Longitude in decimal degrees")
    altitude: Optional[float] = Field(None, description="Altitude in meters")
    description: Optional[str] = Field(None, description="Detailed station description")

class StationCreate(StationBase):
    measure_type_ids: List[int] = Field(default_factory=list)

class StationUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    enabled: Optional[bool] = None
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    altitude: Optional[float] = None
    description: Optional[str] = None
    measure_type_ids: Optional[List[int]] = None

class Station(StationBase):
    id: int
    slug: str
    created_at: datetime
    updated_at: datetime
    last_measurement_at: Optional[datetime] = None
    measure_types: List[measure_type_schemas.MeasureType] = []

    class Config:
        from_attributes = True

class StationWithApiKey(Station):
    """Used only at creation to return the API key"""
    api_key: str

from pydantic import BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime
import re

def validate_name_common(v: Optional[str]) -> Optional[str]:
    """Validate that name contains only letters, numbers and dashes"""
    if v is None:
        return v
    if not re.match(r'^[a-zA-Z0-9-]+$', v):
        raise ValueError("Name can only contain letters (a-z, A-Z), numbers (0-9) and dashes (-)")
    if v.startswith('-') or v.endswith('-'):
        raise ValueError("Name cannot start or end with a dash")
    if '--' in v:
        raise ValueError("Name cannot contain consecutive dashes")
    return v

class MeasureType(BaseModel):
    id: int
    created_at: datetime
    updated_at: datetime

    name: str = Field(..., min_length=1, max_length=50, description="Measure type name (only a-z, A-Z, 0-9, -)")
    description: Optional[str] = None
    unit: Optional[str] = Field(None, max_length=20, description="Unit of measurement (e.g., °C, hPa, %, mm)")
    minimum: Optional[float] = None
    maximum: Optional[float] = None
    aggregation_type: str = Field(default='standard', description="Aggregation type: standard, counter, only_max")

    @field_validator('name')
    @classmethod
    def validate_name(cls, v):
        return validate_name_common(v)

    @field_validator('aggregation_type')
    @classmethod
    def validate_aggregation_type(cls, v):
        allowed = ['standard', 'counter', 'only_max']
        if v not in allowed:
            raise ValueError(f"aggregation_type must be one of: {', '.join(allowed)}")
        return v

    class Config:
        from_attributes = True

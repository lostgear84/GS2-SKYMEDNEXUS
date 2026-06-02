from pydantic import BaseModel, Field
from typing import Literal

class HealthResponse(BaseModel):
    status: str = "ok"

class IncidentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    description: str = Field(min_length=5, max_length=1000)
    latitude: float
    longitude: float
    severity: Literal["low", "medium", "high", "critical"]

class IncidentOut(IncidentCreate):
    id: int
    triage_priority: str

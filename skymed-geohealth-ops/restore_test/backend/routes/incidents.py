from fastapi import APIRouter, Depends
from backend.auth import get_current_user
from shared.models import IncidentCreate, IncidentOut

router = APIRouter(prefix="/incidents", tags=["incidents"])

INCIDENTS = []

@router.get("/", response_model=list[IncidentOut])
def list_incidents(current_user: dict = Depends(get_current_user)):
    return INCIDENTS

@router.post("/", response_model=IncidentOut)
def create_incident(payload: IncidentCreate, current_user: dict = Depends(get_current_user)):
    severity_to_priority = {
        "low": "P4",
        "medium": "P3",
        "high": "P2",
        "critical": "P1",
    }
    item = IncidentOut(
        id=len(INCIDENTS) + 1,
        triage_priority=severity_to_priority[payload.severity],
        **payload.model_dump(),
    )
    INCIDENTS.append(item)
    return item

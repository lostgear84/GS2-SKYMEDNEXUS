from fastapi import APIRouter, Depends
from backend.auth import get_current_user

router = APIRouter(prefix="/aethercare", tags=["aethercare"])

@router.post("/triage")
def simulate_aethercare_triage(payload: dict, current_user: dict = Depends(get_current_user)):
    severity = payload.get("severity", "medium")
    mapping = {
        "low": {"priority": "P4", "queue": "routine"},
        "medium": {"priority": "P3", "queue": "priority"},
        "high": {"priority": "P2", "queue": "urgent"},
        "critical": {"priority": "P1", "queue": "immediate"},
    }
    result = mapping.get(severity, mapping["medium"])
    return {
        "source": "aethercare-mock",
        "received": payload,
        **result
    }

from fastapi import APIRouter

router = APIRouter(prefix="/telemetry", tags=["telemetry"])

@router.get("/")
def telemetry_status():
    return {
        "active_drones": 8,
        "avg_latency_ms": 62,
        "connectivity_status": "stable"
    }

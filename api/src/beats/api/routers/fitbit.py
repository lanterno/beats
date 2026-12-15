"""Fitbit API router — OAuth flow and status."""

from fastapi import APIRouter

from beats.api.dependencies import CurrentUserId, FitbitServiceDep
from beats.auth.integration_state import new_state, require_state

router = APIRouter(prefix="/api/fitbit", tags=["fitbit"])


@router.get("/auth-url")
async def get_auth_url(user_id: CurrentUserId, service: FitbitServiceDep) -> dict[str, str]:
    """Get the Fitbit OAuth consent URL."""
    return {"url": service.get_auth_url(new_state("fitbit", user_id))}


@router.post("/connect")
async def connect(
    code: str,
    user_id: CurrentUserId,
    service: FitbitServiceDep,
    state: str | None = None,
) -> dict:
    """Exchange an OAuth code for Fitbit tokens."""
    require_state(state, "fitbit", user_id)
    integration = await service.exchange_code(code)
    return {
        "connected": True,
        "fitbit_user_id": integration.fitbit_user_id,
    }


@router.delete("/disconnect")
async def disconnect(service: FitbitServiceDep) -> dict[str, bool]:
    """Remove the Fitbit integration."""
    deleted = await service.disconnect()
    return {"disconnected": deleted}


@router.get("/status")
async def get_status(service: FitbitServiceDep) -> dict:
    """Check if Fitbit is connected."""
    integration = await service.repo.get()
    if integration and integration.enabled:
        return {
            "connected": True,
            "fitbit_user_id": integration.fitbit_user_id,
        }
    return {"connected": False, "fitbit_user_id": None}

"""Fitbit, which nobody can connect any more.

Fitbit switched off the API and the sign-in this used on 30 October 2026. What
is left is for whoever connected before: whether a token is still kept, and
removing it. The two addresses that began a connection answer why they don't,
since the apps already installed still call them (roadmaps/biometric-sync.md).
"""

from typing import NoReturn

from fastapi import APIRouter, HTTPException, status

from beats.api.dependencies import FitbitIntegrationRepoDep

router = APIRouter(prefix="/api/fitbit", tags=["fitbit"])


def _gone() -> NoReturn:
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "code": "FITBIT_CLOSED",
            "message": "Fitbit closed the service this connected to on 30 October 2026, "
            "so it can't be connected any more.",
        },
    )


@router.get("/auth-url", deprecated=True)
async def get_auth_url() -> None:
    """410 FITBIT_CLOSED: there is no sign-in at Fitbit to send anybody to."""
    _gone()


@router.post("/connect", deprecated=True)
async def connect() -> None:
    """410 FITBIT_CLOSED: there is nobody to exchange a code with."""
    _gone()


@router.delete("/disconnect")
async def disconnect(repo: FitbitIntegrationRepoDep) -> dict[str, bool]:
    """Remove the Fitbit tokens kept from before."""
    return {"disconnected": await repo.delete()}


@router.get("/status")
async def get_status(repo: FitbitIntegrationRepoDep) -> dict:
    """Whether Fitbit tokens are still kept from before."""
    integration = await repo.get()
    if integration and integration.enabled:
        return {
            "connected": True,
            "fitbit_user_id": integration.fitbit_user_id,
        }
    return {"connected": False, "fitbit_user_id": None}

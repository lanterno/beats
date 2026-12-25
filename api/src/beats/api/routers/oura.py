"""Oura, which nobody can connect any more.

It was connected with a personal access token, and Oura has given those up.
What is left is for whoever connected before: whether a token is still kept, and
removing it. The address that took a token answers why it doesn't, since the
apps already installed still call it (roadmaps/biometric-sync.md).
"""

from fastapi import APIRouter, HTTPException, status

from beats.api.dependencies import OuraIntegrationRepoDep

router = APIRouter(prefix="/api/oura", tags=["oura"])


@router.post("/connect", deprecated=True)
async def connect() -> None:
    """410 OURA_TOKENS_ENDED: a token sent here is neither read nor kept."""
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "code": "OURA_TOKENS_ENDED",
            "message": "Oura has ended the personal access tokens this connected with, "
            "so it can't be connected any more.",
        },
    )


@router.delete("/disconnect")
async def disconnect(repo: OuraIntegrationRepoDep) -> dict[str, bool]:
    """Remove the Oura token kept from before."""
    return {"disconnected": await repo.delete()}


@router.get("/status")
async def get_status(repo: OuraIntegrationRepoDep) -> dict:
    """Whether an Oura token is still kept from before."""
    integration = await repo.get()
    if integration and integration.enabled:
        return {
            "connected": True,
            "oura_user_id": integration.oura_user_id,
        }
    return {"connected": False, "oura_user_id": None}

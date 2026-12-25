"""GitHub API router — OAuth flow and integration status."""

from fastapi import APIRouter

from beats.api.dependencies import CurrentUserId, GitHubServiceDep
from beats.auth.integration_state import new_state, require_state

router = APIRouter(prefix="/api/github", tags=["github"])


@router.get("/auth-url")
async def get_auth_url(user_id: CurrentUserId, service: GitHubServiceDep):
    """Get the GitHub OAuth consent URL to start the connection flow."""
    return {"url": service.get_auth_url(new_state("github", user_id))}


@router.post("/connect")
async def connect_github(
    code: str,
    user_id: CurrentUserId,
    service: GitHubServiceDep,
    state: str | None = None,
):
    """Exchange an OAuth authorization code for a token and store the integration."""
    require_state(state, "github", user_id)
    integration = await service.exchange_code(code)
    return {
        "connected": True,
        "github_username": integration.github_username,
    }


@router.delete("/disconnect")
async def disconnect_github(service: GitHubServiceDep):
    """Remove the GitHub integration."""
    deleted = await service.disconnect()
    return {"disconnected": deleted}


@router.get("/status")
async def github_status(service: GitHubServiceDep):
    """Check if a GitHub integration is connected. `available` is false on a
    server without GitHub's client id and secret, where none can be."""
    integration = await service.repo.get()
    return {
        "available": service.configured,
        "connected": integration is not None and integration.enabled,
        "github_username": integration.github_username if integration else None,
    }

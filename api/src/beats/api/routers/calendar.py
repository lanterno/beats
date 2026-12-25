"""Calendar API router — Google Calendar OAuth and event fetching."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Query

from beats.api.dependencies import CalendarServiceDep, CurrentUserId
from beats.auth.integration_state import new_state, require_state

router = APIRouter(prefix="/api/calendar", tags=["calendar"])


@router.get("/auth-url")
async def get_auth_url(user_id: CurrentUserId, service: CalendarServiceDep):
    """Get the Google OAuth consent URL to start the connection flow."""
    return {"url": service.get_auth_url(new_state("calendar", user_id))}


@router.post("/connect")
async def connect_calendar(
    code: str,
    user_id: CurrentUserId,
    service: CalendarServiceDep,
    state: str | None = None,
):
    """Exchange an OAuth authorization code for tokens and store the integration."""
    require_state(state, "calendar", user_id)
    integration = await service.exchange_code(code)
    return {"connected": True, "provider": integration.provider}


@router.get("/events")
async def get_calendar_events(
    service: CalendarServiceDep,
    start: str = Query(
        default_factory=lambda: datetime.now(UTC).replace(hour=0, minute=0, second=0).isoformat()
    ),
    end: str = Query(
        default_factory=lambda: (
            datetime.now(UTC).replace(hour=0, minute=0, second=0) + timedelta(days=1)
        ).isoformat()
    ),
):
    """Fetch calendar events in a time range."""
    start_dt = datetime.fromisoformat(start)
    end_dt = datetime.fromisoformat(end)
    events = await service.fetch_events(start_dt, end_dt)
    return events


@router.delete("/disconnect")
async def disconnect_calendar(service: CalendarServiceDep):
    """Remove the Google Calendar integration."""
    deleted = await service.disconnect()
    return {"disconnected": deleted}


@router.get("/status")
async def calendar_status(service: CalendarServiceDep):
    """Check if a calendar integration is connected. `available` is false on a
    server without Google's client id and secret, where none can be."""
    integration = await service.repo.get()
    return {
        "available": service.configured,
        "connected": integration is not None and integration.enabled,
        "provider": integration.provider if integration else None,
    }

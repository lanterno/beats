"""Google Health: connecting it, what the assistant may read of it, and ending it
(docs/body-data.md). The figures themselves are `/api/biometrics`."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from beats.api.dependencies import CurrentUserId
from beats.auth.integration_state import is_state, new_state, require_state
from beats.domain.google_health import (
    HEART,
    SLEEP,
    GoogleHealth,
    HealthEnded,
    HealthUnreachable,
    NothingGranted,
    NotLinked,
)
from beats.infrastructure.google_health import google_health_of

router = APIRouter(prefix="/api/google-health", tags=["google-health"])


def get_google_health(user_id: CurrentUserId) -> GoogleHealth:
    return google_health_of(user_id)


GoogleHealthDep = Annotated[GoogleHealth, Depends(get_google_health)]


class GoogleHealthStatus(BaseModel):
    """`available` is false on a server without a Google client for it. `ended` is an
    access that Google or the person took back. `days_kept` is whether any day read
    before is still here, which after disconnecting is for the person to delete."""

    available: bool
    connected: bool
    ended: bool
    sleep: bool
    heart: bool
    assistant_reads: bool
    read_at: datetime | None
    days_kept: bool


class AssistantReads(BaseModel):
    allowed: bool


class Disconnected(BaseModel):
    """`revoked` is false when Google didn't confirm: the access can be taken away in
    the Google account too."""

    revoked: bool


def _refused(code: str, message: str, status_code: int = status.HTTP_409_CONFLICT) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def _require_available(health: GoogleHealth) -> None:
    if not health.available:
        raise _refused("GOOGLE_HEALTH_NOT_OFFERED", "Google Health isn't set up on this server.")


@router.get("/status")
async def get_status(health: GoogleHealthDep) -> GoogleHealthStatus:
    connection = await health.connection()
    return GoogleHealthStatus(
        available=health.available,
        connected=connection is not None,
        ended=connection is not None and connection.ended_at is not None,
        sleep=connection is not None and SLEEP in connection.scopes,
        heart=connection is not None and HEART in connection.scopes,
        assistant_reads=connection is not None and connection.assistant_reads,
        read_at=connection.read_at if connection else None,
        days_kept=await health.days_kept(),
    )


@router.get("/auth-url")
async def get_auth_url(
    user_id: CurrentUserId, health: GoogleHealthDep, assistant_reads: bool = False
) -> dict[str, str]:
    """Where to send the browser. Whether the assistant may read the figures goes with
    it, signed, so that the answer kept is the one given beside what it is about."""
    _require_available(health)
    service = "google_health_assistant" if assistant_reads else "google_health"
    return {"url": health.auth_url(new_state(service, user_id))}


@router.post("/connect")
async def connect(
    code: str, user_id: CurrentUserId, health: GoogleHealthDep, state: str | None = None
) -> dict[str, bool]:
    _require_available(health)
    assistant_reads = is_state(state, "google_health_assistant", user_id)
    if not assistant_reads:
        require_state(state, "google_health", user_id)
    try:
        await health.connect(code, assistant_reads=assistant_reads)
    except NothingGranted:
        raise _refused(
            "GOOGLE_HEALTH_NOTHING_GRANTED",
            "Neither sleep nor heart figures were allowed on Google's page, so nothing was "
            "connected. Press Connect again and leave at least one ticked.",
        ) from None
    except NotLinked:
        raise _refused(
            "GOOGLE_HEALTH_NOT_LINKED",
            "This Google account has no Google Health profile yet. Open the Google Health app, "
            "sign in with the same account, then press Connect again.",
        ) from None
    except HealthEnded:
        raise _refused(
            "GOOGLE_HEALTH_CODE_SPENT", "That sign-in at Google has expired. Press Connect again."
        ) from None
    except HealthUnreachable:
        raise _refused(
            "GOOGLE_HEALTH_UNREACHABLE",
            "Google didn't answer as expected. Try again in a few minutes.",
            status.HTTP_502_BAD_GATEWAY,
        ) from None
    return {"connected": True}


@router.put("/assistant")
async def set_assistant_reads(body: AssistantReads, health: GoogleHealthDep) -> AssistantReads:
    if not await health.allow_assistant(body.allowed):
        raise _refused("GOOGLE_HEALTH_NOT_CONNECTED", "Google Health isn't connected.")
    return body


@router.delete("")
async def disconnect(figures: Literal["keep", "delete"], health: GoogleHealthDep) -> Disconnected:
    """End the access here and at Google. `figures` has no default: whether the days
    already read are deleted is for the person to say."""
    revoked = await health.disconnect(delete_figures=figures == "delete")
    return Disconnected(revoked=revoked is not False)

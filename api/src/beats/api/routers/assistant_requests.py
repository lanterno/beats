"""What the person's assistants ask them to approve: a past session, days off,
a week's plan (docs/mcp.md).

For the signed-in person alone. The prefix is no device token's and no MCP
token's, so an assistant cannot approve what it asked for, and no
organisation's route and no webhook tells of a request. Approving takes the
session and no fresh sign-in: it writes what the same session can write by
hand.
"""

from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from beats.api.dependencies import AssistantRequestsDep, BeatRepoDep, WeeklyPlanRepoDep
from beats.domain.models import AssistantRequest, DaysOffToMark, PlanToSet, SessionToLog
from beats.infrastructure.project_repositories import BeatRepository
from beats.infrastructure.repositories import WeeklyPlanRepository

router = APIRouter(prefix="/api/assistant-requests", tags=["account"])


class OverlappingSession(BaseModel):
    id: str
    project_id: str
    start: datetime
    # Null for the timer that is running.
    end: datetime | None


class SessionAskedInfo(BaseModel):
    project_id: str
    start: datetime
    end: datetime
    # The sessions the person has already at that time, on any project. They
    # may approve over them, as the app lets them log over them by hand. Null in
    # the list, which does not look for them: it is read on every visit to the
    # home page, and each look goes through the sessions of years.
    overlaps: list[OverlappingSession] | None


class DaysOffAskedInfo(BaseModel):
    project_id: str
    # The range asked for, and the days in it that are marked: its weekdays
    # that are no holiday of the contract's.
    start: date
    end: date
    days: list[date]
    # "vacation", "sick" or "other".
    type: str
    half_day: bool


class PlanTargetInfo(BaseModel):
    project_id: str
    hours: float
    # What the plan says now; null for no target.
    hours_now: float | None


class PlanAskedInfo(BaseModel):
    week_of: date
    # Every target the plan has that is not here stays as it is.
    targets: list[PlanTargetInfo]


class AssistantRequestInfo(BaseModel):
    id: str
    # The name the assistant's token had when it asked.
    assistant: str
    # The site that vouches for that name, when the assistant signed in and so
    # chose it itself; null for a token, which the person named.
    client_domain: str | None
    # "session.log", "day_off.mark" or "plan.set", and the one of the three
    # below it that says what. A string here, so that a client reads a list
    # holding one it does not know yet: that has none of the three.
    kind: str
    session: SessionAskedInfo | None = None
    days_off: DaysOffAskedInfo | None = None
    plan: PlanAskedInfo | None = None
    # "expired" is one nobody decided in time.
    state: Literal["pending", "approved", "declined", "expired"]
    # The ids of what the approval wrote: the session's, the absences', the plan's.
    written: list[str]
    at: datetime
    decided_at: datetime | None
    expires_at: datetime


async def _overlaps(
    request: AssistantRequest, change: SessionToLog, beats: BeatRepository
) -> list[OverlappingSession]:
    return [
        OverlappingSession(
            id=beat.id or "", project_id=beat.project_id, start=beat.start, end=beat.end
        )
        for beat in await beats.list_overlapping(change.start, change.end)
        # Once approved, it is there itself.
        if beat.id not in request.written
    ]


async def _info(
    request: AssistantRequest, beats: BeatRepository | None, plans: WeeklyPlanRepository
) -> AssistantRequestInfo:
    """The request beside what the account has now; without `beats`, not beside
    its sessions."""
    change = request.change
    info = AssistantRequestInfo(
        id=request.id or "",
        assistant=request.assistant,
        client_domain=request.client_domain,
        kind=change.kind,
        state="expired" if request.has_expired(datetime.now(UTC)) else request.state,
        written=request.written,
        at=request.at,
        decided_at=request.decided_at,
        expires_at=request.expires_at,
    )
    match change:
        case SessionToLog():
            info.session = SessionAskedInfo(
                **change.model_dump(exclude={"kind"}),
                overlaps=None if beats is None else await _overlaps(request, change, beats),
            )
        case DaysOffToMark():
            info.days_off = DaysOffAskedInfo(**change.model_dump(exclude={"kind"}))
        case PlanToSet():
            plan = await plans.get_by_week(change.week_of)
            now = plan.targets() if plan is not None else {}
            info.plan = PlanAskedInfo(
                week_of=change.week_of,
                targets=[
                    PlanTargetInfo(
                        project_id=target.project_id,
                        hours=target.hours,
                        hours_now=now.get(target.project_id),
                    )
                    for target in change.targets
                ],
            )
    return info


@router.get("", response_model=list[AssistantRequestInfo])
async def list_assistant_requests(
    requests: AssistantRequestsDep, plans: WeeklyPlanRepoDep
) -> list[AssistantRequestInfo]:
    """Those waiting for the person, newest first. One whose assistant's token
    was revoked or has lapsed is not among them."""
    return [await _info(request, None, plans) for request in await requests.pending()]


@router.get("/{request_id}", response_model=AssistantRequestInfo)
async def get_assistant_request(
    request_id: str, requests: AssistantRequestsDep, beats: BeatRepoDep, plans: WeeklyPlanRepoDep
) -> AssistantRequestInfo:
    """One, waiting or decided, for the few days it is kept. 404
    ASSISTANT_REQUEST_NOT_FOUND for anybody else's."""
    return await _info(await requests.get(request_id), beats, plans)


@router.post("/{request_id}/approve", response_model=AssistantRequestInfo)
async def approve_assistant_request(
    request_id: str, requests: AssistantRequestsDep, beats: BeatRepoDep, plans: WeeklyPlanRepoDep
) -> AssistantRequestInfo:
    """Write what was asked for. Once: 409 ASSISTANT_REQUEST_DECIDED the second
    time, ASSISTANT_REQUEST_EXPIRED when it waited too long. What the app
    refuses by hand is refused here with the same code, such as
    PERIOD_APPROVED, and the request waits on. 409
    ASSISTANT_REQUEST_PARTLY_WRITTEN names the days off that were marked when
    something failed between two of them."""
    return await _info(await requests.approve(request_id), beats, plans)


@router.post("/{request_id}/decline", response_model=AssistantRequestInfo)
async def decline_assistant_request(
    request_id: str, requests: AssistantRequestsDep, beats: BeatRepoDep, plans: WeeklyPlanRepoDep
) -> AssistantRequestInfo:
    """Say no. Nothing is written, and the assistant is told when it asks again."""
    return await _info(await requests.decline(request_id), beats, plans)

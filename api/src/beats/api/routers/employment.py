"""Employment API router — stage 3 and 4 of organisations
(docs/organisations.md), under the same prefix as the organisations router
and the same rules: every route resolves the caller's membership first, a
non-member reads 404, and no device token reaches any of it.

Who may do what is the roles' three capabilities (`OrgRole`): owners and
admins administer; owners, admins and managers decide — a manager only for
the members of their teams (403 OUTSIDE_MANAGER_SCOPE); everyone above a
member reads the record. The timesheet lock these routes create is enforced
in the member-side services, not here: a beat, absence or adjustment dated
inside an approved month answers 409 PERIOD_APPROVED wherever it is written.
"""

import http
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field, StringConstraints, ValidationInfo, field_validator

from beats.api.dependencies import (
    CurrentUserId,
    OrganisationServiceDep,
    absence_repository_for,
    adjustment_repository_for,
    beat_repository_for,
)
from beats.api.instants import Worked
from beats.api.params import MonthQuery
from beats.api.read_only import refuse_read_only
from beats.api.schemas import AdjustmentResponse
from beats.api.schemas_month_sheet import MonthSheetResponse, month_sheet_response
from beats.domain.employment import EmploymentService
from beats.domain.models import (
    AbsenceType,
    ActorKind,
    BalanceAdjustment,
    BalanceAdjustmentFields,
    CompanyHoliday,
    Contract,
    ContractReach,
    CountedBy,
    CountedDays,
    FrozenMonth,
    OrgAbsenceRequest,
    OrgAssignment,
    OrgTeam,
    OrgTimesheet,
    RequestStatus,
    TimesheetEvent,
    TimesheetStatus,
)
from beats.domain.organisation_record import record_csv
from beats.domain.organisations import OrgLabels

router = APIRouter(
    prefix="/api/organisations",
    tags=["Employment"],
    responses={404: {"description": "Not found"}},
    dependencies=[Depends(refuse_read_only)],
)


# --- schemas -----------------------------------------------------------------


class TeamRequest(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    member_ids: list[str] = Field(default_factory=list, max_length=500)


class TeamResponse(BaseModel):
    id: str
    name: str
    member_ids: list[str]


class ManagedContractRequest(BaseModel):
    """The employer's contract on an assignment. `managed` true takes the
    terms under the organisation's hand; false hands them back. `contract`
    left null keeps what the assignment has.

    `reach` has the contract count the member's hours on all of the
    organisation's projects, from `from_day` or, where that is null, from the
    contract's first day. Null counts this project alone; left out, it stays as
    it is."""

    contract: Contract | None = None
    managed: bool
    reach: ContractReach | None = None


class ManagedContractResponse(BaseModel):
    """`reach_taken_by` is the person's contract on another project that counts
    their hours on all of them on some of the same days, so that this one
    cannot (409 CONTRACT_REACH_TAKEN); null when none does."""

    project_id: str
    user_id: str
    managed: bool
    contract: Contract | None
    reach: ContractReach | None
    reach_taken_by: CountedBy | None


class ReachBalancesResponse(BaseModel):
    """The contract's balance on `as_of`, today in the organisation's timezone:
    as it counts now and as it would with the reach chosen. Null where the record
    has none to show."""

    as_of: date
    current: float | None
    chosen: float | None


class CompanyHolidaysLeftOut(BaseModel):
    """Somebody on the project whose contract is not written: it is their own,
    or there is none."""

    name: str | None
    has_contract: bool


class CompanyHolidaysResponse(BaseModel):
    """The days every contract written here has in the year, how many
    contracts that is, and who is left out."""

    year: int
    days: list[CompanyHoliday]
    people: int
    left_out: list[CompanyHolidaysLeftOut]


class CompanyHolidaysRequest(BaseModel):
    """What to change of one year: `days` are added, or renamed where the date
    is there already, and `remove` taken away. A day in neither is left alone."""

    year: int = Field(ge=1, le=9999)
    days: list[CompanyHoliday] = Field(default_factory=list, max_length=366)
    remove: list[date] = Field(default_factory=list, max_length=366)

    @field_validator("days")
    @classmethod
    def one_a_day_in_the_year(
        cls, days: list[CompanyHoliday], info: ValidationInfo
    ) -> list[CompanyHoliday]:
        _check_in_year([day.date for day in days], info)
        if len({day.date for day in days}) != len(days):
            raise ValueError("two company holidays on one date")
        return days

    @field_validator("remove")
    @classmethod
    def removed_in_the_year(cls, remove: list[date], info: ValidationInfo) -> list[date]:
        _check_in_year(remove, info)
        if {day.date for day in info.data.get("days", [])} & set(remove):
            raise ValueError("a date is both given and taken away")
        return remove


def _check_in_year(dates: list[date], info: ValidationInfo) -> None:
    # `year` is missing only when it failed itself, and then its error is the answer.
    year = info.data.get("year")
    if year is not None and any(day.year != year for day in dates):
        raise ValueError(f"every date must be in {year}")


class CompanyHolidaysChanged(BaseModel):
    changed: int  # contracts written; one that already had it all is not


class EnterTimeRequest(BaseModel):
    start: Worked
    end: Worked
    note: Annotated[str, StringConstraints(max_length=500)] | None = None


class AbsenceRequestBody(BaseModel):
    project_id: str
    date: date
    type: AbsenceType
    half_day: bool = False
    note: Annotated[str, StringConstraints(max_length=500)] | None = None


class AbsenceRequestResponse(BaseModel):
    """A request as its decider and its asker read it. The names come with
    it: a decider reads a project's name here, having no right to the
    organisation's project list, and a member who has since left is still
    named rather than left as an id."""

    id: str
    project_id: str
    project_name: str | None
    user_id: str
    member_name: str | None
    date: date
    type: AbsenceType
    half_day: bool
    note: str | None
    status: RequestStatus
    requested_at: datetime
    decided_at: datetime | None
    decided_by: str | None
    decided_by_name: str | None
    comment: str | None


class DecisionBody(BaseModel):
    approve: bool
    comment: Annotated[str, StringConstraints(max_length=500)] | None = None


class SubmitTimesheetBody(BaseModel):
    project_id: str
    month: date  # any day of it; the 1st is stored


class TimesheetResponse(BaseModel):
    """A timesheet as both sides read it. `frozen` is set only while
    approved: the figures as approval saw them, which the lock then keeps.
    The names come with it, for the reasons `AbsenceRequestResponse` gives."""

    id: str
    project_id: str
    project_name: str | None
    user_id: str
    member_name: str | None
    month: date
    status: TimesheetStatus
    submitted_at: datetime
    decided_at: datetime | None
    decided_by: str | None
    decided_by_name: str | None
    comment: str | None
    frozen: FrozenMonth | None
    # Set while the contract behind an approved month has moved since it
    # was approved (decision 23): the month is still approved and locked,
    # `frozen` is still the record, and a decider decides whether to reopen.
    superseded_at: datetime | None
    superseded_by: str | None
    superseded_by_name: str | None
    # The projects whose contract counts hours of this month, which are then in
    # their sheet too, and whether that is all of them (decision 39).
    counted_by: list[str]
    counted_whole: bool
    # On the reader's own sheet, the days on their other projects that it keeps
    # closed while it is approved, worked on or not. Empty on anybody else's.
    counted_days: list[CountedDays]
    # Whether the employer can write a contract here: on a day job the member
    # is still on.
    takes_contract: bool
    history: list[TimesheetEvent]


class ReopenBody(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class AuditEventResponse(BaseModel):
    at: datetime
    actor_user_id: str | None
    # member | system | operator — how an admin tells an act of ours from an
    # act of theirs. The SPA says "by LifePete" for an operator's.
    actor_kind: str | None
    event: str
    subject_user_id: str | None
    project_id: str | None
    details: dict


class MyAuditEventResponse(BaseModel):
    """One entry about the caller, as the caller reads it: no ids of anyone
    else, the acting member by the name they joined under (which every
    member already reads off `/members`, and on their own sheets and
    requests as `decided_by_name`), and only the details a member may read
    (`MEMBER_AUDIT_DETAILS`)."""

    at: datetime
    event: str
    # member | system | operator. An operator's act names no one: its id is
    # never in the organisation's log.
    actor_kind: ActorKind
    by_you: bool
    # A member's name when a member other than the caller acted; None for the
    # caller's own acts, the system's and the operator's, and an actor whose
    # account was erased.
    actor_name: str | None
    project_id: str | None
    project_name: str | None
    details: dict


def _contract(assignment: OrgAssignment, taken_by: CountedBy | None) -> ManagedContractResponse:
    return ManagedContractResponse(
        project_id=assignment.project_id,
        user_id=assignment.user_id,
        managed=assignment.contract_managed,
        contract=assignment.contract,
        reach=assignment.reach,
        reach_taken_by=taken_by,
    )


def _team(team: OrgTeam) -> TeamResponse:
    return TeamResponse(id=team.id or "", name=team.name, member_ids=team.member_ids)


def _request(request: OrgAbsenceRequest, labels: OrgLabels) -> AbsenceRequestResponse:
    return AbsenceRequestResponse(
        **request.model_dump(exclude={"organisation_id"}),
        project_name=labels.projects.get(request.project_id),
        member_name=labels.members.get(request.user_id),
        decided_by_name=labels.members.get(request.decided_by) if request.decided_by else None,
    )


async def _sheets(
    service: EmploymentService, organisation_id: str, reader: str, sheets: list[OrgTimesheet]
) -> list[TimesheetResponse]:
    labels = await service.labels(organisation_id)
    standings = await service.standings(organisation_id, sheets)
    return [
        TimesheetResponse(
            **sheet.model_dump(exclude={"organisation_id", "counted_days"}),
            counted_days=(sheet.counted_days or []) if sheet.user_id == reader else [],
            project_name=labels.projects.get(sheet.project_id),
            member_name=labels.members.get(sheet.user_id),
            decided_by_name=labels.members.get(sheet.decided_by) if sheet.decided_by else None,
            superseded_by_name=(
                labels.members.get(sheet.superseded_by) if sheet.superseded_by else None
            ),
            **standings[sheet.project_id, sheet.user_id, sheet.month]._asdict(),
        )
        for sheet in sheets
    ]


# --- teams (stage 4) ----------------------------------------------------------


@router.get("/{organisation_id}/teams", response_model=list[TeamResponse])
async def list_teams(organisation_id: str, user_id: CurrentUserId, service: OrganisationServiceDep):
    """The teams, for anyone who reads the record — a manager's scope is the
    teams they are in."""
    return [_team(t) for t in await service.teams(organisation_id, user_id)]


@router.post(
    "/{organisation_id}/teams", status_code=http.HTTPStatus.CREATED, response_model=TeamResponse
)
async def create_team(
    organisation_id: str,
    body: TeamRequest,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """A team: a name and who is in it. Ids that are not active members are
    dropped. Admins."""
    return _team(await service.create_team(organisation_id, user_id, body.name, body.member_ids))


@router.put("/{organisation_id}/teams/{team_id}", response_model=TeamResponse)
async def update_team(
    organisation_id: str,
    team_id: str,
    body: TeamRequest,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """Replace a team's name and members. Admins."""
    return _team(
        await service.update_team(organisation_id, user_id, team_id, body.name, body.member_ids)
    )


@router.delete("/{organisation_id}/teams/{team_id}", status_code=http.HTTPStatus.NO_CONTENT)
async def delete_team(
    organisation_id: str, team_id: str, user_id: CurrentUserId, service: OrganisationServiceDep
) -> Response:
    """Delete a team: its managers lose that scope, nothing else changes. Admins."""
    await service.delete_team(organisation_id, user_id, team_id)
    return Response(status_code=http.HTTPStatus.NO_CONTENT)


# --- managed contracts (stage 3) ------------------------------------------------


@router.get(
    "/{organisation_id}/projects/{project_id}/members/{member_user_id}/contract",
    response_model=ManagedContractResponse,
)
async def read_managed_contract(
    organisation_id: str,
    project_id: str,
    member_user_id: str,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """The assignment's contract and what it counts, for the decider editing
    it."""
    return _contract(
        *await service.read_contract(organisation_id, user_id, project_id, member_user_id)
    )


@router.get(
    "/{organisation_id}/projects/{project_id}/members/{member_user_id}/contract/balances",
    response_model=ReachBalancesResponse,
)
async def read_reach_balances(
    organisation_id: str,
    project_id: str,
    member_user_id: str,
    all_projects: bool,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
    from_day: date | None = None,
):
    """What a choice of hours would do to today's balance, stored nowhere: with
    `all_projects` the stored contract as it would count the member's hours on
    all of the organisation's projects, from `from_day` or its first day, else
    on this project alone. Refused as the write of it would be (409
    NOT_A_DAY_JOB, CONTRACT_REACH_TAKEN, REACH_BEFORE_KEPT). Deciders; a manager for their
    teams."""
    reach = ContractReach(from_day=from_day) if all_projects else None
    found = await service.reach_balances(
        organisation_id, user_id, project_id, member_user_id, reach
    )
    return ReachBalancesResponse(as_of=found.as_of, current=found.current, chosen=found.chosen)


@router.put(
    "/{organisation_id}/projects/{project_id}/members/{member_user_id}/contract",
    response_model=ManagedContractResponse,
)
async def set_managed_contract(
    organisation_id: str,
    project_id: str,
    member_user_id: str,
    body: ManagedContractRequest,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """Write the employer's contract on an assignment, or hand it back
    (docs/organisations.md, stage 3). Taking a contract under management
    starts from the terms the member recorded — nothing is rewritten
    silently — and from then on the member's own contract, absence and
    adjustment writes answer 409 CONTRACT_MANAGED. Deciders; a manager for
    their teams.

    Only a day job carries a contract (409 NOT_A_DAY_JOB), and a first day
    moved later past one of the member's balance adjustments is refused
    (409 ADJUSTMENT_BEFORE_START) — the same rules the member's own route
    keeps, which is why the member's adjustments are passed in.

    With a `reach` the contract counts the member's hours on the
    organisation's other projects too, but for days a contract of their own
    covers (decision 39). One contract at a time may (409
    CONTRACT_REACH_TAKEN, naming the other), and none from a day whose entries
    the retention period has ended for (409 REACH_BEFORE_KEPT). Handing the
    contract back leaves it as it is (409 NOT_MANAGED for another)."""
    saved = await service.set_contract(
        organisation_id,
        user_id,
        project_id,
        member_user_id,
        body.contract,
        body.managed,
        adjustment_repository_for(member_user_id),
        body.reach,
        keep_reach="reach" not in body.model_fields_set,
    )
    return _contract(*saved)


@router.get(
    "/{organisation_id}/projects/{project_id}/company-holidays",
    response_model=CompanyHolidaysResponse,
)
async def read_company_holidays(
    organisation_id: str,
    project_id: str,
    year: Annotated[int, Query(ge=1, le=9999)],
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """The company holidays that every contract the organisation manages on a
    day job has in `year`, and who is left out. Deciders; a manager reads
    the people of their teams alone. 409 NOT_A_DAY_JOB on another kind."""
    found = await service.company_holidays(organisation_id, user_id, project_id, year)
    return CompanyHolidaysResponse(
        year=year,
        days=found.days,
        people=found.people,
        left_out=[
            CompanyHolidaysLeftOut(name=name, has_contract=has_contract)
            for name, has_contract in found.left_out
        ],
    )


@router.put(
    "/{organisation_id}/projects/{project_id}/company-holidays",
    response_model=CompanyHolidaysChanged,
)
async def set_company_holidays(
    organisation_id: str,
    project_id: str,
    body: CompanyHolidaysRequest,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """Give everybody on a day job the same company holidays: one contract
    write, checked and audited, for each person whose contract the
    organisation manages (docs/organisations.md, decision 21). Deciders; a
    manager for their teams. Where one contract would refuse, none is
    written. A day somebody's contract lists as a public holiday not given
    is a day off while the company day is on it, and that list is kept."""
    return CompanyHolidaysChanged(
        changed=await service.set_company_holidays(
            organisation_id,
            user_id,
            project_id,
            body.year,
            body.days,
            body.remove,
            adjustment_repository_for,
        )
    )


@router.post(
    "/{organisation_id}/projects/{project_id}/members/{member_user_id}/adjustments",
    status_code=http.HTTPStatus.CREATED,
    response_model=AdjustmentResponse,
)
async def enter_adjustment(
    organisation_id: str,
    project_id: str,
    member_user_id: str,
    body: BalanceAdjustmentFields,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """A balance adjustment — a payout, a reset, a cap — on a managed
    assignment: the employer's act, audited, on the member's own balance.
    The member's route answers 409 CONTRACT_MANAGED there, but for changing
    the member's own; this one answers 409 NOT_MANAGED where the member still
    writes their own. The adjustment is marked `entered_by` the caller and
    replaces one the employer entered on that day, never the member's own
    (409 MEMBER_ADJUSTMENT)."""
    saved = await service.enter_adjustment(
        organisation_id,
        user_id,
        project_id,
        member_user_id,
        adjustment_repository_for(member_user_id),
        BalanceAdjustment(
            project_id=project_id,
            date=body.date,
            kind=body.kind,
            hours=body.hours,
            note=body.note,
        ),
    )
    return saved.model_dump(mode="json")


@router.post(
    "/{organisation_id}/projects/{project_id}/members/{member_user_id}/entries",
    status_code=http.HTTPStatus.CREATED,
)
async def enter_time(
    organisation_id: str,
    project_id: str,
    member_user_id: str,
    body: EnterTimeRequest,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """Enter a finished session for a member (docs/organisations.md, stage
    3): the entry lands on the member's own timeline, stamped as the
    organisation's record and marked with who entered it, and the act is in
    the audit log. Refused inside an approved month, of this project or of
    another whose contract counts these hours (409 PERIOD_APPROVED)."""
    beat = await service.enter_time(
        organisation_id,
        user_id,
        project_id,
        member_user_id,
        beat_repository_for(member_user_id),
        body.start,
        body.end,
        body.note,
    )
    return beat.model_dump(mode="json")


# --- absence requests (stage 3) ---------------------------------------------------


@router.post(
    "/{organisation_id}/absence-requests",
    status_code=http.HTTPStatus.CREATED,
    response_model=AbsenceRequestResponse,
)
async def request_absence(
    organisation_id: str,
    body: AbsenceRequestBody,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """Ask for a day off on a managed assignment. The note is addressed to
    the decider; the organisation's record never carries it (rule 3). On an
    unmanaged assignment the member books directly, as ever (409
    NOT_MANAGED here). On a day whose hours another project's contract counts,
    the day off belongs there (409 DAY_OFF_ON_CONTRACT)."""
    request = await service.request_absence(
        organisation_id,
        user_id,
        body.project_id,
        body.date,
        body.type,
        body.half_day,
        body.note,
    )
    return _request(request, await service.labels(organisation_id))


@router.get("/{organisation_id}/absence-requests", response_model=list[AbsenceRequestResponse])
async def list_absence_requests(
    organisation_id: str,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
    pending: Annotated[bool, Query(description="Only the undecided ones.")] = False,
):
    """A member's own requests; a decider's whole scope — an owner's or
    admin's everyone, a manager's their teams."""
    requests = await service.absence_requests(organisation_id, user_id, pending_only=pending)
    labels = await service.labels(organisation_id)
    return [_request(r, labels) for r in requests]


@router.post(
    "/{organisation_id}/absence-requests/{request_id}/decision",
    response_model=AbsenceRequestResponse,
)
async def decide_absence_request(
    organisation_id: str,
    request_id: str,
    body: DecisionBody,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """Approve — which books the absence, stamped as the organisation's — or
    decline with a comment. Once: a second decision answers 409. A request
    from someone no longer on the project is only declined: approving it
    answers 404 NOT_ASSIGNED."""
    decided = await service.decide_absence(
        organisation_id,
        user_id,
        request_id,
        absence_repository_for,
        approve=body.approve,
        comment=body.comment,
    )
    return _request(decided, await service.labels(organisation_id))


@router.delete(
    "/{organisation_id}/absence-requests/{request_id}", status_code=http.HTTPStatus.NO_CONTENT
)
async def withdraw_absence_request(
    organisation_id: str, request_id: str, user_id: CurrentUserId, service: OrganisationServiceDep
) -> Response:
    """Take a pending request of one's own back; a decided one stays."""
    await service.withdraw_absence(organisation_id, user_id, request_id)
    return Response(status_code=http.HTTPStatus.NO_CONTENT)


# --- timesheets (stage 3) ----------------------------------------------------------


@router.post(
    "/{organisation_id}/timesheets",
    status_code=http.HTTPStatus.CREATED,
    response_model=TimesheetResponse,
)
async def submit_timesheet(
    organisation_id: str,
    body: SubmitTimesheetBody,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """Submit a month of one's own on an organisation project, once it has
    ended in the organisation's timezone (409 MONTH_NOT_ENDED before). A
    sheet sent back or reopened resubmits the same way; an approved one is
    refused until reopened (409 TIMESHEET_APPROVED)."""
    sheet = await service.submit_timesheet(organisation_id, user_id, body.project_id, body.month)
    return (await _sheets(service, organisation_id, user_id, [sheet]))[0]


@router.get("/{organisation_id}/timesheets", response_model=list[TimesheetResponse])
async def list_timesheets(
    organisation_id: str,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
    month: MonthQuery | None = None,
):
    """A member's own sheets; a decider's or viewer's whole scope."""
    sheets = await service.timesheets(organisation_id, user_id, month=month)
    return await _sheets(service, organisation_id, user_id, sheets)


@router.get("/{organisation_id}/timesheets/{sheet_id}/figures", response_model=FrozenMonth)
async def read_timesheet_figures(
    organisation_id: str,
    sheet_id: str,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """The figures an approval would freeze as the month stands, storing
    nothing, so that whoever decides reads them first. Refused as the approval
    would be: 409 TIMESHEET_APPROVED for a month already approved, 409
    PERIOD_APPROVED while a timer still runs in it. Deciders."""
    return await service.timesheet_figures(organisation_id, user_id, sheet_id)


@router.post("/{organisation_id}/timesheets/{sheet_id}/decision", response_model=TimesheetResponse)
async def decide_timesheet(
    organisation_id: str,
    sheet_id: str,
    body: DecisionBody,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """Approve — freezing the month's figures as they stand and locking every
    write dated inside it — or send the sheet back with a comment. Approval
    waits while a stamped timer still runs in the month (409
    PERIOD_APPROVED names it). Deciders."""
    decided = await service.decide_timesheet(
        organisation_id, user_id, sheet_id, approve=body.approve, comment=body.comment
    )
    return (await _sheets(service, organisation_id, user_id, [decided]))[0]


@router.post("/{organisation_id}/timesheets/{sheet_id}/reopen", response_model=TimesheetResponse)
async def reopen_timesheet(
    organisation_id: str,
    sheet_id: str,
    body: ReopenBody,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
):
    """Lift an approved month's lock, with a reason, recorded in the sheet's
    history and the audit log. The frozen figures go with it; re-approval
    freezes afresh. Deciders."""
    reopened = await service.reopen_timesheet(organisation_id, user_id, sheet_id, body.reason)
    return (await _sheets(service, organisation_id, user_id, [reopened]))[0]


# --- the audit log and the report CSVs (stage 4) -------------------------------------


@router.get("/{organisation_id}/audit", response_model=list[AuditEventResponse])
async def read_audit(
    organisation_id: str,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
    before: Annotated[
        datetime | None, Query(description="Only events before this instant; for paging.")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
):
    """The audit log, newest first — written since the first organisation
    existed, readable from stage 4 on. Owners and admins."""
    events = await service.audit_log(organisation_id, user_id, before=before, limit=limit)
    return [
        AuditEventResponse(
            at=e.at,
            actor_user_id=e.actor_user_id,
            actor_kind=e.actor_kind,
            event=e.event,
            subject_user_id=e.subject_user_id,
            project_id=e.project_id,
            details=e.details,
        )
        for e in events
    ]


@router.get("/{organisation_id}/audit/me", response_model=list[MyAuditEventResponse])
async def read_my_audit(
    organisation_id: str,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
    before: Annotated[
        datetime | None, Query(description="Only events before this instant; for paging.")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
):
    """The audit log's entries about the caller, newest first — the part of
    "what Acme can see" that is what Acme did: time entered for them, their
    contract written, their months and days off decided, their role changed.
    Only entries whose subject is the caller, and of each only the details
    that are theirs to read. Every role, and former members, as `/visible`."""
    events = await service.my_audit_log(organisation_id, user_id, before=before, limit=limit)
    labels = await service.labels(organisation_id)
    return [
        MyAuditEventResponse(
            at=e.at,
            event=e.event,
            actor_kind=e.actor_kind or "system",
            by_you=e.actor_user_id == user_id,
            actor_name=(
                labels.members.get(e.actor_user_id)
                if e.actor_kind == "member" and e.actor_user_id and e.actor_user_id != user_id
                else None
            ),
            project_id=e.project_id,
            project_name=labels.projects.get(e.project_id) if e.project_id else None,
            details=e.details,
        )
        for e in events
    ]


@router.get(
    "/{organisation_id}/record.csv",
    response_class=Response,
    responses={200: {"description": "The month's record as CSV.", "content": {"text/csv": {}}}},
)
async def read_record_csv(
    organisation_id: str,
    month: MonthQuery,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
) -> Response:
    """The month's record as CSV, a row per entry and per day off — the report
    an accountant files. Whoever reads the record; a manager's is their teams'.
    The month is bucketed in the organisation's own timezone, not the
    caller's: a record two deciders read differently is not a record
    (#415). A `tz` the caller still sends is ignored.
    """
    record = await service.scoped_record(organisation_id, user_id, month)
    return Response(
        content=record_csv(record),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment"},
    )


@router.get("/{organisation_id}/record/sheets", response_model=list[MonthSheetResponse])
async def read_record_sheets(
    organisation_id: str, month: MonthQuery, user_id: CurrentUserId, service: OrganisationServiceDep
):
    """The month to print: a sheet per project and person of `/record`, for
    the same readers, through yesterday in the organisation's timezone. Each
    day has its first start, last end and breaks, what a contract owed, and
    the balance at its end, so the last day of a month that is over closes on
    the figure its approval stores. No balance where `/record` has none.
    Somebody who was not on the project that month and has nothing in it gets
    no sheet."""
    record = await service.scoped_record(organisation_id, user_id, month)
    return [month_sheet_response(s) for s in await service.sheets(record)]


@router.get("/{organisation_id}/visible/sheets", response_model=list[MonthSheetResponse])
async def read_visible_sheets(
    organisation_id: str, month: MonthQuery, user_id: CurrentUserId, service: OrganisationServiceDep
):
    """`/record/sheets` narrowed to the caller, as `/visible` is `/record`:
    the sheets the organisation can print about them. Members and former
    members."""
    record = await service.visible(organisation_id, user_id, month)
    return [month_sheet_response(s) for s in await service.sheets(record)]


@router.get(
    "/{organisation_id}/visible.csv",
    response_class=Response,
    responses={
        200: {
            "description": "What the organisation sees of the caller, as CSV.",
            "content": {"text/csv": {}},
        }
    },
)
async def read_visible_csv(
    organisation_id: str,
    month: MonthQuery,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
) -> Response:
    """The month the organisation holds about the caller, as the same CSV its
    record exports — the person can always take away exactly what is seen of
    them, not just read it. Members and former members, like `/visible`.
    The month is bucketed in the organisation's own timezone, not the
    caller's: a record two deciders read differently is not a record
    (#415). A `tz` the caller still sends is ignored.
    """
    record = await service.visible(organisation_id, user_id, month)
    return Response(
        content=record_csv(record),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment"},
    )


@router.get(
    "/{organisation_id}/compliance.csv",
    response_class=Response,
    responses={
        200: {"description": "The month's compliance record as CSV.", "content": {"text/csv": {}}}
    },
)
async def read_compliance_csv(
    organisation_id: str,
    month: MonthQuery,
    user_id: CurrentUserId,
    service: OrganisationServiceDep,
) -> Response:
    """The compliance record (docs/organisations.md, stage 3): per member,
    per day — first start, last end, total, every break, the week's total,
    and the warnings a working-time authority would raise, at the limits of
    the organisation's holiday country and taken over every project the
    member is on. Whoever reads the record.

    The day a late entry falls on moves the warnings, so it is the
    organisation's timezone that decides it, never the caller's (#415). A `tz` the
    caller still sends is ignored.
    """
    return Response(
        content=await service.compliance(organisation_id, user_id, month),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment"},
    )

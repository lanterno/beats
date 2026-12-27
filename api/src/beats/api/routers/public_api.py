"""The public API: what a person's own scripts read with a key (docs/public-api.md).

Every route is here, reads, and answers with a model of `api/public_models.py`.
The figures are the ones the app and the assistants are given, off the same
readers, which for a key limited to some projects find no other
(`coach/reach.py`). The words written for assistants are not passed on.

Only a key gets here (`AuthenticationMiddleware`), and the docstrings are on
lifepete.com's page about the API (`scripts/gen_docs.py`).
"""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, timedelta
from functools import partial
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response, status
from pydantic import AfterValidator

from beats.api.dependencies import known_zone
from beats.api.params import MonthQuery
from beats.api.public_models import (
    GoalSource,
    ProjectRef,
    PublicAdjustment,
    PublicBalance,
    PublicBilledClient,
    PublicBilledCurrency,
    PublicBilledMonth,
    PublicBilledSession,
    PublicBilledSessions,
    PublicBillingBudget,
    PublicBillingBudgets,
    PublicDayOff,
    PublicDaysOff,
    PublicHoliday,
    PublicPastWeek,
    PublicPlan,
    PublicProject,
    PublicProjects,
    PublicProjectWeek,
    PublicSession,
    PublicSessions,
    PublicTimer,
    PublicTimerStatus,
    PublicUnbilledProject,
    PublicVacation,
    PublicWeek,
    PublicWeeks,
)
from beats.api.routers.auth import limiter
from beats.auth.mcp_tokens import PUBLIC_API_PATH
from beats.coach.reach import build_billing
from beats.coach.reads.base import (
    EARLIEST_YEAR,
    LATEST_YEAR,
    ToolContext,
    ToolInputError,
    page_hours,
)
from beats.coach.reads.days_off import days_off_of_year, vacation_of_year
from beats.coach.reads.pages import cursor_after, position
from beats.coach.reads.sessions import names_of
from beats.coach.reads.weeks import GET_PLAN, WEEKS_AT_MOST, project_ledger
from beats.coach.tools import tool_context
from beats.domain.billing import utc_range
from beats.domain.contract_reach import counts_others
from beats.domain.contracts import round_hours
from beats.domain.exceptions import (
    NoContract,
    NotADayJob,
    NoVacationEntitlement,
    ProjectNotFound,
)
from beats.domain.holidays import HolidaySource
from beats.domain.models import (
    Absence,
    BillingBudgetScope,
    Contract,
    GoalType,
    McpToken,
    Project,
    ProjectKind,
)
from beats.domain.ports import BeatPage, BeatSearch
from beats.domain.timesheet import TIMESHEET_COLUMNS, timesheet_csv

logger = logging.getLogger(__name__)

CALLS_PER_MINUTE = "60/minute"
CALLS_PER_MINUTE_PER_ACCOUNT = "180/minute"

SESSIONS_LISTED = 100

DAY_OFF = "day off"
"""An absence in the CSV. A word of its own and not the one the tools give a
model, which may be put another way tomorrow."""

GOAL_SET_BY = {
    "work contract, after holidays and days off": "contract",
    "the person": "person",
    None: None,
}


def _key_of(request: Request) -> McpToken:
    key = getattr(request.state, "api_key", None)
    if key is None:
        # Unreachable behind the middleware, which lets nothing else in.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No API key on this request")
    return key


@dataclass(frozen=True, slots=True)
class Caller:
    """Whose key it is and on what clock. The context is built by the route and
    not before it, so a call over the limit reads nothing."""

    key: McpToken
    tz: ZoneInfo

    async def context(self) -> ToolContext:
        return await tool_context(
            self.key.user_id,
            project_ids=self.key.project_ids,
            tz=self.tz,
            billing=partial(build_billing, self.key.user_id, self.key.project_ids),
            as_written=True,
        )


def _caller(
    request: Request,
    tz: Annotated[
        str | None,
        Query(
            description="The time zone your days and weeks are in, such as Europe/Zurich. "
            "Without it, the one your browser was in when you made the key."
        ),
    ] = None,
) -> Caller:
    key = _key_of(request)
    return Caller(key, known_zone(tz or key.tz or "UTC"))


def _uncached(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


CallerDep = Annotated[Caller, Depends(_caller)]

router = APIRouter(
    prefix=PUBLIC_API_PATH.rstrip("/"), tags=["public"], dependencies=[Depends(_uncached)]
)


def _by_key(request: Request) -> str:
    return str(_key_of(request).id)


def _by_account(request: Request) -> str:
    return _key_of(request).user_id


def counted[**P, R](route: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
    """The two limits, each over all the routes together. The key's is read
    first (slowapi reads them bottom up), so a key past its own does not go on
    spending the account's."""
    per_key = limiter.shared_limit(CALLS_PER_MINUTE, scope="api-key", key_func=_by_key)
    per_account = limiter.shared_limit(
        CALLS_PER_MINUTE_PER_ACCOUNT, scope="api-account", key_func=_by_account
    )
    return per_account(per_key(route))


def _day(value: date | None) -> date | None:
    if value is not None and not EARLIEST_YEAR <= value.year <= LATEST_YEAR:
        msg = f"must be a day from {EARLIEST_YEAR} through {LATEST_YEAR}"
        raise ValueError(msg)
    return value


Day = Annotated[date | None, AfterValidator(_day)]
ProjectId = Annotated[str, Path(description="The project's id.")]
Year = Annotated[
    int | None,
    Query(ge=EARLIEST_YEAR, le=LATEST_YEAR, description="The calendar year. Default this year."),
]


# ── What the routes share ────────────────────────────────────────────


def _clock(ctx: ToolContext) -> dict[str, Any]:
    return {
        "timezone": str(ctx.tz),
        "today": ctx.today,
        "covers": "given_projects" if ctx.repos.limited else "every_project",
    }


async def _project(ctx: ToolContext, project_id: str) -> Project:
    """The same 404 for a project that is not there, is somebody else's, or
    that the key does not read."""
    for project in await ctx.every_project():
        if project.id == project_id:
            return project
    raise ProjectNotFound()


async def _day_job(ctx: ToolContext, project_id: str) -> tuple[Project, Contract]:
    project = await _project(ctx, project_id)
    if project.kind is not ProjectKind.DAY_JOB:
        raise NotADayJob()
    if project.contract is None:
        raise NoContract()
    return project, project.contract


def _ref(project: Project) -> ProjectRef:
    return ProjectRef(project_id=project.id or "", project_name=project.name)


# ── The routes ───────────────────────────────────────────────────────


@router.get("/projects")
@counted
async def list_projects(
    request: Request,
    caller: CallerDep,
    include_archived: Annotated[
        bool, Query(description="Archived projects too. Default false.")
    ] = False,
) -> PublicProjects:
    """Your projects, each with its goal. Other addresses take the id from here."""
    ctx = await caller.context()
    projects = await ctx.every_project() if include_archived else ctx.projects
    return PublicProjects(
        **_clock(ctx),
        projects=[_public_project(ctx, p) for p in projects if include_archived or not p.archived],
    )


def _public_project(ctx: ToolContext, project: Project) -> PublicProject:
    hours, goal_type, set_by = _goal_today(project, ctx.today, ctx.monday)
    return PublicProject.model_validate(
        {
            "id": project.id or "",
            "name": project.name,
            "kind": project.kind.value,
            "archived": project.archived,
            "weekly_goal_hours": page_hours(hours) if hours else None,
            "goal_type": goal_type.value if hours else None,
            "goal_set_by": set_by if hours else None,
            "contract_counts_other_projects": counts_others(project, ctx.today),
        }
    )


def _goal_today(
    project: Project, today: date, monday: date
) -> tuple[float | None, GoalType, GoalSource]:
    """The goal a script would call today's. The project's own rule
    (`Project.goal_term`) asks its week's Monday and goes on after the contract
    has ended, for a form that has to show one."""
    contract = project.contract if project.kind is ProjectKind.DAY_JOB else None
    if contract is not None and contract.ended_on is not None and contract.ended_on < today:
        return None, GoalType.TARGET, "contract"
    term = project.goal_term(today)
    if term is not None:
        return term.hours_per_week, GoalType.TARGET, "contract"
    if project.goal_term(monday) is not None:
        # A contract that set hours until this week, and sets none now.
        return None, GoalType.TARGET, "contract"
    return *project.effective_goal(monday), "person"


StartDate = Annotated[Day, Query(description="The first day. Default seven days before end_date.")]
EndDate = Annotated[Day, Query(description="The last day. Default today.")]
Cursor = Annotated[str | None, Query(description="The next_cursor of the answer before.")]


def _range(ctx: ToolContext, start_date: date | None, end_date: date | None) -> tuple[date, date]:
    end = end_date or ctx.today
    start = start_date or end - timedelta(days=7)
    if end < start:
        why = f"end_date ({end}) is before start_date ({start})"
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"message": why, "fields": [{"path": "end_date", "message": why}]},
        )
    return start, end


async def _page(
    ctx: ToolContext,
    start: date,
    end: date,
    project_ids: tuple[str, ...] | None,
    cursor: str | None,
) -> tuple[BeatPage, str | None]:
    """The finished sessions that started in these days, from where `cursor`
    says, and the cursor for those after them."""
    since, until = utc_range(start, end, ctx.tz)
    search = BeatSearch(since=since, until=until, project_ids=project_ids)
    try:
        after = position(cursor or "", search)
    except ToolInputError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_CURSOR", "message": str(exc)},
        ) from None
    page = await ctx.repos.beat.completed_page(search, after=after, limit=SESSIONS_LISTED)
    if not page.more:
        return page, None
    return page, cursor_after(page.beats[-1].start, page.beats[-1].id, search)


@router.get("/sessions")
@counted
async def list_sessions(
    request: Request,
    caller: CallerDep,
    start_date: StartDate = None,
    end_date: EndDate = None,
    project_id: Annotated[str | None, Query(description="Only this project.")] = None,
    cursor: Cursor = None,
) -> PublicSessions:
    """The finished sessions that started in a range of days, oldest first, 100 at a time."""
    ctx = await caller.context()
    start, end = _range(ctx, start_date, end_date)
    wanted = (await _project(ctx, project_id)).id if project_id is not None else None
    page, next_cursor = await _page(ctx, start, end, (wanted,) if wanted else None, cursor)
    names = await names_of(ctx, page.beats)
    return PublicSessions(
        **_clock(ctx),
        start_date=start,
        end_date=end,
        sessions=[
            PublicSession(
                id=beat.id or "",
                project_id=beat.project_id,
                project_name=names.get(beat.project_id),
                start=ctx.local(beat.start),
                end=ctx.local(beat.end or ctx.now),
                duration_seconds=round(beat.duration.total_seconds()),
                note=beat.note or None,
                tags=beat.tags,
                entered_by_organisation=beat.entered_by is not None,
            )
            for beat in page.beats
        ],
        sessions_in_all=page.count,
        hours_in_all=round(page.hours, 2),
        next_cursor=next_cursor,
    )


@router.get("/timer")
@counted
async def get_timer(request: Request, caller: CallerDep) -> PublicTimerStatus:
    """The timer that runs, if one does."""
    ctx = await caller.context()
    beat = await ctx.repos.timer.get_active()
    names = await names_of(ctx, [beat]) if beat is not None else {}
    timer = None
    # None on a project the person can no longer open, as in the app.
    if beat is not None and beat.project_id in names:
        timer = PublicTimer(
            session_id=beat.id or "",
            project_id=beat.project_id,
            project_name=names[beat.project_id],
            started=ctx.local(beat.start),
            seconds_so_far=max(0, int((ctx.now - ctx.local(beat.start)).total_seconds())),
        )
    return PublicTimerStatus(**_clock(ctx), now=ctx.local(ctx.now), timer=timer)


@router.get("/week")
@counted
async def get_week(request: Request, caller: CallerDep) -> PublicWeek:
    """This week so far: each project's hours against its goal, and the overtime balance of a
    day job."""
    ctx = await caller.context()
    rows, unreadable = [], []
    for project in ctx.projects:
        if project.archived:
            continue
        try:
            rows.append(await _this_week(ctx, project))
        except Exception:
            # Said of the one project, so that a week of the others is still read.
            logger.warning("public week: unreadable for %s", project.id, exc_info=True)
            unreadable.append(_ref(project))
    return PublicWeek(**_clock(ctx), week_of=ctx.monday, projects=rows, unreadable=unreadable)


async def _this_week(ctx: ToolContext, project: Project) -> PublicProjectWeek:
    """The ledger's newest week, and what is left of it. Of a contract's that
    is the page's Remaining, never goal less worked: hours from before the
    contract began are in `worked` and meet nothing it expects."""
    ledger = await project_ledger(ctx, project, 1)
    (week,) = ledger.weeks
    left = None
    if week.goal_set_by == "the person":
        if week.goal_type == "target" and week.goal_hours is not None:
            left = round_hours(week.goal_hours - week.worked_hours)
    elif week.goal_set_by is not None:
        contract_weeks = await ctx.repos.contracts.current_weeks([project], ctx.tz, ctx.today)
        left = contract_weeks[project.id or ""].remaining
    balance = ledger.balance_today
    return PublicProjectWeek.model_validate(
        {
            **_ref(project).model_dump(),
            **week.model_dump(
                include={
                    "worked_hours",
                    "counted_from_other_projects_hours",
                    "goal_hours",
                    "goal_type",
                }
            ),
            "goal_set_by": GOAL_SET_BY[week.goal_set_by],
            "left_hours": max(0.0, left) if left is not None else None,
            "goal_met": left <= 0 if left is not None else None,
            "balance_hours": balance.balance.hours if balance else None,
            "contract_withheld": ledger.contract_withheld,
        }
    )


@router.get("/projects/{project_id}/weeks")
@counted
async def list_project_weeks(
    request: Request,
    project_id: ProjectId,
    caller: CallerDep,
    weeks: Annotated[
        int, Query(ge=1, le=WEEKS_AT_MOST, description="How many, this one included. Default 8.")
    ] = 8,
) -> PublicWeeks:
    """One project week by week: the hours against the goal and, on a day job, how each week moved
    the overtime balance, with the balance today and what it is made of."""
    ctx = await caller.context()
    project = await _project(ctx, project_id)
    data = await project_ledger(ctx, project, weeks)
    today, ended = data.balance_today, data.balance_when_the_contract_ended
    return PublicWeeks(
        **_clock(ctx),
        project=_ref(project),
        weeks=[
            PublicPastWeek.model_validate(
                {
                    **row.model_dump(),
                    "goal_set_by": GOAL_SET_BY[row.goal_set_by],
                    "balance_at_close_hours": row.balance_at_close.hours
                    if row.balance_at_close
                    else None,
                    "adjustments": [
                        PublicAdjustment(
                            date=one.date,
                            kind=one.kind,
                            hours=one.hours,
                            moved_balance_by_hours=one.moved_balance_by_hours,
                            entered_by_organisation=one.entered_by_the_organisation,
                        )
                        for one in row.adjustments
                    ],
                }
            )
            for row in data.weeks
        ],
        balance_today=PublicBalance.model_validate(
            {**today.model_dump(), "hours": today.balance.hours}
        )
        if today
        else None,
        contract_ended_on=data.contract_ended_on,
        balance_when_the_contract_ended_hours=ended.hours if ended else None,
        contract_withheld=data.contract_withheld,
    )


@router.get("/plan")
@counted
async def get_plan(
    request: Request,
    caller: CallerDep,
    week: Annotated[Day, Query(description="Any day of the week. Default this week.")] = None,
) -> PublicPlan:
    """The hours you planned for each project in one week, against the hours worked in it."""
    ctx = await caller.context()
    asked = {"week": week.isoformat() if week else None}
    data = (await GET_PLAN.handler(ctx, asked)).data
    assert data is not None  # the plan always has figures
    return PublicPlan.model_validate({**data.model_dump(), **_clock(ctx)})


@router.get("/projects/{project_id}/vacation")
@counted
async def get_project_vacation(
    request: Request, project_id: ProjectId, caller: CallerDep, year: Year = None
) -> PublicVacation:
    """A day job's vacation in one year, in days: given, carried over, taken, planned and left."""
    ctx = await caller.context()
    project, contract = await _day_job(ctx, project_id)
    if contract.vacation is None:
        raise NoVacationEntitlement()
    year = year or ctx.today.year
    standing = await ctx.repos.contracts.vacation_standing(project_id, year, ctx.tz)
    row = vacation_of_year(project, contract.vacation, standing)
    return PublicVacation.model_validate(
        {**row.model_dump(), **_clock(ctx), "project": _ref(project), "year": year}
    )


@router.get("/projects/{project_id}/days-off")
@counted
async def list_project_days_off(
    request: Request, project_id: ProjectId, caller: CallerDep, year: Year = None
) -> PublicDaysOff:
    """A day job's holidays and booked days off in one year."""
    ctx = await caller.context()
    project, contract = await _day_job(ctx, project_id)
    year = year or ctx.today.year
    off, not_given = await days_off_of_year(ctx, project, contract, year)
    days = []
    for day, why in off.items():
        if isinstance(why, Absence):
            kind, name = "half_day_off" if why.half_day else "day_off", None
        else:
            company = why.source is HolidaySource.COMPANY
            kind, name = "company_holiday" if company else "public_holiday", why.name
        days.append(PublicDayOff.model_validate({"date": day, "kind": kind, "name": name}))
    return PublicDaysOff(
        **_clock(ctx),
        project=_ref(project),
        year=year,
        days_off=days,
        public_holidays_not_given=[PublicHoliday(date=h.date, name=h.name) for h in not_given],
    )


@router.get(
    "/projects/{project_id}/timesheet.csv",
    response_class=Response,
    responses={
        200: {
            "description": "The month as CSV.",
            "content": {"text/csv": {"x-columns": TIMESHEET_COLUMNS}},
        }
    },
)
@counted
async def get_project_timesheet(
    request: Request, project_id: ProjectId, month: MonthQuery, caller: CallerDep
) -> Response:
    """One month of a day job as CSV, a row for each finished day under the contract: hours
    expected and worked, holidays, days off, adjustments and the balance, and last how many of
    the hours worked were on other projects, where an employer's contract counts those too. A
    row called `brought forward` comes first and one called `total` last."""
    ctx = await caller.context()
    await _day_job(ctx, project_id)
    sheet = await ctx.repos.contracts.timesheet(project_id, month, ctx.tz)
    return Response(
        content=timesheet_csv(sheet, absence_word=DAY_OFF),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="timesheet-{month:%Y-%m}.csv"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/billing")
@counted
async def get_billing(
    request: Request,
    caller: CallerDep,
    month: Annotated[
        MonthQuery | None, Query(description="The month, as YYYY-MM. Default this month.")
    ] = None,
) -> PublicBilledMonth:
    """What each client owes for one month of freelance work, line by line. It doesn't know what
    you invoiced or were paid."""
    ctx = await caller.context()
    month = month or ctx.today.replace(day=1)
    period = await (await ctx.billing()).month(month, ctx.tz)
    return PublicBilledMonth(
        **_clock(ctx),
        month=f"{month:%Y-%m}",
        first=period.first,
        last=period.last,
        totals=[PublicBilledCurrency.model_validate(one._asdict()) for one in period.totals],
        clients=[
            PublicBilledClient.model_validate(
                {
                    **one._asdict(),
                    "client_id": one.client_id or "",
                    "client_name": one.name,
                    "lines": [
                        {**line._asdict(), "rate_set_on": line.source and line.source.value}
                        for line in one.lines
                    ],
                }
            )
            for one in period.clients
        ],
        unbilled=[
            PublicUnbilledProject(
                project_id=one.project_id, project_name=one.name, hours=float(one.hours)
            )
            for one in period.unattached
        ],
    )


@router.get("/billing/sessions")
@counted
async def list_billed_sessions(
    request: Request,
    caller: CallerDep,
    start_date: StartDate = None,
    end_date: EndDate = None,
    cursor: Cursor = None,
) -> PublicBilledSessions:
    """The finished sessions on projects billed to a client, each with whether it is billable and
    at what rate, 100 at a time. For an invoicing program that wants every session. The
    month's hours are rounded to 0.01 for each line before they are priced, so amounts worked out
    here can miss a line's by up to 0.005 hours at its rate."""
    ctx = await caller.context()
    start, end = _range(ctx, start_date, end_date)
    billing = await ctx.billing()
    names = {project.id: project.name for project in await ctx.every_project()}
    billed = {one.billing.project_id for one in await billing.list_project_billings()}
    # Sorted, for the cursor is of a list by its arguments.
    page, next_cursor = await _page(ctx, start, end, tuple(sorted(billed & names.keys())), cursor)
    sessions = []
    if page.beats:
        # The page's own days, by the arithmetic behind the clients' page.
        days = [ctx.local(beat.start).date() for beat in page.beats]
        period = await billing.period(min(days), max(days), ctx.tz)
        found = {entry.beat_id: (one, entry) for one in period.clients for entry in one.entries}
        for beat in page.beats:
            if beat.id not in found:
                continue  # One that ends before it starts, which bills nothing.
            client, entry = found[beat.id]
            sessions.append(
                PublicBilledSession(
                    id=beat.id or "",
                    project_id=beat.project_id,
                    project_name=names[beat.project_id],
                    client_id=client.client_id or "",
                    client_name=client.name,
                    start=ctx.local(entry.start),
                    end=ctx.local(entry.end),
                    duration_seconds=round(beat.duration.total_seconds()),
                    note=beat.note or None,
                    billable=entry.billable,
                    currency=client.currency,
                    minor_units=client.minor_units,
                    rate_minor=entry.rate_minor,
                )
            )
    return PublicBilledSessions(
        **_clock(ctx),
        start_date=start,
        end_date=end,
        sessions=sessions,
        next_cursor=next_cursor,
    )


@router.get("/billing/budgets")
@counted
async def list_billing_budgets(request: Request, caller: CallerDep) -> PublicBillingBudgets:
    """How much is left of every billing budget as of today. A key for some projects reads a
    client's budget only if it was given every project billed to that client."""
    ctx = await caller.context()
    statuses = await (await ctx.billing()).billing_budget_statuses(ctx.tz)
    return PublicBillingBudgets(
        **_clock(ctx),
        budgets=[
            PublicBillingBudget.model_validate(
                {
                    **one._asdict(),
                    "scope": one.scope.value,
                    "client_id": one.client_id or "",
                    "project_id": one.scope_id if one.scope is BillingBudgetScope.PROJECT else None,
                    "project_name": one.name if one.scope is BillingBudgetScope.PROJECT else None,
                    "unit": one.unit.value,
                    "period": one.period.value,
                    "state": one.state.value,
                }
            )
            for one in statuses
        ],
    )

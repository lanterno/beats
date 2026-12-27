"""Weeks of work: one project's ledger, and a week's plan against its hours.

Both are the page's figures: the ledger is `ContractService.ledger`, which
the project page shows, and the hours under a plan are added up as a ledger
week's are."""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from beats.coach.contract_section import (
    Balance,
    DayOff,
    absence_words,
    company_holidays,
    could_shorten,
    describe_balance,
    holiday_words,
)
from beats.coach.reads.base import (
    ENTERED_BY_ORGANISATION,
    PROJECT_NAME,
    READ,
    Answer,
    Reading,
    Tool,
    ToolContext,
    day_argument,
    page_hours,
    project_argument,
    whole_argument,
)
from beats.coach.reads.projects import (
    CONTRACT_WITHHELD,
    COUNTS_MORE,
    GOAL_KIND,
    GoalKind,
    ProjectRef,
    counted_from_others,
)
from beats.coach.repos import fmt_hours, fmt_minutes
from beats.coach.timesheets import timesheet_listed
from beats.coach.views import LEDGER_VIEW
from beats.domain.contracts import round_hours, worked_by_local_day
from beats.domain.exceptions import UnknownHolidayRegion
from beats.domain.models import (
    Contract,
    Ledger,
    LedgerAdjustment,
    LedgerNoteKind,
    LedgerWeek,
    Project,
)

logger = logging.getLogger(__name__)

WEEKS_DEFAULT = 8
WEEKS_AT_MOST = 26


# ── get_ledger ───────────────────────────────────────────────────────


class Adjustment(BaseModel):
    """A change made to the balance by hand, such as a payout."""

    date: date
    kind: Literal["delta", "reset", "cap"] = Field(
        description="delta adds hours; reset sets the balance to hours; cap takes it down to "
        "hours if it is above."
    )
    hours: float
    moved_balance_by_hours: float
    entered_by_the_organisation: bool


class WorkedWeek(BaseModel):
    """One week of the project, Monday to Sunday."""

    week_of: date = Field(description="The week's Monday.")
    in_progress: bool = Field(description="This week, whose hours are so far.")
    worked_hours: float = Field(description="On this project.")
    counted_from_other_projects_hours: float | None = Field(
        description="Hours on the organisation's other projects that the contract counts towards "
        "goal_hours too, beside worked_hours. Null where contract_withheld."
    )
    goal_hours: float | None
    goal_type: GoalKind | None = Field(description=GOAL_KIND)
    goal_set_by: Literal["work contract, after holidays and days off", "the person"] | None
    balance_at_close: Balance | None = Field(
        description="The overtime balance at the end of Sunday. Null without a contract that "
        "sets hours, and while the week is in progress."
    )
    balance_moved_hours: float | None = Field(
        description="What the week's work did to the balance, adjustments apart. It can differ "
        "from worked (counted_from_other_projects_hours included) less goal where the contract "
        "counts only some of the week's days."
    )
    days_off: list[DayOff] = Field(description="What made the contract's goal smaller.")
    adjustments: list[Adjustment] = Field(description="Left out where contract_withheld.")


class BalanceToday(BaseModel):
    """The overtime balance as of today and the terms it is the sum of:
    opening + worked - expected + adjusted."""

    balance: Balance
    counted_since: date
    opening_hours: float
    worked_hours: float = Field(description="Those the contract counts.")
    counted_from_other_projects_hours: float = Field(
        description="How many of worked_hours were on the organisation's other projects."
    )
    expected_hours: float = Field(description="Through yesterday: a day is charged once over.")
    adjusted_hours: float


class ProjectLedger(Reading):
    """One project's weeks, newest first."""

    project: ProjectRef
    weeks: list[WorkedWeek]
    balance_today: BalanceToday | None = Field(
        description="Null without a contract that sets hours today."
    )
    contract_ended_on: date | None
    balance_when_the_contract_ended: Balance | None = Field(
        description="On its last day, before any later payout."
    )
    contract_withheld: bool = Field(description=CONTRACT_WITHHELD)


def _ledger_days_off(contract: Contract, week: LedgerWeek, company: set[date]) -> list[DayOff]:
    """The days that made the week's expectation smaller, one entry a day:
    a holiday wins over an absence on it, as `expected_on` decides."""
    reasons: dict[date, str] = {}
    for note in week.notes:
        if not could_shorten(contract, note.date):
            continue
        if note.kind is LedgerNoteKind.HOLIDAY:
            reasons[note.date] = holiday_words(note.name or "", company=note.date in company)
        else:
            reasons.setdefault(note.date, absence_words(half_day=bool(note.half_day)))
    return [DayOff.of(day, reason) for day, reason in sorted(reasons.items())]


def _adjustment(made: LedgerAdjustment) -> Adjustment:
    return Adjustment(
        date=made.date,
        kind=made.kind.value,
        hours=made.hours,
        moved_balance_by_hours=made.applied,
        entered_by_the_organisation=made.entered_by is not None,
    )


def _worked_week(
    ctx: ToolContext,
    contract: Contract | None,
    week: LedgerWeek,
    company: set[date],
    *,
    withheld: bool,
) -> WorkedWeek:
    """A ledger row as the page reads it. An expectation of 0 is kept, a week
    the holidays took whole; a goal of 0 is no goal."""
    by_contract = week.contract_expected is not None
    goal = week.contract_expected if by_contract else week.effective_goal or None
    set_by = "work contract, after holidays and days off" if by_contract else "the person"
    kind: GoalKind = "target" if by_contract else week.effective_goal_type.value
    return WorkedWeek(
        week_of=week.week_of,
        in_progress=week.week_of == ctx.monday,
        worked_hours=round_hours(week.worked),
        counted_from_other_projects_hours=None if withheld else counted_from_others(week),
        goal_hours=page_hours(goal) if goal is not None else None,
        goal_type=kind if goal is not None else None,
        goal_set_by=set_by if goal is not None else None,
        balance_at_close=Balance.of(week.balance_end) if week.balance_end is not None else None,
        balance_moved_hours=week.balance_moved,
        days_off=_ledger_days_off(contract, week, company) if contract is not None else [],
        adjustments=[_adjustment(a) for a in week.adjustments],
    )


def _moved(hours: float) -> str:
    """ "+1.5h", "−2h": the page's +/− column."""
    sign = "+" if hours > 0 else "−" if hours < 0 else ""
    return f"{sign}{fmt_hours(abs(hours))}h"


def _adjustment_text(made: Adjustment) -> str:
    what = {
        "delta": f"adjusted by {_moved(made.hours)}",
        "reset": f"reset to {describe_balance(made.hours)}",
        "cap": f"capped at {describe_balance(made.hours)}",
    }[made.kind]
    moved = (
        "" if made.kind == "delta" else f", which moved it {_moved(made.moved_balance_by_hours)}"
    )
    by = ENTERED_BY_ORGANISATION if made.entered_by_the_organisation else ""
    return f"{made.date} balance {what}{moved}{by}"


def _ledger_line(week: WorkedWeek, *, withheld: bool) -> str:
    line = f"- {week.week_of}: {fmt_minutes(week.worked_hours * 60)}"
    if week.counted_from_other_projects_hours:
        line += (
            f" and {fmt_minutes(week.counted_from_other_projects_hours * 60)} on the "
            "organisation's other projects"
        )
    if week.goal_hours is None:
        line += "" if withheld else ", no goal"
    elif week.goal_type == "cap":
        line += f" of a {fmt_hours(week.goal_hours)}h cap"
    else:
        origin = "goal" if week.goal_set_by == "the person" else "expected by the contract"
        line += f" of {fmt_hours(week.goal_hours)}h {origin}"
    if week.in_progress:
        line += " (this week, so far)"
    if week.balance_moved_hours is not None:
        line += f"; balance moved {_moved(week.balance_moved_hours)}"
    if week.balance_at_close is not None:
        line += f" to {describe_balance(week.balance_at_close.hours)}"
    extras = [f"{d.weekday} {d.date} {d.reason}" for d in week.days_off]
    extras += [_adjustment_text(a) for a in week.adjustments]
    return line + (f" [{'; '.join(extras)}]" if extras else "")


def _balance_today(contract: Contract | None, ledger: Ledger) -> BalanceToday | None:
    if contract is None or ledger.totals is None or ledger.since is None:
        return None
    return BalanceToday(
        balance=Balance.of(ledger.totals.balance),
        counted_since=ledger.since,
        opening_hours=contract.opening_balance_hours,
        worked_hours=ledger.totals.worked,
        counted_from_other_projects_hours=ledger.totals.worked_elsewhere,
        expected_hours=ledger.totals.expected,
        adjusted_hours=ledger.totals.adjusted,
    )


async def project_ledger(ctx: ToolContext, project: Project, weeks: int) -> ProjectLedger:
    contract = project.contract
    ledger = await ctx.repos.contracts.ledger(project.id or "", weeks, ctx.tz)
    company = (
        company_holidays(
            contract, ledger.weeks[-1].week_of, ledger.weeks[0].week_of + timedelta(days=6)
        )
        if contract is not None and ledger.weeks
        else set()
    )
    withheld = project.id in ctx.repos.withheld
    return ProjectLedger(
        **ctx.clock,
        project=ProjectRef(project_id=project.id or "", project_name=project.name),
        weeks=[
            _worked_week(ctx, contract, week, company, withheld=withheld) for week in ledger.weeks
        ],
        balance_today=_balance_today(contract, ledger),
        contract_ended_on=(
            contract.ended_on
            if contract is not None and contract.ended_on and contract.ended_on < ctx.today
            else None
        ),
        balance_when_the_contract_ended=(
            Balance.of(ledger.ended_balance) if ledger.ended_balance is not None else None
        ),
        contract_withheld=withheld,
    )


async def _get_ledger(ctx: ToolContext, tool_input: dict) -> Answer:
    weeks = whole_argument(tool_input, "weeks", least=1, most=WEEKS_AT_MOST) or WEEKS_DEFAULT
    project = await project_argument(ctx, tool_input)
    try:
        data = await project_ledger(ctx, project, weeks)
    except UnknownHolidayRegion:
        # Its message names the country, which is not sent (PRIVACY.md).
        logger.warning("get_ledger: unknown holiday region for %s", project.id)
        return Answer(
            f"{project.name}: its weeks cannot be worked out, because the holidays of its "
            "contract's region are not known.",
            None,
        )
    lines = [f"{project.name}, week by week from each Monday, newest first:"]
    lines += [_ledger_line(week, withheld=data.contract_withheld) for week in data.weeks]
    if data.contract_withheld:
        lines.append(COUNTS_MORE)
    today = data.balance_today
    if today is not None:
        others = today.counted_from_other_projects_hours
        elsewhere = (
            f" ({fmt_hours(others)}h of it on the organisation's other projects)" if others else ""
        )
        lines.append(
            f"Balance today: {describe_balance(today.balance.hours)}, counted since"
            f" {today.counted_since}: {fmt_hours(today.opening_hours)}h opening +"
            f" {fmt_hours(today.worked_hours)}h worked{elsewhere} −"
            f" {fmt_hours(today.expected_hours)}h expected through yesterday"
            f" + {fmt_hours(today.adjusted_hours)}h adjusted"
        )
    if data.contract_ended_on is not None:
        final = data.balance_when_the_contract_ended
        lines.append(
            f"The contract ended on {data.contract_ended_on}"
            + (f" at {describe_balance(final.hours)}." if final is not None else ".")
        )
    # The month of the last finished day: on the 1st, the one just over, since
    # the new one has no sheet yet.
    sheet = timesheet_listed(ctx, project, ctx.today - timedelta(days=1))
    return Answer("\n".join(lines), data, links=(sheet,) if sheet is not None else ())


GET_LEDGER = Tool(
    name="get_ledger",
    title="Week by week",
    description="One project's recent weeks, newest first: the hours worked against each "
    "week's goal and, on a day job, how each week moved the overtime balance, the holidays, "
    "days off and adjustments behind it, and the balance today with what it is made of.",
    input_schema={
        "type": "object",
        "properties": {
            "project_name": {**PROJECT_NAME, "description": "Its name (case-insensitive) or id."},
            "weeks": {
                "type": "integer",
                "minimum": 1,
                "maximum": WEEKS_AT_MOST,
                "description": f"How many weeks back, this one included. Default {WEEKS_DEFAULT}, "
                f"at most {WEEKS_AT_MOST}.",
            },
        },
        "required": ["project_name"],
    },
    output=ProjectLedger,
    handler=_get_ledger,
    scope=READ,
    by_project=True,
    view=LEDGER_VIEW,
)


# ── get_plan ─────────────────────────────────────────────────────────


class PlannedProject(BaseModel):
    """One project's hours in the week, planned and worked."""

    project_id: str
    project_name: str | None = Field(description="Null on a project the person can no longer open.")
    planned_hours: float | None = Field(
        description="Null when there were hours on it and none were planned."
    )
    worked_hours: float = Field(description="So far, a running timer included.")
    left_hours: float | None = Field(description="Of what was planned, 0 once it is reached.")


class Plan(Reading):
    """One week's plan against the hours worked in it."""

    week_of: date = Field(description="The week's Monday.")
    planned: bool = Field(description="Whether any project covered was planned this week.")
    planned_hours_in_all: float
    worked_hours_in_all: float = Field(description="On every project covered, planned or not.")
    projects: list[PlannedProject]


async def _worked_in_week(ctx: ToolContext, monday: date) -> dict[str, float]:
    """Each project's hours in the week, to the hundredth: a session on the
    day it started, a running one up to now, as in a ledger week. The range
    read is by UTC day, so it is taken a day wider on either side."""
    beats = await ctx.repos.beat.list_completed_in_range(
        monday - timedelta(days=1), monday + timedelta(days=7)
    )
    running = await ctx.repos.timer.get_active()
    by_project = defaultdict(list)
    for beat in [*beats, running] if running is not None else beats:
        by_project[beat.project_id].append(beat)
    week = [monday + timedelta(days=offset) for offset in range(7)]
    worked = {}
    for project_id, its_beats in by_project.items():
        days = worked_by_local_day(its_beats, ctx.tz)
        hours = round_hours(sum(days.get(day, 0.0) for day in week))
        if hours:
            worked[project_id] = hours
    return worked


def _plan_line(row: PlannedProject) -> str:
    name = row.project_name or "A project they can no longer open"
    worked = fmt_minutes(row.worked_hours * 60)
    if row.planned_hours is None or row.left_hours is None:
        return f"- {name}: {worked}, not planned"
    left = f"{fmt_minutes(row.left_hours * 60)} left" if row.left_hours else "reached"
    return f"- {name}: {worked} of {fmt_hours(row.planned_hours)}h planned, {left}"


async def _get_plan(ctx: ToolContext, tool_input: dict) -> Answer:
    day = day_argument(tool_input, "week") or ctx.today
    monday = day - timedelta(days=day.weekday())
    plan = await ctx.repos.plans.get_by_week(monday)
    worked = await _worked_in_week(ctx, monday)
    names = {p.id: p.name for p in await ctx.every_project()}
    planned = plan.targets() if plan is not None else {}
    unplanned = sorted(worked.keys() - planned.keys(), key=lambda p: -worked[p])
    data = Plan(
        **ctx.clock,
        week_of=monday,
        planned=bool(planned),
        planned_hours_in_all=round_hours(sum(planned.values())),
        worked_hours_in_all=round_hours(sum(worked.values())),
        projects=[
            PlannedProject(
                project_id=project_id,
                project_name=names.get(project_id),
                planned_hours=page_hours(planned[project_id]) if project_id in planned else None,
                worked_hours=worked.get(project_id, 0.0),
                left_hours=(
                    max(0.0, round_hours(planned[project_id] - worked.get(project_id, 0.0)))
                    if project_id in planned
                    else None
                ),
            )
            for project_id in [*planned, *unplanned]
        ],
    )
    total = f"{fmt_minutes(data.worked_hours_in_all * 60)} worked"
    lines = [
        f"Week of {monday}: {total} in all, {fmt_hours(data.planned_hours_in_all)}h planned."
        if data.planned
        else f"No plan for the week of {monday}{data.on_given}; {total} in all."
    ]
    return Answer("\n".join([*lines, *map(_plan_line, data.projects)]), data)


GET_PLAN = Tool(
    name="get_plan",
    title="Weekly plan",
    description="The hours the person planned for each project in one week, against the hours "
    "worked in it. A plan is their own and apart from the weekly goals.",
    input_schema={
        "type": "object",
        "properties": {
            "week": {
                "type": "string",
                "description": "Any date in the week, YYYY-MM-DD. Default this week.",
            },
        },
        "required": [],
    },
    output=Plan,
    handler=_get_plan,
    scope=READ,
    by_project=True,
)

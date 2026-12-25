"""A day job's year of days off: the vacation left, and the days themselves.

Both read the project page's own answers (`ContractService`), one project at
a time, and word a day as the contract section does (PRIVACY.md): a company
holiday without its name, a day off without its type or its note."""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from beats.coach.contract_section import DayOff, absence_words, holiday_words
from beats.coach.reads.base import (
    PROJECT_NAME,
    READ,
    Answer,
    Reading,
    Tool,
    ToolContext,
    projects_called,
    text_argument,
    year_argument,
    year_schema,
)
from beats.coach.reads.projects import ProjectRef
from beats.coach.repos import fmt_hours
from beats.domain.contracts import within_contract
from beats.domain.exceptions import UnknownHolidayRegion, VacationYearOutOfRange
from beats.domain.holidays import Holiday, HolidaySource
from beats.domain.models import (
    Absence,
    Contract,
    Project,
    ProjectKind,
    VacationEntitlement,
    VacationStanding,
)

logger = logging.getLogger(__name__)


class NotCovered(ProjectRef):
    """A project with nothing to give here, and why."""

    reason: str


def _days(count: float) -> str:
    """ "1 day", "4.5 days"."""
    return f"{fmt_hours(count)} day{'' if count == 1 else 's'}"


async def _by_day_job[Row](
    ctx: ToolContext,
    tool_input: dict,
    tool: str,
    read: Callable[[Project, Contract], Awaitable[Row | str]],
) -> tuple[list[Row], list[NotCovered]]:
    """`read` for the project named, or for every active day job; what it
    answers in words is why there is no row. A project whose read fails is
    left out, logged and said to be, as `get_week` does."""
    wanted = text_argument(tool_input, "project_name")
    projects = (
        await projects_called(ctx, wanted)
        if wanted
        else [p for p in ctx.projects if not p.archived and p.kind is ProjectKind.DAY_JOB]
    )
    rows: list[Row] = []
    left_out: list[NotCovered] = []
    for project in projects:
        if project.kind is not ProjectKind.DAY_JOB:
            found: Row | str = "it is not a day job, so it has no work contract"
        elif project.contract is None:
            found = "it has no work contract"
        else:
            try:
                found = await read(project, project.contract)
            except UnknownHolidayRegion:
                found = "the holidays of its contract's region are not known"
            except Exception:
                logger.warning("%s: unreadable for %s", tool, project.id, exc_info=True)
                found = "it could not be read just now"
        if isinstance(found, str):
            left_out.append(
                NotCovered(project_id=project.id or "", project_name=project.name, reason=found)
            )
        else:
            rows.append(found)
    return rows, left_out


def _answer(data: Reading, lines: list[str], left_out: list[NotCovered]) -> Answer:
    lines = [*lines, *(f"- {p.project_name}: {p.reason}" for p in left_out)]
    return Answer("\n".join(lines) if lines else "No day job with a work contract.", data)


# ── get_vacation ─────────────────────────────────────────────────────


class VacationOfYear(ProjectRef):
    """One day job's vacation in the year, in days of a five-day week."""

    days_per_year: float
    given_this_year_days: float | None = Field(
        description="days_per_year, less where the contract ends during the year. Null in the "
        "year counting started, which has opening_days instead."
    )
    counted_from: date | None = Field(
        description="The day counting started, if that is in this year."
    )
    opening_days: float | None = Field(
        description="What was left for the rest of the year on that day."
    )
    carried_in_days: float = Field(
        description="From the year before, after the carry-over rule; below zero, what was "
        "overdrawn."
    )
    carry_over_rule: Literal["all", "capped", "none"]
    carry_over_at_most_days: float | None
    available_days: float
    booked_days: float = Field(description="taken_days and planned_days together.")
    taken_days: float = Field(description="Through today.")
    planned_days: float = Field(description="Booked after today.")
    left_days: float = Field(description="available less booked; below zero when overdrawn.")


class Vacation(Reading):
    """The vacation entitlement of one calendar year."""

    year: int
    unit: Literal["days"] = "days"
    projects: list[VacationOfYear]
    left_out: list[NotCovered]


def _vacation_line(row: VacationOfYear) -> str:
    if row.counted_from is not None:
        origin = f"the opening figure, counted from {row.counted_from}"
    else:
        origin = f"{_days(row.given_this_year_days or 0)} this year"
        if row.carried_in_days > 0:
            origin += f" and {_days(row.carried_in_days)} carried in"
        elif row.carried_in_days < 0:
            origin += f" less {_days(-row.carried_in_days)} overdrawn the year before"
    left = (
        f"{_days(row.left_days)} left"
        if row.left_days >= 0
        else f"{_days(-row.left_days)} overdrawn"
    )
    rule = {
        "all": "what is left carries over whole",
        "capped": f"at most {_days(row.carry_over_at_most_days or 0)} carry over",
        "none": "nothing carries over",
    }[row.carry_over_rule]
    return (
        f"- {row.project_name}: {left} of {_days(row.available_days)} ({origin});"
        f" {_days(row.taken_days)} taken through today, {_days(row.planned_days)} planned;"
        f" {_days(row.days_per_year)} a year, {rule}"
    )


def vacation_of_year(
    project: Project, entitlement: VacationEntitlement, standing: VacationStanding
) -> VacationOfYear:
    opening = standing.year.accrued is None
    return VacationOfYear(
        project_id=project.id or "",
        project_name=project.name,
        days_per_year=entitlement.days_per_year,
        given_this_year_days=standing.year.accrued,
        counted_from=entitlement.opening_on if opening else None,
        opening_days=entitlement.opening_days if opening else None,
        carried_in_days=standing.year.carried_in,
        carry_over_rule=entitlement.carry_over.value,
        carry_over_at_most_days=entitlement.carry_over_max_days,
        available_days=standing.year.available,
        booked_days=standing.year.booked,
        taken_days=standing.taken,
        planned_days=standing.planned,
        left_days=standing.year.remaining,
    )


async def _get_vacation(ctx: ToolContext, tool_input: dict) -> Answer:
    year = year_argument(ctx, tool_input)

    async def read(project: Project, contract: Contract) -> VacationOfYear | str:
        entitlement = contract.vacation
        if entitlement is None:
            return "its contract has no vacation entitlement"
        try:
            standing = await ctx.repos.contracts.vacation_standing(project.id or "", year, ctx.tz)
        except VacationYearOutOfRange as exc:
            return str(exc)[0].lower() + str(exc)[1:]
        return vacation_of_year(project, entitlement, standing)

    rows, left_out = await _by_day_job(ctx, tool_input, "get_vacation", read)
    data = Vacation(**ctx.clock, year=year, projects=rows, left_out=left_out)
    lines = [f"Vacation in {year}, in days:", *map(_vacation_line, rows)] if rows else []
    return _answer(data, lines, left_out)


GET_VACATION = Tool(
    name="get_vacation",
    title="Vacation",
    description="A day job's vacation for one calendar year, in days: what the contract gives, "
    "what was carried over, how much is taken and planned, and what is left. Without a "
    "project, every day job.",
    input_schema={
        "type": "object",
        "properties": {
            "project_name": PROJECT_NAME,
            "year": year_schema("The calendar year."),
        },
        "required": [],
    },
    output=Vacation,
    handler=_get_vacation,
    scope=READ,
    by_project=True,
)


# ── get_days_off ─────────────────────────────────────────────────────


class NamedDay(BaseModel):
    """A public holiday."""

    date: date
    weekday: str
    name: str


class DaysOffOfYear(ProjectRef):
    """One day job's days off in the year."""

    contract_starts_on: date | None = Field(
        description="If that is in this year or later; no day before it is listed."
    )
    contract_ends_on: date | None = Field(
        description="If that is in this year or earlier; no day after it is listed."
    )
    has_holiday_region: bool = Field(
        description="Without one the contract has no public holidays, only company holidays."
    )
    days_off: list[DayOff] = Field(
        description="Holidays and booked days off, by date, weekends included."
    )
    public_holidays_not_given: list[NamedDay] = Field(
        description="Public holidays of the region that this employer does not give, so they "
        "are not days off."
    )


class DaysOff(Reading):
    """The holidays and booked days off of one calendar year."""

    year: int
    projects: list[DaysOffOfYear]
    left_out: list[NotCovered]


def _days_off_lines(row: DaysOffOfYear) -> list[str]:
    kinds = Counter(day.reason.partition(" (")[0] for day in row.days_off)
    counts = [
        f"{kinds[kind]} {kind if kinds[kind] == 1 else plural}"
        for kind, plural in (
            ("public holiday", "public holidays"),
            ("company holiday", "company holidays"),
            ("day off", "days off"),
            ("half day off", "half days off"),
        )
        if kinds[kind]
    ]
    lines = [f"{row.project_name}: {', '.join(counts) or 'no days off'}"]
    if row.contract_starts_on is not None:
        lines.append(f"  The contract starts on {row.contract_starts_on}.")
    if row.contract_ends_on is not None:
        lines.append(f"  The contract ends on {row.contract_ends_on}.")
    if not row.has_holiday_region:
        lines.append("  The contract names no region, so it has no public holidays.")
    lines += [f"  {day.weekday} {day.date}: {day.reason}" for day in row.days_off]
    lines += [
        f"  {day.weekday} {day.date}: not a day off, the employer does not give {day.name}"
        for day in row.public_holidays_not_given
    ]
    return lines


async def days_off_of_year(
    ctx: ToolContext, project: Project, contract: Contract, year: int
) -> tuple[dict[date, Holiday | Absence], list[Holiday]]:
    """The contract's days off in the year with what makes each one, by date,
    and the region's holidays that are none. One per day: a holiday wins over a
    day booked on it, which then costs nothing, and a whole day over a half."""
    contracts, project_id = ctx.repos.contracts, project.id or ""
    holidays = [
        h
        for h in await contracts.holidays(project_id, year, ctx.tz, include_not_given=True)
        if within_contract(contract, h.date)
    ]
    booked = await contracts.list_absences(project_id, date(year, 1, 1), date(year, 12, 31), ctx.tz)
    off: dict[date, Holiday | Absence] = {
        a.date: a
        for a in sorted(booked, key=lambda a: not a.half_day)
        if within_contract(contract, a.date)
    }
    off |= {h.date: h for h in holidays if h.given}
    return dict(sorted(off.items())), [h for h in holidays if h.date not in off]


def _words(why: Holiday | Absence) -> str:
    if isinstance(why, Absence):
        return absence_words(half_day=why.half_day)
    return holiday_words(why.name, company=why.source is HolidaySource.COMPANY)


async def _get_days_off(ctx: ToolContext, tool_input: dict) -> Answer:
    year = year_argument(ctx, tool_input)
    first, last = date(year, 1, 1), date(year, 12, 31)

    async def read(project: Project, contract: Contract) -> DaysOffOfYear:
        off, not_given = await days_off_of_year(ctx, project, contract, year)
        ended_on = contract.ended_on
        return DaysOffOfYear(
            project_id=project.id or "",
            project_name=project.name,
            contract_starts_on=contract.starts_on if contract.starts_on > first else None,
            contract_ends_on=ended_on if ended_on is not None and ended_on <= last else None,
            has_holiday_region=contract.holiday_country is not None,
            days_off=[DayOff.of(day, _words(why)) for day, why in off.items()],
            public_holidays_not_given=[
                NamedDay(date=h.date, weekday=DayOff.of(h.date, "").weekday, name=h.name)
                for h in not_given
            ],
        )

    rows, left_out = await _by_day_job(ctx, tool_input, "get_days_off", read)
    data = DaysOff(**ctx.clock, year=year, projects=rows, left_out=left_out)
    lines = [f"Days off in {year}:"] if rows else []
    for row in rows:
        lines += _days_off_lines(row)
    return _answer(data, lines, left_out)


GET_DAYS_OFF = Tool(
    name="get_days_off",
    title="Holidays and days off",
    description="The dates a day job is off in one calendar year: the public holidays its "
    "contract gives, company holidays, and the days off the person has booked. Without a "
    "project, every day job.",
    input_schema={
        "type": "object",
        "properties": {
            "project_name": PROJECT_NAME,
            "year": year_schema("The calendar year."),
        },
        "required": [],
    },
    output=DaysOff,
    handler=_get_days_off,
    scope=READ,
    by_project=True,
)

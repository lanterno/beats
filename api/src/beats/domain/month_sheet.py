"""A month to print (docs/work-contracts.md, "The month, printed"): the
timesheet's figures with the clock beside them — each day's first start, last
end and every break — for a day job's own page and for an organisation's.

The figures are `timesheet.py`'s, untouched, so a printed month and its CSV
agree by construction. What is worked out here is the clock, and for an
organisation the days its record holds outside a contract, or with none.

A break is the time between two entries of a day on this project, or on one
whose hours its contract counts too (decision 39), in which the person was on no
project of the same organisation. On a personal project it is
the time between two of its own entries: what else the person did is nobody's
business on a sheet that goes to an employer, and no other project is read.
"""

from collections import defaultdict
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from datetime import date, datetime, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo

from beats.domain.billing import utc_range
from beats.domain.contract_reach import counted_by_another, last_day_on
from beats.domain.contracts import absences_by_day, round_hours
from beats.domain.exceptions import UnknownHolidayRegion
from beats.domain.holidays import contract_holidays
from beats.domain.models import Absence, Beat, OrgAssignment
from beats.domain.organisation_record import (
    Record,
    balance_withheld,
    carried_into,
    contract_on_record,
    contract_sessions,
    counted_from,
    counted_hours,
    hours_by_counted_day,
    organisation_zone,
    sessions_elsewhere,
)
from beats.domain.ports import OrganisationRecords, OrganisationStore
from beats.domain.timesheet import (
    COMPANY_HOLIDAY,
    Timesheet,
    TimesheetDay,
    assemble_timesheet,
    month_end,
    timesheet_range,
)
from beats.domain.utils import local_date, normalize_tz

# A sheet's clock is read to the minute, so a shorter gap would print as a
# break from 10:00 to 10:00: switching projects by hand leaves one.
SHORTEST_BREAK = timedelta(minutes=1)


class Break(NamedTuple):
    start: datetime
    end: datetime


class DayClock(NamedTuple):
    """When a day's work was. `last_end` is None while an entry still runs."""

    first_start: datetime
    last_end: datetime | None
    breaks: list[Break]


class SheetCountedBy(NamedTuple):
    """A contract on another project that counts hours of the month on this
    one, and how many of those this sheet shows are on that contract's sheet
    too (docs/organisations.md, decision 39)."""

    project_id: str
    name: str
    hours: float


class MonthSheet(NamedTuple):
    """One person's month on one project."""

    project_id: str
    project: str
    organisation: str | None
    user_id: str | None  # None on the person's own sheet
    person: str | None
    timezone: str
    sheet: Timesheet
    clocks: dict[date, DayClock]
    counted_by: list[SheetCountedBy]


async def sheet_counted_by(
    project_id: str,
    assignments: Sequence[OrgAssignment],
    sheet: Timesheet,
    zone: ZoneInfo,
    name_of: Callable[[str], Awaitable[str]],
) -> list[SheetCountedBy]:
    """Whose contracts on other projects count hours the sheet shows, in the
    order they do: more than one in a month in which a contract ended and the
    next began. A member's own sheet has the days of its own contract, which no
    other counts, so there it is none."""
    first, last = sheet.month, month_end(sheet.month)
    held = counted_by_another(project_id, assignments, first, last, zone)
    with_hours = [row for row in sheet.days if row.worked]
    theirs: dict[str, list[float]] = {}
    for row in with_hours:
        if (holder := held.get(row.date)) is not None:
            theirs.setdefault(holder.project_id, []).append(row.worked)
    # The sheet's own total where one has all of it: the days, each rounded, can
    # add up to another hundredth.
    return [
        SheetCountedBy(
            by,
            await name_of(by),
            sheet.worked if len(hours) == len(with_hours) else round_hours(sum(hours)),
        )
        for by, hours in theirs.items()
    ]


def day_clocks(
    beats: Iterable[Beat], tz: ZoneInfo, elsewhere: Iterable[Beat] = ()
) -> dict[date, DayClock]:
    """The clock of each local day `beats` started on. `elsewhere` is the
    person's time on the organisation's other projects, which is no break."""
    by_day: dict[date, list[Beat]] = defaultdict(list)
    for beat in beats:
        by_day[local_date(beat.start, tz)].append(beat)
    others = [(normalize_tz(b.start), normalize_tz(b.end)) for b in elsewhere if b.end is not None]
    clocks: dict[date, DayClock] = {}
    for day, entries in by_day.items():
        ended = [normalize_tz(b.end) for b in entries if b.end is not None]
        running = len(ended) < len(entries)
        starts = [normalize_tz(b.start) for b in entries]
        first = min(starts)
        # Nothing after a running entry's start is a break.
        until = max(starts) if running else max(ended)
        spans = sorted(
            [(normalize_tz(b.start), normalize_tz(b.end)) for b in entries if b.end is not None]
            + [(until, until)]
            + [span for span in others if span[1] > first and span[0] < until]
        )
        breaks: list[Break] = []
        reached = first
        for start, end in spans:
            if start - reached >= SHORTEST_BREAK:
                breaks.append(Break(reached, start))
            reached = max(reached, end)
        clocks[day] = DayClock(first, None if running else max(ended), breaks)
    return clocks


def _outside(day: date, worked: Mapping[date, float], off: Absence | None) -> TimesheetDay:
    """A day no contract governs: its hours and a day off, nothing owed."""
    off = off if day.weekday() < 5 else None
    return TimesheetDay(
        date=day,
        expected=None,
        worked=round_hours(worked.get(day, 0.0)),
        difference=None,
        adjustment=None,
        adjusted=None,
        holiday=None,
        absence=off.type if off is not None else None,
        half_day=off is not None and off.half_day,
        balance_end=None,
        worked_elsewhere=0.0,
    )


def over_the_month(
    sheet: Timesheet | None,
    first: date,
    last: date,
    worked: Mapping[date, float],
    absences: Iterable[Absence],
) -> Timesheet:
    """The contract's sheet with the month's other days around it: an
    organisation's record holds hours whether or not a contract covers them."""
    by_day = absences_by_day(absences)
    held = {row.date: row for row in sheet.days} if sheet is not None else {}
    days = [first + timedelta(days=n) for n in range((last - first).days + 1)]
    outside = {day: _outside(day, worked, by_day.get(day)) for day in days if day not in held}
    off = sum(0.5 if r.half_day else 1.0 for r in outside.values() if r.absence is not None)
    return Timesheet(
        month=first.replace(day=1),
        first=first,
        last=last,
        brought_forward=sheet.brought_forward if sheet else None,
        expected=sheet.expected if sheet else None,
        worked=round_hours(sum(worked.get(day, 0.0) for day in days)),
        difference=sheet.difference if sheet else None,
        adjusted=sheet.adjusted if sheet else 0.0,
        holidays=sheet.holidays if sheet else 0,
        absence_days=(sheet.absence_days if sheet else 0.0) + off,
        carried_forward=sheet.carried_forward if sheet else None,
        days=[held.get(day) or outside[day] for day in days],
        worked_elsewhere=sheet.worked_elsewhere if sheet else 0.0,
    )


def without_balance(sheet: Timesheet) -> Timesheet:
    """The sheet as an organisation reads it where the balance is withheld
    (docs/organisations.md, rule 4): what each day owes, and no balance."""
    return sheet._replace(
        brought_forward=None,
        carried_forward=None,
        adjusted=0.0,
        days=[row._replace(balance_end=None, adjustment=None, adjusted=None) for row in sheet.days],
    )


async def _contract_sheet(
    records: OrganisationRecords,
    organisation_id: str,
    assignment: OrgAssignment,
    assignments: Sequence[OrgAssignment],
    month: date,
    today: date,
    tz: ZoneInfo,
    expired_before: date,
) -> Timesheet | None:
    """The member's sheet off the organisation's own reads. None without a
    contract that covers a finished day of the month."""
    contract = contract_on_record(assignment, tz)
    span = timesheet_range(contract, month, today) if contract is not None else None
    if contract is None or span is None:
        return None
    first, last = span
    start = contract.starts_on
    if (carried := carried_into(assignment)) is not None:
        # The days before it have expired: the month holds nothing of them.
        start = carried.before
        first = max(first, start)
        if first > last:
            return None
    project_id, user_id = assignment.project_id, assignment.user_id
    try:
        holidays = contract_holidays(contract, start, last, company_name=COMPANY_HOLIDAY)
    except UnknownHolidayRegion:
        return None
    own, others = await contract_sessions(
        records, organisation_id, assignment, assignments, contract.starts_on, tz
    )
    absences = [
        a
        for _, a in await records.absences_between(
            organisation_id, [project_id], start, last, user_id=user_id
        )
    ]
    withheld = await balance_withheld(records, organisation_id, assignment, tz, expired_before)
    adjustments = (
        [] if withheld else await records.adjustments_of_member(project_id, user_id, start, last)
    )
    sheet = assemble_timesheet(
        contract,
        absences,
        holidays,
        counted_hours(assignment, own, tz),
        counted_hours(assignment, others, tz),
        adjustments,
        first,
        last,
        counted_from(assignment),
    )
    return without_balance(sheet) if withheld else sheet


def _on_it(
    assignment: OrgAssignment, sheet: Timesheet | None, first: date, last: date, tz: ZoneInfo
) -> bool:
    """Whether a month with nothing in it is still this person's to show:
    they were on the project, or the contract the organisation reads the
    balance of ran already, whose months an approval may have closed."""
    ended = last_day_on(assignment, tz)
    if ended is not None and ended < first:
        return False
    if local_date(assignment.shared_from, tz) <= last:
        return True
    return sheet is not None and any(row.balance_end is not None for row in sheet.days)


async def record_sheets(
    store: OrganisationStore,
    records: OrganisationRecords,
    record: Record,
    today: date,
    expired_before: date,
) -> list[MonthSheet]:
    """A sheet per project and person of a record already read for its
    reader, so whom it shows is the record's decision and none is made here.
    Through yesterday, as every sheet. A person with nothing in a month
    outside their time on the project gets none. A contract that counts hours
    on other projects has them on its sheet, `worked_elsewhere` of its total,
    and each of those projects has them on its own, which says so
    (`counted_by`), or an employer would pay both sheets."""
    organisation = record.organisation
    first, last = record.first, min(record.last, today - timedelta(days=1))
    if organisation.id is None or first > last:
        return []
    tz = organisation_zone(organisation)
    people = {m.user_id for p in record.projects for m in p.members}
    assignments: dict[str, dict[str, OrgAssignment]] = defaultdict(dict)
    for a in await store.counting_assignments(organisation.id):
        if a.user_id in people:
            assignments[a.user_id][a.project_id] = a
    # From the evening before: a night on another project may reach into the 1st.
    evening_before = max(first, date.min + timedelta(days=1)) - timedelta(days=1)
    start, end = utc_range(evening_before, last, tz)
    project_ids = [p.project.id for p in record.projects if p.project.id is not None]
    beats: dict[str, list[Beat]] = defaultdict(list)
    for user_id, beat in await records.beats_between(organisation.id, project_ids, start, end):
        if user_id in people:
            beats[user_id].append(beat)
    offs: dict[tuple[str, str], list[Absence]] = defaultdict(list)
    for user_id, absence in await records.absences_between(
        organisation.id, project_ids, first, last
    ):
        offs[(absence.project_id, user_id)].append(absence)
    names = {p.project.id: p.project.name for p in record.projects}

    async def name_of(project_id: str) -> str:
        if project_id not in names:
            named = await store.project_names(organisation.id or "", [project_id])
            names[project_id] = named[project_id].name if named else "another project"
        return names[project_id]

    sheets: list[MonthSheet] = []
    for project in record.projects:
        for member in project.members:
            project_id = project.project.id or ""
            theirs = assignments[member.user_id]
            assignment = theirs.get(project_id)
            if assignment is None:
                continue
            their_assignments = [*theirs.values()]
            absences = offs[(project_id, member.user_id)]
            contract_sheet = await _contract_sheet(
                records,
                organisation.id,
                assignment,
                their_assignments,
                record.month,
                today,
                tz,
                expired_before,
            )
            worked = beats[member.user_id]
            counted = [b for b in worked if b.project_id == project_id]
            if contract_sheet is not None:
                counted += sessions_elsewhere(assignment, their_assignments, worked, tz)
            counted = [b for b in counted if local_date(b.start, tz) >= first]
            if not (counted or absences or _on_it(assignment, contract_sheet, first, last, tz)):
                continue
            on_sheet = {b.id for b in counted}
            whole = over_the_month(
                contract_sheet,
                first,
                last,
                hours_by_counted_day(assignment, counted, tz),
                absences,
            )
            sheets.append(
                MonthSheet(
                    project_id=project_id,
                    project=project.project.name,
                    organisation=organisation.name,
                    user_id=member.user_id,
                    person=member.name,
                    timezone=tz.key,
                    sheet=whole,
                    clocks=day_clocks(
                        counted,
                        tz,
                        [b for b in worked if b.project_id != project_id and b.id not in on_sheet],
                    ),
                    counted_by=await sheet_counted_by(
                        project_id, their_assignments, whole, tz, name_of
                    ),
                )
            )
    return sheets

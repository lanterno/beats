"""A month to print (docs/work-contracts.md, "The month, printed"): the
timesheet's figures with the clock beside them — each day's first start, last
end and every break — for a day job's own page and for an organisation's.

The figures are `timesheet.py`'s, untouched, so a printed month and its CSV
agree by construction. What is worked out here is the clock, and for an
organisation the days its record holds outside a contract, or with none.

A break is the time between two entries of a day on this project in which the
person was on no project of the same organisation. On a personal project it is
the time between two of its own entries: what else the person did is nobody's
business on a sheet that goes to an employer, and no other project is read.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo

from beats.domain.billing import utc_range
from beats.domain.contracts import absences_by_day, round_hours
from beats.domain.exceptions import UnknownHolidayRegion
from beats.domain.holidays import contract_holidays
from beats.domain.models import Absence, Beat, OrgAssignment
from beats.domain.organisation_record import (
    Record,
    balance_withheld,
    carried_into,
    contract_on_record,
    counted_from,
    counted_hours,
    hours_by_counted_day,
    last_day_on,
    organisation_zone,
)
from beats.domain.ports import OrganisationRecords, OrganisationStore
from beats.domain.timesheet import (
    COMPANY_HOLIDAY,
    Timesheet,
    TimesheetDay,
    assemble_timesheet,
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
    beats = await records.beats_of_member(organisation_id, project_id, user_id)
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
        counted_hours(assignment, beats, tz),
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
    outside their time on the project gets none."""
    organisation = record.organisation
    first, last = record.first, min(record.last, today - timedelta(days=1))
    if organisation.id is None or first > last:
        return []
    tz = organisation_zone(organisation)
    people = {m.user_id for p in record.projects for m in p.members}
    assignments = {
        (a.project_id, a.user_id): a
        for a in await store.list_assignments(organisation.id, active_only=False)
        if a.user_id in people
    }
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

    sheets: list[MonthSheet] = []
    for project in record.projects:
        for member in project.members:
            project_id = project.project.id or ""
            assignment = assignments.get((project_id, member.user_id))
            if assignment is None:
                continue
            own = [
                b
                for b in beats[member.user_id]
                if b.project_id == project_id and local_date(b.start, tz) >= first
            ]
            absences = offs[(project_id, member.user_id)]
            contract_sheet = await _contract_sheet(
                records, organisation.id, assignment, record.month, today, tz, expired_before
            )
            if not (own or absences or _on_it(assignment, contract_sheet, first, last, tz)):
                continue
            sheets.append(
                MonthSheet(
                    project_id=project_id,
                    project=project.project.name,
                    organisation=organisation.name,
                    user_id=member.user_id,
                    person=member.name,
                    timezone=tz.key,
                    sheet=over_the_month(
                        contract_sheet,
                        first,
                        last,
                        hours_by_counted_day(assignment, own, tz),
                        absences,
                    ),
                    clocks=day_clocks(
                        own, tz, [b for b in beats[member.user_id] if b.project_id != project_id]
                    ),
                )
            )
    return sheets

"""What approving a timesheet freezes (docs/organisations.md, decision 23): one
member's month on one project, read as the organisation reads it, with the
hours on the organisation's other projects that its contract counts (decision
39). Who may approve, the states a sheet moves through and the locks an
approval puts on the month are `EmploymentService`'s.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo

from beats.domain.billing import utc_range
from beats.domain.contract_reach import counted_days, months_with
from beats.domain.contracts import (
    absences_by_day,
    expected_on,
    owes,
    term_on,
    worked_by_local_day,
)
from beats.domain.exceptions import DomainException, _spoken_month
from beats.domain.holidays import contract_holidays
from beats.domain.models import (
    Beat,
    CountedDays,
    CountedProjects,
    FrozenMonth,
    Organisation,
    OrgAssignment,
    OrgTimesheet,
    ProjectKind,
)
from beats.domain.organisation_record import (
    MemberClose,
    contract_on_record,
    member_close,
    organisation_zone,
    sessions_elsewhere,
)
from beats.domain.ports import OrganisationRecords, OrganisationStore
from beats.domain.retention import effective_retention_years, retention_cutoff
from beats.domain.timesheet import month_end
from beats.domain.utils import local_date


class Approval(NamedTuple):
    """What an approval stores: the figures, the days on other projects that
    they are of, which stay closed with the month, and the projects with a
    session in them, which decide who may be told them."""

    frozen: FrozenMonth
    counted_days: list[CountedDays]
    counted_projects: CountedProjects | None


class SheetStanding(NamedTuple):
    """What the page that lists sheets has to know of one beside its figures.
    `counted_by` are the projects whose own month has hours of this one too,
    since their contract counts them, and `counted_whole` whether that is all
    of its hours. `takes_contract` is whether the employer can write a contract
    here: on a day job the member is on."""

    counted_by: list[str]
    counted_whole: bool
    takes_contract: bool


async def _days_worked(
    records: OrganisationRecords,
    organisation_id: str,
    sheets: Sequence[OrgTimesheet],
    tz: ZoneInfo,
) -> dict[tuple[str, str, date], set[date]]:
    """The days with a session on each sheet, one read for every month."""
    out: dict[tuple[str, str, date], set[date]] = {
        (sheet.project_id, sheet.user_id, sheet.month): set() for sheet in sheets
    }
    for month in {sheet.month for sheet in sheets}:
        project_ids = {sheet.project_id for sheet in sheets if sheet.month == month}
        start, end = utc_range(month, month_end(month), tz)
        for user_id, beat in await records.beats_between(organisation_id, project_ids, start, end):
            key = (beat.project_id, user_id, month)
            out.setdefault(key, set()).add(local_date(beat.start, tz))
    return out


async def sheet_standings(
    store: OrganisationStore,
    records: OrganisationRecords,
    organisation: Organisation,
    sheets: Sequence[OrgTimesheet],
) -> dict[tuple[str, str, date], SheetStanding]:
    """The standing of each sheet, by its project, member and month. Of several,
    the member's others of the same month are among them, as a list reads them;
    one alone has them read here."""
    organisation_id, tz = organisation.id or "", organisation_zone(organisation)
    theirs: dict[str, list[OrgAssignment]] = {}
    for assignment in await store.counting_assignments(organisation_id):
        theirs.setdefault(assignment.user_id, []).append(assignment)
    projects = {p.id: p for p in await store.list_projects(organisation_id)}
    beside: dict[tuple[str, date], list[OrgTimesheet]] = {}
    for sheet in (
        await store.list_timesheets(
            organisation_id, user_id=sheets[0].user_id, month=sheets[0].month
        )
        if len(sheets) == 1
        else sheets
    ):
        beside.setdefault((sheet.user_id, sheet.month), []).append(sheet)
    held = {
        (sheet.project_id, sheet.user_id, sheet.month): months_with(
            sheet.project_id,
            sheet.month,
            month_end(sheet.month),
            theirs.get(sheet.user_id, []),
            beside.get((sheet.user_id, sheet.month), ()),
            tz,
        )
        for sheet in sheets
    }
    # Where not every day is one project's, the days worked on decide.
    partly = [
        sheet
        for sheet in sheets
        if (days := held[sheet.project_id, sheet.user_id, sheet.month])
        and (len(days) < month_end(sheet.month).day or len({*map(frozenset, days.values())}) > 1)
    ]
    worked = await _days_worked(records, organisation_id, partly, tz)
    out: dict[tuple[str, str, date], SheetStanding] = {}
    for sheet in sheets:
        key = (sheet.project_id, sheet.user_id, sheet.month)
        days = held[key]
        of = month_end(sheet.month).day
        if (with_hours := worked.get(key)) is not None:
            days, of = {day: by for day, by in days.items() if day in with_hours}, len(with_hours)
        named = dict.fromkeys(by for ids in days.values() for by in sorted(ids))
        project = projects.get(sheet.project_id)
        out[key] = SheetStanding(
            counted_by=[projects[by].name for by in named if by in projects],
            counted_whole=0 < len(days) == of,
            takes_contract=project is not None
            and project.kind is ProjectKind.DAY_JOB
            and any(
                a.project_id == sheet.project_id and a.active for a in theirs.get(sheet.user_id, [])
            ),
        )
    return out


class TimerInMonth(DomainException):
    """An approval asked for while a timer still runs in the month, on the
    sheet's project or on another whose hours its contract counts. It has
    `PeriodApproved`'s code, which this answered with before it said why."""

    status_code = 409
    message = "A timer still runs in this month; it has to be stopped first"
    code = "PERIOD_APPROVED"

    def __init__(self, month: date, project: str):
        super().__init__(
            f"A timer started in {_spoken_month(month)} still runs on {project}; it has to be "
            "stopped before the month can be approved"
        )


def _elsewhere(
    assignment: OrgAssignment | None,
    assignments: list[OrgAssignment],
    beats: list[Beat],
    tz: ZoneInfo,
) -> list[Beat]:
    """Of the member's sessions, those on other projects the sheet is of."""
    return sessions_elsewhere(assignment, assignments, beats, tz) if assignment else []


def _counted_projects(
    assignment: OrgAssignment | None, elsewhere: list[Beat], close: MemberClose | None
) -> CountedProjects | None:
    """The other projects the figures hold hours of: the month's, and those of
    every month before it that are in the balance at its close."""
    all_named = close is None or close.all_named
    if (assignment is None or assignment.reach is None) and all_named:
        return None
    held = {b.project_id for b in elsewhere} | (close.on_others if close else frozenset())
    return CountedProjects(project_ids=sorted(held), all_named=all_named)


def _hours(beats: list[Beat], tz: ZoneInfo) -> float:
    return round(sum(worked_by_local_day(beats, tz).values()), 2)


async def freeze_month(
    store: OrganisationStore,
    records: OrganisationRecords,
    organisation: Organisation,
    sheet: OrgTimesheet,
    today: date,
) -> Approval:
    """The month's figures as approval sees them, from the organisation's
    own record reads: the stamped finished entries, the stamped
    absences, and — when the assignment carries a contract — the
    expectation over the month and the balance at its close. The balance
    follows decision 16: withheld (None) while any entry or absence on
    the project is not the organisation's. A month that ends under a term
    that owes no hours has none either. A contract that counts hours on the
    organisation's other projects has them in `worked`, `entries` and the
    balance; the days off are the sheet's own project's."""
    tz = organisation_zone(organisation)
    organisation_id = organisation.id or ""
    first, last = sheet.month, month_end(sheet.month)
    start, end = utc_range(first, last, tz)
    assignments = await store.counting_assignments(organisation_id, user_id=sheet.user_id)
    assignment = next((a for a in assignments if a.project_id == sheet.project_id), None)
    project_ids = {sheet.project_id}
    if assignment is not None and assignment.reach is not None:
        project_ids |= {a.project_id for a in assignments}

    running = await records.running_in(organisation_id, project_ids, sheet.user_id, start, end)
    if running is not None and (
        running.project_id == sheet.project_id or _elsewhere(assignment, assignments, [running], tz)
    ):
        project = await store.get_project(organisation_id, running.project_id)
        raise TimerInMonth(sheet.month, project.name if project else "a project")
    beats = [
        beat
        for _, beat in await records.beats_between(
            organisation_id, project_ids, start, end, user_id=sheet.user_id
        )
    ]
    elsewhere = _elsewhere(assignment, assignments, beats, tz)
    counted = [b for b in beats if b.project_id == sheet.project_id] + elsewhere
    absences = [
        a
        for _, a in await records.absences_between(
            organisation_id, [sheet.project_id], first, last, user_id=sheet.user_id
        )
    ]
    expected: float | None = None
    close: MemberClose | None = None
    contract = contract_on_record(assignment, tz) if assignment else None
    if contract is not None:
        holidays = contract_holidays(contract, first, last)
        by_day = absences_by_day(absences)
        total = 0.0
        day = first
        while day <= last:
            total += expected_on(contract, day, set(holidays), by_day)
            day += timedelta(days=1)
        # None, and not 0, for a month in which no term owes hours.
        if any(
            owes(term_on(contract, first + timedelta(days=n)))
            for n in range((last - first).days + 1)
        ):
            expected = round(total, 2)
        if assignment is not None:
            expired_before = retention_cutoff(
                today,
                effective_retention_years(
                    organisation.retention_years,
                    organisation.holiday_country,
                ),
            )
            close = await member_close(
                records, organisation_id, assignment, assignments, last, tz, expired_before
            )
    return Approval(
        FrozenMonth(
            worked=_hours(counted, tz),
            worked_elsewhere=_hours(elsewhere, tz),
            counts_other_projects=assignment is not None and assignment.reach is not None,
            expected=expected,
            balance_end=close.balance if close else None,
            entries=len(counted),
            absence_days=sum(0.5 if a.half_day else 1.0 for a in absences),
        ),
        counted_days(assignment, assignments, first, last, tz) if assignment is not None else [],
        _counted_projects(assignment, elsewhere, close),
    )

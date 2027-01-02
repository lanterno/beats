"""The organisation's record, as a shape and as an assembly.

The result types and the two reads that fill them — one month over a set
of projects, and one person's own archive of what they shared — split out
of `organisations.py` at the size ceiling (CLAUDE.md § Conventions). They take
the store and the record reader as arguments rather than a service, in
the same spirit as `ledger.py` and `timesheet.py`: the assembly is a
function of what it was given. Who may ask is still the service's
question (`OrganisationService.record`, `.visible`, `.archive`).
"""

import csv
import io
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from beats.domain.billing import utc_midnight, utc_range
from beats.domain.contract_reach import counted_elsewhere, last_day_on
from beats.domain.contracts import (
    CountedFrom,
    Running,
    owes,
    round_hours,
    running_balance,
    term_on,
    worked_by_local_day,
    worked_through,
)
from beats.domain.csv_cells import typed_cell
from beats.domain.exceptions import (
    UnknownHolidayRegion,
)
from beats.domain.holidays import contract_holidays
from beats.domain.models import (
    Beat,
    CarriedBalance,
    Contract,
    MemberTotals,
    Organisation,
    OrgAssignment,
    OrgMembership,
    OrgProject,
)
from beats.domain.ports import (
    OrganisationAbsenceReader,
    OrganisationBeatReader,
    OrganisationRecords,
    OrganisationStore,
)
from beats.domain.retention import (
    effective_retention_years,
    retention_cutoff,
)
from beats.domain.timesheet import month_end
from beats.domain.utils import local_date, normalize_tz


class RecordEntry(NamedTuple):
    day: date
    start: datetime
    end: datetime
    hours: float
    note: str | None


class RecordAbsence(NamedTuple):
    date: date
    type: str
    half_day: bool


class MemberBalance(NamedTuple):
    as_of: date
    balance: float
    opening: float
    worked: float
    expected_through: float
    adjusted: float
    worked_elsewhere: float  # the part of `worked` on the organisation's other projects


class HoursOn(NamedTuple):
    """Hours on one of the organisation's projects, named."""

    project_id: str
    name: str
    hours: float


class MemberRecord(NamedTuple):
    """One member's slice of one project, as the organisation reads it."""

    user_id: str
    name: str
    shared_from: datetime
    active: bool
    hours: float  # the month's, on this project
    # The month's hours on the organisation's other projects that the contract
    # here counts (decision 39). They are in those projects' `hours`, so a sum
    # over the record leaves them out.
    month_elsewhere: float
    month_elsewhere_on: list[HoursOn]  # the same, by project
    entries: list[RecordEntry]
    absences: list[RecordAbsence]
    has_contract: bool
    balance: MemberBalance | None
    balance_withheld: bool  # there is one, and it isn't the organisation's to read
    totals: MemberTotals


class ProjectRecord(NamedTuple):
    project: OrgProject
    members: list[MemberRecord]


class Record(NamedTuple):
    organisation: Organisation
    month: date
    first: date
    last: date
    projects: list[ProjectRecord]


class ArchiveProject(NamedTuple):
    project_id: str
    name: str
    color: str | None
    hours: float
    entries: list[RecordEntry]
    absences: list[RecordAbsence]


class Archive(NamedTuple):
    organisation: Organisation
    membership: OrgMembership
    hours: float
    projects: list[ArchiveProject]


def record_entry(beat: Beat, tz: ZoneInfo) -> RecordEntry:
    """One finished beat as the record lists it. The readers hand over
    finished beats only (`end` set), so a running one here is a bug."""
    if beat.end is None:
        raise ValueError("the record lists finished beats only")
    return RecordEntry(
        day=local_date(beat.start, tz),
        start=normalize_tz(beat.start),
        end=normalize_tz(beat.end),
        hours=round(beat.duration.total_seconds() / 3600, 2),
        note=beat.note,
    )


def organisation_zone(organisation: Organisation) -> ZoneInfo:
    """The organisation's own timezone, UTC when it names one that is not
    a zone. Every reading of its record buckets days by this, never by the
    caller's (#415)."""
    try:
        return ZoneInfo(organisation.timezone)
    except ZoneInfoNotFoundError, ValueError:
        return ZoneInfo("UTC")


def contract_on_record(assignment: OrgAssignment, tz: ZoneInfo) -> Contract | None:
    """The member's contract as the organisation counts it: over on the day
    the assignment ended, if it was not before. Nobody owes hours to a project
    they were taken off (docs/organisations.md, decision 16)."""
    contract, ended = assignment.contract, last_day_on(assignment, tz)
    if contract is None or ended is None:
        return contract
    return contract.model_copy(update={"ended_on": min(contract.ended_on or ended, ended)})


async def balance_withheld(
    records: OrganisationRecords,
    organisation_id: str,
    assignment: OrgAssignment,
    tz: ZoneInfo,
    expired_before: date,
) -> bool:
    """Whether the organisation is not shown this member's balance.

    A balance sums every hour since the contract began. On a connected
    project with hours before the day the member chose to share from, that
    sum would carry what rule 4 keeps back — so it is withheld, and shown
    only when every entry and absence on the project is the organisation's,
    where it equals the member's own figure. Rows the retention purge
    unstamped are not withheld: they were shared once and have only expired
    (#409), through the day the purge ran with, which a longer period set
    since does not bring back. Where the purge found no balance to carry, a
    contract that begins before its day has none the organisation can know.
    Where it found one, that figure stands: a row dated before it, kept back or
    entered late, is not in it and withholds nothing (decision 38)."""
    carried = carried_into(assignment)
    if carried is not None and carried.balance is None:
        return True
    expired_at = utc_midnight(expired_before, tz)
    if assignment.carried is not None:
        expired_before = max(expired_before, assignment.carried.before)
        expired_at = max(expired_at, normalize_tz(assignment.carried.at))
    return assignment.balance_withheld or await records.has_unshared(
        organisation_id,
        assignment.project_id,
        assignment.user_id,
        private_before=assignment.private_before,
        private_before_day=assignment.private_before_day,
        expired_before=expired_before,
        expired_at=expired_at,
        settled=carried,
    )


def carried_into(assignment: OrgAssignment) -> CarriedBalance | None:
    """What the purge left, where the contract reaches back before it. One that
    begins later counts from its own opening."""
    contract, carried = assignment.contract, assignment.carried
    if contract is None or carried is None or contract.starts_on >= carried.before:
        return None
    return carried


def counted_from(assignment: OrgAssignment) -> CountedFrom | None:
    """Where a pass over the member's contract begins, when not on its first day."""
    carried = carried_into(assignment)
    if carried is None or carried.balance is None:
        return None
    return CountedFrom(carried.before, carried.balance)


def hours_by_counted_day(
    assignment: OrgAssignment, beats: list[Beat], tz: ZoneInfo
) -> dict[date, float]:
    """The member's hours per local day. An entry the purge left, which a later
    change of the organisation's timezone puts on the day before the first
    kept, is counted on that first day, since no figure holds it yet."""
    carried = carried_into(assignment)
    if carried is None:
        return worked_by_local_day(beats, tz)
    since, first = normalize_tz(carried.at), carried.before
    moved = [b for b in beats if normalize_tz(b.start) >= since and local_date(b.start, tz) < first]
    worked = worked_by_local_day([b for b in beats if b not in moved], tz)
    if moved:
        worked[first] = worked.get(first, 0.0) + sum(worked_by_local_day(moved, tz).values())
    return worked


def counted_hours(assignment: OrgAssignment, beats: list[Beat], tz: ZoneInfo) -> dict[date, float]:
    """The hours a pass over the member's contract takes: after a purge, those
    of the entries it left."""
    carried = carried_into(assignment)
    if carried is not None:
        since = normalize_tz(carried.at)
        beats = [b for b in beats if normalize_tz(b.start) >= since]
    return hours_by_counted_day(assignment, beats, tz)


def sessions_elsewhere(
    assignment: OrgAssignment, assignments: Sequence[OrgAssignment], beats: list[Beat], tz: ZoneInfo
) -> list[Beat]:
    """Of a member's sessions on the organisation's record, those on other
    projects that this assignment's contract counts (`contract_reach.py`), off
    all their assignments there. After a purge, of those it left: the balance
    it carried holds the rest."""
    counted = counted_elsewhere(assignment, assignments, beats, tz, tz)
    carried = carried_into(assignment)
    if carried is None:
        return counted
    since = normalize_tz(carried.at)
    return [beat for beat in counted if normalize_tz(beat.start) >= since]


async def contract_sessions(
    records: OrganisationRecords,
    organisation_id: str,
    assignment: OrgAssignment,
    assignments: Sequence[OrgAssignment],
    since: date,
    tz: ZoneInfo,
) -> tuple[list[Beat], list[Beat]]:
    """The finished sessions a pass over the member's contract takes: those on
    its own project, and those it counts on others. One read for both."""
    project_ids = {assignment.project_id}
    if assignment.reach is not None:
        project_ids |= {a.project_id for a in assignments}
    beats = await records.beats_of_member(
        organisation_id, project_ids, assignment.user_id, utc_midnight(since, tz)
    )
    own = [beat for beat in beats if beat.project_id == assignment.project_id]
    return own, sessions_elsewhere(assignment, assignments, beats, tz)


async def carry_over(
    records: OrganisationRecords,
    organisation_id: str,
    assignment: OrgAssignment,
    assignments: Sequence[OrgAssignment],
    before: date,
    tz: ZoneInfo,
) -> CarriedBalance:
    """What to leave on an assignment as its rows dated before `before` expire,
    asked while they are still there. The balance is kept under a term that
    owes no hours too, where it is shown to nobody: a later term counts on
    from it."""
    contract = assignment.contract
    carried = CarriedBalance(
        before=before,
        at=utc_midnight(before, tz),
        counts_others=assignment.reach is not None
        or (assignment.carried is not None and assignment.carried.counts_others),
    )
    if contract is None or contract.starts_on >= before:
        return carried
    last = before - timedelta(days=1)
    read = await _member_running(
        records, organisation_id, assignment, assignments, last, tz, before
    )
    return carried.model_copy(update={"balance": read.running.closes[last] if read else None})


async def merged_carry(
    records: OrganisationRecords,
    organisation: Organisation,
    kept: OrgAssignment,
    other: OrgAssignment,
    today: date,
) -> CarriedBalance | None:
    """The carry of two assignments folded into one (decision 28), asked before
    their rows are one: that of `kept`, whose contract survives. The balance is
    not known where rows of the other expired later than it reaches, since
    their hours are in no figure; nor where the member kept some of the other
    back, whose adjustments would tell of them."""
    mine, theirs = kept.carried, other.carried
    if theirs is not None and (mine is None or mine.before < theirs.before):
        return theirs.model_copy(update={"balance": None})
    if mine is None or mine.balance is None:
        return mine
    years = effective_retention_years(organisation.retention_years, organisation.holiday_country)
    withheld = await balance_withheld(
        records,
        organisation.id or "",
        other,
        organisation_zone(organisation),
        retention_cutoff(today, years),
    )
    return mine.model_copy(update={"balance": None}) if withheld else mine


class _Pass(NamedTuple):
    running: Running
    elsewhere: dict[date, float]  # the hours on other projects that are in it
    on_others: frozenset[str]  # the projects those are on


async def _member_running(
    records: OrganisationRecords,
    organisation_id: str,
    assignment: OrgAssignment,
    assignments: Sequence[OrgAssignment],
    through: date,
    tz: ZoneInfo,
    expired_before: date,
) -> _Pass | None:
    """The pass over the member's contract through a day, off the
    organisation's own reads, with that day's close: what the balance as of
    a day and the balance at its close are both read from. `assignments` are
    all of the member's in the organisation, since the contract may count
    hours on the others. None where the organisation has none to read, or the
    day itself has expired."""
    contract = contract_on_record(assignment, tz)
    if contract is None:
        return None
    if await balance_withheld(records, organisation_id, assignment, tz, expired_before):
        return None
    counted = counted_from(assignment)
    if counted is not None and through < counted.day:
        return None
    start = counted.day if counted is not None else contract.starts_on
    own, others = await contract_sessions(
        records, organisation_id, assignment, assignments, contract.starts_on, tz
    )
    absences = [
        a
        for _, a in await records.absences_between(
            organisation_id, [assignment.project_id], start, through, user_id=assignment.user_id
        )
    ]
    adjustments = await records.adjustments_of_member(
        assignment.project_id, assignment.user_id, start, through
    )
    try:
        holidays = set(contract_holidays(contract, start, through))
    except UnknownHolidayRegion:
        return None
    running = running_balance(
        contract,
        absences,
        holidays,
        counted_hours(assignment, own + others, tz),
        adjustments,
        through,
        closes_on=[through],
        start=counted,
    )
    on_others = frozenset(b.project_id for b in others if local_date(b.start, tz) <= through)
    return _Pass(running, counted_hours(assignment, others, tz), on_others)


def _measured(assignment: OrgAssignment, day: date, tz: ZoneInfo) -> bool:
    """Whether a balance is shown on `day` at all: not on one whose term owes
    no hours, as on the member's own pages (docs/work-contracts.md, *The null
    rule*). Once the assignment has ended, its last day decides."""
    day = min(day, last_day_on(assignment, tz) or day)
    return assignment.contract is not None and owes(term_on(assignment.contract, day))


async def member_balance(
    records: OrganisationRecords,
    organisation_id: str,
    assignment: OrgAssignment,
    assignments: Sequence[OrgAssignment],
    today: date,
    tz: ZoneInfo,
    expired_before: date,
) -> MemberBalance | None:
    """The balance as of today, a day that is not over: its hours count and
    what it owes does not yet. For a day that is over, `member_close`. Of an
    assignment that ended, the one it closed at."""
    if not _measured(assignment, today, tz):
        return None
    read = await _member_running(
        records, organisation_id, assignment, assignments, today, tz, expired_before
    )
    if read is None:
        return None
    terms = read.running.terms
    return MemberBalance(
        as_of=today,
        balance=round(terms.balance, 2),
        opening=round(terms.opening, 2),
        worked=round(terms.worked, 2),
        expected_through=round(terms.expected_through, 2),
        adjusted=round(terms.adjusted, 2),
        worked_elsewhere=round(worked_through(read.elsewhere, today), 2),
    )


class MemberClose(NamedTuple):
    """A balance at the end of a day, and whose hours are in it."""

    balance: float
    on_others: frozenset[str]  # the other projects it holds a session of
    all_named: bool  # whether those are all: a balance the purge left can hold more


async def member_close(
    records: OrganisationRecords,
    organisation_id: str,
    assignment: OrgAssignment,
    assignments: Sequence[OrgAssignment],
    day: date,
    tz: ZoneInfo,
    expired_before: date,
) -> MemberClose | None:
    """The balance at the end of `day`, what the day owes included. Approving
    a month stores its last day's."""
    if not _measured(assignment, day, tz):
        return None
    read = await _member_running(
        records, organisation_id, assignment, assignments, day, tz, expired_before
    )
    if read is None:
        return None
    carried = carried_into(assignment)
    return MemberClose(
        round_hours(read.running.closes[day]),
        read.on_others,
        all_named=carried is None or not carried.counts_others,
    )


async def assemble_record(
    store: OrganisationStore,
    records: OrganisationRecords,
    now: datetime,
    organisation: Organisation,
    projects: list[OrgProject],
    month: date,
    *,
    user_id: str | None,
) -> Record:
    """One month of the organisation's record over `projects`: per
    project, per member assigned (now or before), the finished entries
    started in the month in the organisation's timezone, the absences,
    the all-time totals and the balance of a contract if there is one.
    With `user_id`, that member's slice alone — the same queries,
    narrowed."""
    if organisation.id is None:
        raise ValueError("a stored organisation has an id")
    organisation_id = organisation.id
    tz = organisation_zone(organisation)
    today = local_date(now, tz)
    # The day the organisation's own retention reaches back to: a row
    # older than it has expired, which is why an unstamped one there
    # does not withhold a balance (#409).
    expired_before = retention_cutoff(
        today,
        effective_retention_years(organisation.retention_years, organisation.holiday_country),
    )
    first, last = month, month_end(month)
    start, end = utc_range(first, last, tz)
    project_ids = [p.id for p in projects]
    assignments = await store.counting_assignments(organisation_id, user_id=user_id)
    members = {m.user_id: m for m in await store.list_members(organisation_id, active_only=False)}
    beats = await records.beats_between(organisation_id, project_ids, start, end, user_id=user_id)
    absences = await records.absences_between(
        organisation_id, project_ids, first, last, user_id=user_id
    )
    totals = await records.totals(organisation_id, project_ids, user_id=user_id)

    names = {p.id: p.name for p in projects}
    held_by: dict[str, list[OrgAssignment]] = {}
    for a in assignments:
        held_by.setdefault(a.user_id, []).append(a)

    entries: dict[tuple[str, str], list[RecordEntry]] = {}
    worked_by: dict[str, list[Beat]] = {}
    for uid, beat in beats:
        entries.setdefault((beat.project_id, uid), []).append(record_entry(beat, tz))
        worked_by.setdefault(uid, []).append(beat)
    offs: dict[tuple[str, str], list[RecordAbsence]] = {}
    for uid, absence in absences:
        offs.setdefault((absence.project_id, uid), []).append(
            RecordAbsence(date=absence.date, type=absence.type.value, half_day=absence.half_day)
        )

    out: list[ProjectRecord] = []
    for project in projects:
        member_records: list[MemberRecord] = []
        for a in (x for x in assignments if x.project_id == project.id):
            key = (project.id, a.user_id)
            own = entries.get(key, [])
            membership = members.get(a.user_id)
            theirs = held_by[a.user_id]
            balance = await member_balance(
                records, organisation_id, a, theirs, today, tz, expired_before
            )
            on: dict[str, float] = {}
            for beat in sessions_elsewhere(a, theirs, worked_by.get(a.user_id, []), tz):
                on[beat.project_id] = on.get(beat.project_id, 0.0) + record_entry(beat, tz).hours
            member_records.append(
                MemberRecord(
                    user_id=a.user_id,
                    name=membership.name if membership else "a former member",
                    shared_from=a.shared_from,
                    active=a.active,
                    hours=round(sum(e.hours for e in own), 2),
                    month_elsewhere=round(sum(on.values()), 2),
                    month_elsewhere_on=[
                        HoursOn(p, name, round(on[p], 2)) for p, name in names.items() if p in on
                    ],
                    entries=own,
                    absences=offs.get(key, []),
                    has_contract=a.contract is not None,
                    balance=balance,
                    balance_withheld=balance is None and _measured(a, today, tz),
                    totals=totals.get(key, MemberTotals()),
                )
            )
        out.append(ProjectRecord(project, member_records))
    return Record(organisation, month, first, last, out)


async def assemble_archive(
    store: OrganisationStore,
    organisation: Organisation,
    membership: OrgMembership,
    organisation_id: str,
    user_id: str,
    beats: OrganisationBeatReader,
    absences: OrganisationAbsenceReader,
    tz: ZoneInfo,
) -> Archive:
    """The person's own hours and days off stamped as this organisation's
    record, grouped by project — read-only, kept after leaving,
    exportable. Read through the person's own user-scoped repositories:
    it is their view."""
    own = await beats.list_for_organisation(organisation_id)
    days_off = await absences.list_for_organisation(organisation_id)
    project_ids = {b.project_id for b in own} | {a.project_id for a in days_off}
    names = await store.project_names(organisation_id, project_ids)
    entries: dict[str, list[RecordEntry]] = {pid: [] for pid in project_ids}
    offs: dict[str, list[RecordAbsence]] = {pid: [] for pid in project_ids}
    for beat in own:
        entries[beat.project_id].append(record_entry(beat, tz))
    for absence in days_off:
        offs[absence.project_id].append(
            RecordAbsence(date=absence.date, type=absence.type.value, half_day=absence.half_day)
        )
    projects = [
        ArchiveProject(
            project_id=pid,
            name=names[pid].name if pid in names else "a project since removed",
            color=names[pid].color if pid in names else None,
            hours=round(sum(e.hours for e in entries[pid]), 2),
            entries=entries[pid],
            absences=offs[pid],
        )
        for pid in sorted(project_ids)
    ]
    return Archive(
        organisation=organisation,
        membership=membership,
        hours=round(sum(p.hours for p in projects), 2),
        projects=projects,
    )


def archive_csv(archive: Archive) -> str:
    """The archive as RFC 4180 CSV: a row per entry and per absence —
    project, local day, kind (`entry`, or the absence's type), start, end,
    hours and the note; an absence's start, end and hours are blank, and a
    half day says so in the note's place."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["project", "day", "kind", "start", "end", "hours", "note"])
    for project in archive.projects:
        for e in project.entries:
            writer.writerow(
                [
                    typed_cell(project.name),
                    e.day.isoformat(),
                    "entry",
                    e.start.isoformat(),
                    e.end.isoformat(),
                    f"{e.hours:.2f}",
                    typed_cell(e.note),
                ]
            )
        for a in project.absences:
            writer.writerow(
                [
                    typed_cell(project.name),
                    a.date.isoformat(),
                    a.type,
                    "",
                    "",
                    "",
                    "half day" if a.half_day else "",
                ]
            )
    return out.getvalue()


def record_csv(record: Record) -> str:
    """The month's record as RFC 4180 CSV — the report an accountant files: a
    row per entry, then a row per day off, project by project and member by
    member. A day off has its type in `day_off` and how much of the day in
    `days`, no clock, and no hours worked. Clock times are the organisation's
    own, each with its offset, as in the compliance CSV. The spreadsheet for a
    bill (scripts/gen_bill_sheet.py) reads the columns by their place and tells
    a day off by `day_off`, so a new column goes last."""
    tz = organisation_zone(record.organisation)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        ["project", "member", "day", "start", "end", "hours", "note", "day_off", "days"]
    )
    for project in record.projects:
        for member in project.members:
            for e in member.entries:
                writer.writerow(
                    [
                        typed_cell(project.project.name),
                        typed_cell(member.name),
                        e.day.isoformat(),
                        e.start.astimezone(tz).isoformat(),
                        e.end.astimezone(tz).isoformat(),
                        f"{e.hours:.2f}",
                        typed_cell(e.note),
                        "",
                        "",
                    ]
                )
            for a in member.absences:
                writer.writerow(
                    [
                        typed_cell(project.project.name),
                        typed_cell(member.name),
                        a.date.isoformat(),
                        "",
                        "",
                        "0.00",
                        "",
                        a.type,
                        "0.5" if a.half_day else "1",
                    ]
                )
    return out.getvalue()

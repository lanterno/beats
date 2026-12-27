"""Which contract a session counts for, where an employer's contract counts the
hours on all of the organisation's projects (docs/organisations.md, decision 39).

An assignment's contract counts its own project's hours. One with a reach
(`ContractReach`) also counts the member's sessions on that organisation's other
projects. The assignment such a contract is on is called the holder here, and
the hours it counts on other projects are the ones worked elsewhere.

The rule is `holder_of`, and everything else asks it: which sessions a balance
takes, which month an edit is locked by, and whose figures a contract write
moves. The member's pages and the organisation's record call the same functions
over the same rows, all of the member's assignments in the organisation, those
that have ended included, so the two cannot differ on whose an hour is. Both
leave out the contracts that count nothing first (`of_day_jobs`).
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import date, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo

from beats.domain.contracts import counts_worked
from beats.domain.exceptions import DomainException, _spoken
from beats.domain.models import (
    Beat,
    CountedDays,
    OrgAssignment,
    OrgTimesheet,
    Project,
    TimesheetStatus,
)
from beats.domain.utils import local_date

_DAY = timedelta(days=1)


class DayOffOnContract(DomainException):
    """A new day off on a project whose hours another project's contract
    counts. A contract is owed less by its own project's days off alone, so
    one recorded here would leave the week expecting it to be worked."""

    status_code = 409
    message = "Days off belong on the project with the contract that counts these hours."
    code = "DAY_OFF_ON_CONTRACT"

    def __init__(self, holder: OrgAssignment):
        super().__init__(
            self.message
            if holder.active
            else f"{self.message} The assignment to that project has ended, so the organisation "
            "has to assign that project again before one can be recorded."
        )


class ContractCountsOtherProjects(DomainException):
    """A contract's figures asked for by a reader that was given only some of
    the projects the contract counts hours on: an assistant or a key limited to
    a list. Told without the rest they would be wrong, and told whole they
    would give the rest away."""

    status_code = 409
    message = (
        "This contract counts hours on more projects than were given here, so what is left "
        "of its week and its balance are not told."
    )
    code = "CONTRACT_COUNTS_OTHER_PROJECTS"


class ContractReachTaken(DomainException):
    """An employer's contract that would count the hours on all projects on days
    when another contract of the same person does already. That one can be
    ended, or set to count its own project alone."""

    status_code = 409
    message = "Another contract already counts this person's hours on all projects"
    code = "CONTRACT_REACH_TAKEN"

    def __init__(self, project: str, since: date):
        super().__init__(
            f"The contract on {project} counts this person's hours on all projects from "
            f"{_spoken(since)}. End it, or let it count its own project alone, first."
        )


class ReachBeforeKept(DomainException):
    """A contract that would begin to count other projects' hours on a day whose
    entries the retention purge has taken from the organisation. Its balance
    would owe those days without the hours worked on them."""

    status_code = 409
    message = "The hours on other projects are no longer kept from that day"
    code = "REACH_BEFORE_KEPT"

    def __init__(self, kept_from: date):
        super().__init__(
            f"Entries from before {_spoken(kept_from)} are no longer kept, so hours on other "
            f"projects can count from {_spoken(kept_from)} at the earliest"
        )


class ContractCountsOthers(DomainException):
    """What would end or drop a contract that counts hours on other projects
    while there are some for it to count: they would be in no balance, without
    a word."""

    status_code = 409
    message = (
        "The contract on this project counts the hours on this person's other projects too. End "
        "it, or let it count this project alone, first."
    )
    code = "CONTRACT_COUNTS_OTHERS"


class Assigned(NamedTuple):
    """One member's assignments in one organisation, ended ones included, and
    the organisation's timezone."""

    assignments: list[OrgAssignment]
    zone: ZoneInfo


class Counting(NamedTuple):
    """Whose contract counts a project's hours, and since when it does."""

    holder: OrgAssignment
    from_day: date


def of_day_jobs(
    assignments: Iterable[OrgAssignment], day_jobs: Collection[str]
) -> list[OrgAssignment]:
    """The assignments with the contracts that count something: those on
    `day_jobs`, project ids. A contract can be left on a project of another
    kind from before a kind could not change under one. No page reads it, so
    it keeps no day from the contract that counts the rest, and counts no other
    project's hours either."""
    return [
        a
        if a.contract is None or a.project_id in day_jobs
        else a.model_copy(update={"contract": None, "contract_managed": False, "reach": None})
        for a in assignments
    ]


def last_day_on(assignment: OrgAssignment, zone: ZoneInfo) -> date | None:
    """The organisation's day an assignment ended on, None while it is active."""
    return local_date(assignment.ended_at, zone) if assignment.ended_at is not None else None


def contract_days(assignment: OrgAssignment, zone: ZoneInfo) -> tuple[date, date] | None:
    """The first and last day of an assignment's contract, which is over at the
    latest on the day the assignment ended (decision 16). None without a
    contract, or for one that had not begun by then."""
    contract = assignment.contract
    if contract is None:
        return None
    ends = (contract.ended_on, last_day_on(assignment, zone))
    last = min((day for day in ends if day is not None), default=date.max)
    return (contract.starts_on, last) if contract.starts_on <= last else None


def reaches_from(assignment: OrgAssignment) -> date | None:
    """The first day an assignment's contract counts hours on other projects:
    the one the employer chose, and never before the contract begins. None when
    it counts its own project alone."""
    contract, reach = assignment.contract, assignment.reach
    if contract is None or reach is None:
        return None
    return max(reach.from_day or contract.starts_on, contract.starts_on)


def counts_others(project: Project, day: date) -> bool:
    """Whether the contract of a project, as its member has it, counts hours on
    the organisation's other projects on `day`."""
    contract, owner = project.contract, project.organisation
    if contract is None or owner is None or owner.reach is None:
        return False
    return day >= (owner.reach.from_day or contract.starts_on) and counts_worked(contract, day)


def reach_days(assignment: OrgAssignment, zone: ZoneInfo) -> tuple[date, date] | None:
    """The first and last day an assignment's contract counts hours on other
    projects, or None when there is none."""
    first, days = reaches_from(assignment), contract_days(assignment, zone)
    if first is None or days is None or first > days[1]:
        return None
    return first, days[1]


def reaching_over(
    days: tuple[date, date],
    project_id: str,
    assignments: Iterable[OrgAssignment],
    zone: ZoneInfo,
) -> Counting | None:
    """The member's contract on another project that counts all their hours on
    some of `days`, with its first day; of several, the one that began to last.
    Only of assignments they still have: nobody can end or change a contract
    whose assignment has ended, so it must not stand in the way of the next."""
    found = [
        Counting(a, span[0])
        for a in assignments
        if a.active
        and a.project_id != project_id
        and (span := reach_days(a, zone)) is not None
        and span[0] <= days[1]
        and days[0] <= span[1]
    ]
    return max(found, key=lambda c: (c.from_day, c.holder.project_id), default=None)


def check_reach_is_kept(
    before: OrgAssignment, after: OrgAssignment, assignments: Iterable[OrgAssignment]
) -> None:
    """Refuse a contract that is to count other projects' hours from a day the
    retention purge took entries of, on any of the member's projects (409
    REACH_BEFORE_KEPT). One whose own balance the purge left as of that day may
    move its first day as before: nothing earlier is in its figure (decision
    38)."""
    kept_from = max((a.carried.before for a in assignments if a.carried), default=None)
    first = reaches_from(after)
    if kept_from is None or first is None or first >= kept_from or first == reaches_from(before):
        return
    settled = before.carried is not None and before.carried.before >= kept_from
    if settled and before.reach == after.reach:
        return
    raise ReachBeforeKept(kept_from)


def _in_its_days(assignment: OrgAssignment, day: date, zone: ZoneInfo) -> bool:
    days = contract_days(assignment, zone)
    return days is not None and days[0] <= day <= days[1]


def _counts_elsewhere(assignment: OrgAssignment, day: date, zone: ZoneInfo) -> bool:
    """Whether an assignment's contract takes hours from other projects on
    `day`: within its reach, and only where it counts hours at all. Under a term
    that owes none, the other project's hours would meet nothing but the
    member's own goal for this one."""
    first, contract = reaches_from(assignment), assignment.contract
    return (
        first is not None
        and contract is not None
        and day >= first
        and _in_its_days(assignment, day, zone)
        and counts_worked(contract, day)
    )


def holder_of(
    project_id: str, day: date, assignments: Iterable[OrgAssignment], zone: ZoneInfo
) -> OrgAssignment | None:
    """The assignment on another project whose contract counts the hours worked
    on `project_id` on `day`, or None.

    None on a day the project's own contract covers, whoever manages it and
    whatever its term owes: those hours stay where they are. Where several
    contracts would count the day, the one that began to last does, so that a
    contract revived by a new assignment takes nothing from the current one; of
    two that began together, the one with the greater project id."""
    counting: list[OrgAssignment] = []
    for assignment in assignments:
        if assignment.project_id == project_id:
            if _in_its_days(assignment, day, zone):
                return None
        elif _counts_elsewhere(assignment, day, zone):
            counting.append(assignment)
    return max(counting, key=lambda a: (reaches_from(a) or date.min, a.project_id), default=None)


def counted_days(
    holder: OrgAssignment,
    assignments: Sequence[OrgAssignment],
    first: date,
    last: date,
    zone: ZoneInfo,
) -> list[CountedDays]:
    """The days from `first` through `last` on which the holder's contract
    counts the hours on each of the member's other projects, as runs."""
    if holder.reach is None:
        return []
    runs: list[CountedDays] = []
    for project_id in sorted({a.project_id for a in assignments} - {holder.project_id}):
        run: CountedDays | None = None
        for n in range((last - first).days + 1):
            day = first + timedelta(days=n)
            by = holder_of(project_id, day, assignments, zone)
            if by is None or by.project_id != holder.project_id:
                run = None
            elif run is None:
                run = CountedDays(project_id=project_id, first=day, last=day)
                runs.append(run)
            else:
                run.last = day
    return runs


def counted_by_another(
    project_id: str,
    assignments: Sequence[OrgAssignment],
    first: date,
    last: date,
    zone: ZoneInfo,
) -> dict[date, OrgAssignment]:
    """The days from `first` through `last` whose hours on the project another
    one's contract counts, each with the assignment that contract is on."""
    if not any(a.reach is not None for a in assignments):
        return {}
    days = (first + timedelta(days=n) for n in range((last - first).days + 1))
    held = {day: holder_of(project_id, day, assignments, zone) for day in days}
    return {day: holder for day, holder in held.items() if holder is not None}


def closed_elsewhere(
    project_id: str,
    day: date,
    assignments: Iterable[OrgAssignment],
    sheets: Iterable[OrgTimesheet],
    zone: ZoneInfo,
) -> bool:
    """Whether the hours on `project_id` on `day` are in an approved month of
    another project, among the member's `sheets`: the one whose contract counts
    them today, or one whose contract did when it was approved. Without the
    second, a contract changed since would open what the sheet was made of."""
    holder = holder_of(project_id, day, assignments, zone)
    return any(
        (holder is not None and sheet.project_id == holder.project_id)
        or any(
            run.project_id == project_id and run.first <= day <= run.last
            for run in sheet.counted_days or ()
        )
        for sheet in sheets
        if sheet.status is TimesheetStatus.APPROVED and sheet.month == day.replace(day=1)
    )


def months_with(
    project_id: str,
    month: date,
    last: date,
    assignments: Sequence[OrgAssignment],
    sheets: Iterable[OrgTimesheet],
    zone: ZoneInfo,
) -> dict[date, set[str]]:
    """The days from the 1st, `month`, through `last` whose hours on the project
    are in another project's month too, each with those projects. A month
    approved among the member's `sheets` of it has the days it was approved
    with, whatever its contract counts since; any other has those its contract
    counts today."""
    approved = {
        s.project_id: s.counted_days or ()
        for s in sheets
        if s.status is TimesheetStatus.APPROVED and s.month == month and s.project_id != project_id
    }
    found: dict[date, set[str]] = {}
    for day, holder in counted_by_another(project_id, assignments, month, last, zone).items():
        if holder.project_id not in approved:
            found.setdefault(day, set()).add(holder.project_id)
    for by, runs in approved.items():
        for run in runs:
            if run.project_id == project_id:
                for n in range((run.last - run.first).days + 1):
                    found.setdefault(run.first + timedelta(days=n), set()).add(by)
    return dict(sorted(found.items()))


def _turning_days(assignments: Iterable[OrgAssignment], zone: ZoneInfo) -> list[date]:
    """Every day on which an answer of `holder_of` can change: between two of
    them it is one answer."""
    days: set[date] = set()
    for assignment in assignments:
        span, contract = contract_days(assignment, zone), assignment.contract
        if span is None or contract is None:
            continue
        days.add(span[0])
        if span[1] < date.max:
            days.add(span[1] + _DAY)
        days.update(term.effective_from for term in contract.terms)
        if (first := reaches_from(assignment)) is not None:
            days.add(first)
    return sorted(days)


def _spans(days: Sequence[date]) -> Iterable[tuple[date, date | None]]:
    """The turning days as spans, each its first and last day; the last span
    has no end."""
    for n, day in enumerate(days):
        yield day, days[n + 1] - _DAY if n + 1 < len(days) else None


def counting(
    project_id: str, assignments: Sequence[OrgAssignment], zone: ZoneInfo, today: date
) -> Counting | None:
    """Whose contract counts the project's hours today, or will from a day to
    come, and the day since which it has without a break."""
    if not any(a.reach is not None for a in assignments):
        return None
    current: Counting | None = None
    for first, last in _spans(_turning_days(assignments, zone)):
        holder = holder_of(project_id, first, assignments, zone)
        if holder is None:
            current = None
        elif current is None or current.holder.project_id != holder.project_id:
            current = Counting(holder, first)
        if current is not None and (last is None or last >= today):
            return current
    return None


def on_record(assignment: OrgAssignment, beat: Beat) -> bool:
    """Whether a session on the assignment's project is, or was, that
    organisation's record: it carries the stamp, or the mark the retention purge
    left in its place. Not told by its date: an entry can be the organisation's
    from before the day the member chose to share from, where the employer
    entered it, or where a merge brought that day along from another project. A
    session the member kept back is neither, and counts for no contract but the
    one on its own project."""
    return assignment.organisation_id in (beat.organisation_id, beat.expired_from)


def counted_elsewhere(
    holder: OrgAssignment,
    assignments: Sequence[OrgAssignment],
    beats: Iterable[Beat],
    tz: ZoneInfo,
    zone: ZoneInfo,
) -> list[Beat]:
    """Of `beats`, the sessions on other projects that the holder's contract
    counts, each on the day it started on in `tz`, as its own project's are."""
    if holder.reach is None:
        return []
    others: Mapping[str, OrgAssignment] = {
        a.project_id: a for a in assignments if a.project_id != holder.project_id
    }
    held: dict[tuple[str, date], bool] = {}
    counted: list[Beat] = []
    for beat in beats:
        assignment = others.get(beat.project_id)
        if assignment is None or not on_record(assignment, beat):
            continue
        key = (beat.project_id, local_date(beat.start, tz))
        if key not in held:
            by = holder_of(*key, assignments, zone)
            held[key] = by is not None and by.project_id == holder.project_id
        if held[key]:
            counted.append(beat)
    return counted


def moved(
    before: Sequence[OrgAssignment],
    after: Sequence[OrgAssignment],
    zone: ZoneInfo,
    became: Mapping[str, str] | None = None,
) -> dict[str, date]:
    """The contracts that gain or lose days on other projects when a member's
    assignments change from `before` to `after`: each holder's project id, with
    the first such day. A day before a holder's `carried.before` moves nothing
    of it, since its balance as of then is settled (decision 38). `became` is
    for a merge: the project whose rows are another's afterwards, and that
    one."""
    became = became or {}
    if not any(a.reach is not None for a in (*before, *after)):
        return {}
    first_days: dict[str, date] = {}
    spans = list(_spans(_turning_days((*before, *after), zone)))
    for project_id in {a.project_id for a in (*before, *after)}:
        for first, last in spans:
            was = holder_of(project_id, first, before, zone)
            now = holder_of(became.get(project_id, project_id), first, after, zone)
            held_by = became.get(was.project_id, was.project_id) if was else None
            if held_by == (now and now.project_id):
                continue
            for holder in (was, now):
                if holder is None:
                    continue
                day = max(first, holder.carried.before) if holder.carried else first
                if last is None or day <= last:
                    known = first_days.get(holder.project_id, day)
                    first_days[holder.project_id] = min(known, day)
    return first_days

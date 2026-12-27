"""What the organisation is refused where a contract counts the hours on all of
its projects, and the approvals such a change marks (docs/organisations.md,
decision 39).

`contract_reach.py` says whose an hour is; here that is asked of the store, for
the acts of `OrganisationService` and `EmploymentService` that would move it.
They write the mark on an approved month and, in `write_reach`, the contract.
`balances_under` says beforehand what a reach does to the balance.
"""

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import NamedTuple
from zoneinfo import ZoneInfo

from beats.domain.contract_reach import (
    ContractCountsOthers,
    ContractReachTaken,
    DayOffOnContract,
    check_reach_is_kept,
    closed_elsewhere,
    contract_days,
    holder_of,
    moved,
    reach_days,
    reaching_over,
)
from beats.domain.exceptions import CountingMonthApproved, PeriodApproved, ProjectHasContracts
from beats.domain.models import (
    ContractReach,
    CountedBy,
    Organisation,
    OrgAssignment,
    ProjectKind,
    TimesheetStatus,
)
from beats.domain.organisation_record import member_balance, organisation_zone
from beats.domain.ports import ConnectedBeats, OrganisationRecords, OrganisationStore
from beats.domain.retention import effective_retention_years, retention_cutoff
from beats.domain.utils import local_date


async def _all_of(
    store: OrganisationStore, organisation: Organisation, user_id: str
) -> list[OrgAssignment]:
    return await store.counting_assignments(organisation.id or "", user_id=user_id)


async def taken_by(
    store: OrganisationStore,
    organisation: Organisation,
    assignment: OrgAssignment,
    days: tuple[date, date] | None,
    assignments: Sequence[OrgAssignment],
) -> CountedBy | None:
    """The member's contract on another project that counts all their hours on
    some of `days`, named; None when no other does."""
    zone = organisation_zone(organisation)
    found = reaching_over(days, assignment.project_id, assignments, zone) if days else None
    if found is None:
        return None
    project = await store.get_project(organisation.id or "", found.holder.project_id)
    return CountedBy(
        project_id=found.holder.project_id,
        name=project.name if project else "another project",
        from_day=found.from_day,
    )


async def reach_taken_by(
    store: OrganisationStore, organisation: Organisation, assignment: OrgAssignment, today: date
) -> CountedBy | None:
    """What would refuse this assignment's contract a reach, for the page it is
    chosen on: another contract that has one over the same days. Without a
    contract yet, over any day from today."""
    zone = organisation_zone(organisation)
    days = contract_days(assignment, zone) if assignment.contract else (today, date.max)
    assignments = await _all_of(store, organisation, assignment.user_id)
    return await taken_by(store, organisation, assignment, days, assignments)


async def check_reach_write(
    store: OrganisationStore,
    organisation: Organisation,
    before: OrgAssignment,
    after: OrgAssignment,
    assignments: Sequence[OrgAssignment],
) -> None:
    """Refuse a contract write whose reach begins before the entries the
    organisation still keeps (409 REACH_BEFORE_KEPT), or that has days in
    common with another contract's of the member (409 CONTRACT_REACH_TAKEN).
    Handing a contract back unchanged is refused by neither."""
    check_reach_is_kept(before, after, assignments)
    await _refuse_taken(store, organisation, before, after, assignments)


async def _refuse_taken(
    store: OrganisationStore,
    organisation: Organisation,
    before: OrgAssignment,
    after: OrgAssignment,
    assignments: Sequence[OrgAssignment],
) -> None:
    zone = organisation_zone(organisation)
    days = reach_days(after, zone)
    if not after.contract_managed and days == reach_days(before, zone):
        return
    taken = await taken_by(store, organisation, after, days, assignments)
    if taken is not None:
        raise ContractReachTaken(taken.name, taken.from_day)


class ReachBalances(NamedTuple):
    """A contract's balance today as it counts now and as it would with
    another reach, each None where the record has none to show."""

    as_of: date
    current: float | None
    chosen: float | None


async def balances_under(
    store: OrganisationStore,
    records: OrganisationRecords,
    organisation: Organisation,
    assignment: OrgAssignment,
    reach: ContractReach | None,
    today: date,
) -> ReachBalances:
    """Both as the record has them. A reach that a write would be refused is
    refused here too, or this would tell a figure nobody can have."""
    assignments = await _all_of(store, organisation, assignment.user_id)
    after = assignment.model_copy(update={"reach": reach if assignment.contract else None})
    await check_reach_write(store, organisation, assignment, after, assignments)
    years = effective_retention_years(organisation.retention_years, organisation.holiday_country)
    others = [a for a in assignments if a.project_id != assignment.project_id]

    async def of(it: OrgAssignment) -> float | None:
        found = await member_balance(
            records,
            organisation.id or "",
            it,
            [*others, it],
            today,
            organisation_zone(organisation),
            retention_cutoff(today, years),
        )
        return found.balance if found is not None else None

    return ReachBalances(as_of=today, current=await of(assignment), chosen=await of(after))


async def write_reach(
    store: OrganisationStore,
    organisation: Organisation,
    before: OrgAssignment,
    after: OrgAssignment,
) -> OrgAssignment | None:
    """Store a contract that `check_reach_write` allowed, None where the
    assignment changed under it. Another contract of the member can have been
    given a reach since the check, by a write that did not see this one
    either. So the assignments are read again once it is stored, and where the
    other counts everything on the same days, this write is taken back and
    refused (409 CONTRACT_REACH_TAKEN). Of two at once the later to look always
    finds the other, so both can lose and never both stand."""
    saved = await store.write_assigned_contract(
        before, after.contract, managed=after.contract_managed, reach=after.reach
    )
    if saved is None or saved.reach is None:
        return saved
    assignments = await _all_of(store, organisation, saved.user_id)
    try:
        await _refuse_taken(store, organisation, before, saved, assignments)
    except ContractReachTaken:
        await store.write_assigned_contract(
            saved, before.contract, managed=before.contract_managed, reach=before.reach
        )
        raise
    return saved


async def refuse_locked_elsewhere(
    store: OrganisationStore, organisation: Organisation, project_id: str, user_id: str, day: date
) -> None:
    """Refuse a session on a day whose hours here a contract on another
    project counts, or did when its month was approved, in a month approved
    there (409 PERIOD_APPROVED). It is read by somebody who decides for the
    member, so it says which sheet is in the way."""
    month, zone = day.replace(day=1), organisation_zone(organisation)
    assignments = await _all_of(store, organisation, user_id)
    sheets = await store.list_timesheets(organisation.id or "", user_id=user_id, month=month)
    for sheet in sheets:
        if sheet.project_id == project_id or not closed_elsewhere(
            project_id, day, assignments, [sheet], zone
        ):
            continue
        member = await store.membership(organisation.id or "", user_id)
        project = await store.get_project(organisation.id or "", sheet.project_id)
        raise CountingMonthApproved(
            month,
            member.name if member else "This person",
            project.name if project else "another project",
        )


async def refuse_day_off(
    store: OrganisationStore, organisation: Organisation, project_id: str, user_id: str, day: date
) -> None:
    """Refuse a new day off where a contract on another project counts the
    hours (409 DAY_OFF_ON_CONTRACT), as the member's own route does."""
    assignments = await _all_of(store, organisation, user_id)
    holder = holder_of(project_id, day, assignments, organisation_zone(organisation))
    if holder is not None:
        raise DayOffOnContract(holder)


async def refuse_unassign(
    store: OrganisationStore,
    organisation: Organisation,
    project_id: str,
    user_id: str,
    today: date,
) -> None:
    """Refuse to take a member off a project whose contract goes on counting
    their hours on others after today, while there is another they are on (409
    CONTRACT_COUNTS_OTHERS). Not asked where they leave the organisation: all
    their assignments end then."""
    assignments = [a for a in await _all_of(store, organisation, user_id) if a.active]
    ending = next((a for a in assignments if a.project_id == project_id), None)
    days = reach_days(ending, organisation_zone(organisation)) if ending else None
    if days is None or days[1] <= today:
        return
    others = {a.project_id for a in assignments if a.project_id != project_id}
    named = await store.project_names(organisation.id or "", others)
    if any(not project.archived for project in named.values()):
        raise ContractCountsOthers()


async def check_kind(
    store: OrganisationStore, organisation: Organisation, project_id: str, kind: ProjectKind
) -> dict[str, list[OrgAssignment]]:
    """Refuse a change of a project's kind while an assignment to it, an ended
    one too, has a contract (409 PROJECT_HAS_CONTRACTS), unless it becomes a
    day job. A contract left on another kind then counts again, so what is
    answered is the assignments of those who have one, as they count until
    then, for `mark_moved_since`."""
    organisation_id = organisation.id or ""
    stored = await store.get_project(organisation_id, project_id)
    if stored is None or stored.kind is kind:
        return {}
    on_it = await store.list_assignments(organisation_id, project_id=project_id, active_only=False)
    having = [a.user_id for a in on_it if a.contract is not None]
    if having and kind is not ProjectKind.DAY_JOB:
        raise ProjectHasContracts()
    return {user_id: await _all_of(store, organisation, user_id) for user_id in having}


async def refuse_connect(
    store: OrganisationStore,
    organisation: Organisation,
    connecting: OrgAssignment,
    beats: ConnectedBeats,
) -> None:
    """Refuse to connect a project from a day that would put a session into an
    approved month of a contract on another project (409 PERIOD_APPROVED). The
    latest such month is named: a later day to share from is the way out, or
    that month reopened."""
    others = [
        a
        for a in await _all_of(store, organisation, connecting.user_id)
        if a.project_id != connecting.project_id
    ]
    sheets = [
        sheet
        for sheet in await store.list_timesheets(organisation.id or "", user_id=connecting.user_id)
        if sheet.status is TimesheetStatus.APPROVED
    ]
    if not sheets:
        return
    zone = organisation_zone(organisation)
    assignments = [*others, connecting]
    sessions = await beats.list_by_project(connecting.project_id, connecting.shared_from)
    closed = {
        day.replace(day=1)
        for day in {local_date(beat.start, zone) for beat in sessions}
        if closed_elsewhere(connecting.project_id, day, assignments, sheets, zone)
    }
    if closed:
        raise PeriodApproved(max(closed), elsewhere=True)


def moved_by(
    assignments: Sequence[OrgAssignment], after: OrgAssignment, zone: ZoneInfo
) -> dict[str, date]:
    """Whose contracts gain or lose hours, and from which day, when one of a
    member's assignments becomes `after`."""
    others = [a for a in assignments if a.project_id != after.project_id]
    return moved(assignments, [*others, after], zone)


async def mark_moved_since(
    store: OrganisationStore,
    organisation: Organisation,
    before: Mapping[str, Sequence[OrgAssignment]],
    by: str,
    at: datetime,
) -> None:
    """Mark the approvals moved by a contract that is back in force: on an
    assignment made again, or on a project that is a day job again. `before` is
    each member's assignments as they counted until then, by user."""
    for user_id, assignments in before.items():
        now = await _all_of(store, organisation, user_id)
        days = moved(assignments, now, organisation_zone(organisation))
        await mark_moved(store, organisation.id or "", user_id, days, by, at)


async def mark_moved(
    store: OrganisationStore,
    organisation_id: str,
    user_id: str,
    days: Mapping[str, date],
    by: str,
    at: datetime,
) -> int:
    """Mark the approved months of each project from its day on (decision 23),
    and how many were."""
    marked = 0
    for project_id, from_day in sorted(days.items()):
        marked += await store.mark_timesheets_superseded(
            organisation_id, project_id, user_id, from_day=from_day, by=by, at=at
        )
    return marked

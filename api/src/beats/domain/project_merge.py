"""One of an organisation's projects folded into another (docs/organisations.md,
decision 28): what becomes of each member's assignment, and the order the rows
and documents go in. Who may ask, and the audit entry, are
`OrganisationService.merge_project`'s.
"""

from collections.abc import Collection, Iterable, Mapping
from datetime import date, datetime
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo

from beats.domain.contract_reach import ContractCountsOthers, moved, of_day_jobs
from beats.domain.exceptions import NotADayJob, PeriodApproved
from beats.domain.models import (
    CarriedBalance,
    Organisation,
    OrgAssignment,
    OrgProject,
    OrgTimesheet,
    ProjectKind,
    TimesheetStatus,
)
from beats.domain.organisation_record import merged_carry, organisation_zone
from beats.domain.ports import OrganisationRecords, OrganisationStore
from beats.domain.timesheet import month_end


class Merged(NamedTuple):
    """What a merge did, for its audit entry."""

    moved: dict[str, int]
    dropped_days: dict[str, int]
    dropped_timesheets: int


def _latest[T: (datetime, date)](left: T | None, right: T | None) -> T | None:
    """The later of two optional marks, where unset means no mark at all —
    used where folding two assignments must keep whichever reaches further."""
    if left is None:
        return right
    if right is None:
        return left
    return max(left, right)


def _brings_the_contract(existing: OrgAssignment | None, a: OrgAssignment) -> bool:
    """Whether the contract that survives is the source's: only where the
    target's assignment, if there is one, has none."""
    return a.contract is not None and (existing is None or existing.contract is None)


def fold(
    existing: OrgAssignment, a: OrgAssignment, carried: CarriedBalance | None
) -> OrgAssignment:
    """A member's assignment to the target, with `a`, theirs to the source,
    folded in. The target's survives as it stands (decision 17's spirit), with
    the earlier `shared_from`, and the source's contract where it has none."""
    update: dict[str, Any] = {
        "shared_from": min(existing.shared_from, a.shared_from),
        # Both projects' rows now live under the target, so the merged
        # assignment keeps back both windows of history: the later instant
        # covers the earlier one.
        "private_before": _latest(existing.private_before, a.private_before),
        "private_before_day": _latest(existing.private_before_day, a.private_before_day),
        # What an erasure found kept back it deleted, so nothing but this
        # mark withholds the balance any more.
        "balance_withheld": existing.balance_withheld or a.balance_withheld,
        # Active on either side is active: the member is still on the
        # surviving project. Ended on both ends at the later of the two, so
        # the record still knows when they left.
        "ended_at": (
            None if existing.active or a.active else max(existing.ended_at, a.ended_at)  # ty: ignore[invalid-argument-type]
        ),
        "carried": carried,
    }
    if _brings_the_contract(existing, a):
        # The contract travels whole, `contract_managed` with it: who holds
        # the pen is a term of the contract, not of the assignment it is
        # parked on. So does what it counts.
        update["contract"] = a.contract
        update["contract_managed"] = a.contract_managed
        update["reach"] = a.reach
    return existing.model_copy(update=update)


def _drops_a_reach(existing: OrgAssignment | None, a: OrgAssignment) -> bool:
    """Whether the source's contract, which counts hours on other projects,
    gives way to the target's. Not where a merge that failed half way has put
    it there already."""
    return (
        a.contract is not None
        and a.reach is not None
        and existing is not None
        and existing.contract is not None
        and (existing.contract, existing.reach) != (a.contract, a.reach)
    )


async def _refuse_dropping(
    store: OrganisationStore,
    dropping: OrgAssignment,
    assignments: Iterable[list[OrgAssignment]],
    source: OrgProject,
    target: OrgProject,
) -> None:
    """The refusal, with the ways out that are open: the other way round only
    where nobody's contract would be dropped by that, and another reach only
    where the organisation can still write the contract."""
    membership = await store.membership(dropping.organisation_id, dropping.user_id)
    name = membership.name if membership else "A former member"
    on_both = [
        (on_source, on_target)
        for theirs in assignments
        for on_source in theirs
        for on_target in theirs
        if on_source.project_id == source.id and on_target.project_id == target.id
    ]
    ways: list[str] = []
    if not any(_drops_a_reach(on_source, on_target) for on_source, on_target in on_both):
        ways.append("merge the other way round")
    if dropping.active:
        ways.append(f"let the one on {source.name} count its own project alone first")
    elif membership is not None and membership.active:
        ways.append(
            f"assign them to {source.name} again and let the contract there count its own "
            "project alone first"
        )
    way_out = " or ".join(ways) or (
        "nobody can change the contracts of somebody who has left, so these two projects cannot "
        "be merged"
    )
    raise ContractCountsOthers(
        f"{name} has a contract on both projects, and the one on {source.name} counts the hours "
        f"on their other projects too, so it cannot give way to the one on {target.name}. "
        f"{way_out[0].upper()}{way_out[1:]}."
    )


def _months_moved(
    folded: Mapping[str, OrgAssignment],
    assignments: Mapping[str, list[OrgAssignment]],
    sheets: Iterable[OrgTimesheet],
    source_id: str,
    target_id: str,
    day_jobs: Collection[str],
    zone: ZoneInfo,
) -> list[date]:
    """The approved months, on neither project, of a contract that gains or
    loses hours by the merge (docs/organisations.md, decision 39): a day the
    contract that gives way covered goes to the one that counts the rest, and
    the other way round."""
    first_days = {
        user_id: moved(
            of_day_jobs(before, day_jobs),
            of_day_jobs(
                [
                    *(a for a in before if a.project_id not in (source_id, target_id)),
                    folded[user_id],
                ],
                day_jobs,
            ),
            zone,
            {source_id: target_id},
        )
        for user_id, before in assignments.items()
        if user_id in folded
    }
    return [
        sheet.month
        for sheet in sheets
        if sheet.status is TimesheetStatus.APPROVED
        and (day := first_days.get(sheet.user_id, {}).get(sheet.project_id)) is not None
        and month_end(sheet.month) >= day
    ]


async def merge_projects(
    store: OrganisationStore,
    records: OrganisationRecords,
    organisation: Organisation,
    source: OrgProject,
    target: OrgProject,
    today: date,
) -> Merged:
    """Every row keyed by the source moves to the target with its stamp
    untouched, so rule 4 holds without being re-decided: what the member chose
    to share stays shared from that instant, and what was private stays
    private, now under the surviving project on their own timeline.

    Refused while an approved timesheet exists on either side (409
    PERIOD_APPROVED): a frozen figure must not gain or lose rows silently;
    reopen first. So is one that moves an approved month of a third project,
    whose contract counts the hours on these, and one that would drop a
    contract that counts hours on others (409 CONTRACT_COUNTS_OTHERS). A sheet
    submitted over the source alone is dropped — its
    month no longer stands apart — and is resubmitted over the merged
    project. Refused too where a contract would move to a project that is no
    day job (409 NOT_A_DAY_JOB), whose pages read none.

    A person may have a day off, or a balance adjustment, on one date on both
    projects, and one project holds one a day. The one from the side whose
    contract stays is kept and the other deleted; that is counted.

    Nothing is taken from the source before it is on the target: its
    assignments go after its rows, and its document last. So a merge that
    fails half way leaves everybody's hours on a project they are listed on,
    and making it again finishes it."""
    organisation_id = organisation.id or ""
    sheets = await store.list_timesheets(organisation_id)
    approved = [
        sheet.month
        for sheet in sheets
        if sheet.status is TimesheetStatus.APPROVED and sheet.project_id in (source.id, target.id)
    ]
    if approved:
        raise PeriodApproved(min(approved))
    # Ended assignments fold too. The source's rows move to the target
    # whoever wrote them, and the record is built from assignments — so
    # folding only the active ones and deleting the rest takes a former
    # member, and an erased one, out of a record the employer may be
    # bound to keep (#406).
    assignments: dict[str, list[OrgAssignment]] = {}
    for a in await store.list_assignments(organisation_id, active_only=False):
        assignments.setdefault(a.user_id, []).append(a)
    on_source = [a for theirs in assignments.values() for a in theirs if a.project_id == source.id]
    folded: dict[str, OrgAssignment] = {}
    source_kept_for: set[str] = set()
    for a in on_source:
        existing = next((x for x in assignments[a.user_id] if x.project_id == target.id), None)
        if _brings_the_contract(existing, a) and target.kind is not ProjectKind.DAY_JOB:
            raise NotADayJob(
                f"{target.name} is no day job, so the contracts on {source.name} cannot move to it"
            )
        if _drops_a_reach(existing, a):
            await _refuse_dropping(store, a, assignments.values(), source, target)
        if existing is None:
            folded[a.user_id] = a.model_copy(update={"project_id": target.id})
            continue
        kept, other = existing, a
        if _brings_the_contract(existing, a):
            kept, other = a, existing
            source_kept_for.add(a.user_id)
        carried = await merged_carry(records, organisation, kept, other, today)
        folded[a.user_id] = fold(existing, a, carried)
    day_jobs = {
        p.id for p in await store.list_projects(organisation_id) if p.kind is ProjectKind.DAY_JOB
    }
    zone = organisation_zone(organisation)
    reached = _months_moved(folded, assignments, sheets, source.id, target.id, day_jobs, zone)
    if reached:
        raise PeriodApproved(min(reached), elsewhere=True)
    moved = {a.user_id for a in on_source}
    await store.mark_moving(organisation_id, moved)
    # Before the assignments are written, so that a merge made again after a
    # failure still sees whose contract stays.
    dropped_days = await store.drop_days_on_both(
        source.id, target.id, source_kept_for=source_kept_for
    )
    for assignment in folded.values():
        await store.open_assignment(assignment, keep_personal=False, reopen=False)
    rows = await store.repoint_project_rows(
        source.id, target.id, members={a.user_id for a in on_source if a.active}
    )
    # What an approved month of a third project counted on the source stays
    # closed on the target, and is told to whoever may read that.
    await store.repoint_counted(organisation_id, source.id, target.id)
    await store.delete_assignments(organisation_id, source.id)
    dropped = await store.delete_unapproved_timesheets(organisation_id, source.id)
    await store.mark_moved(organisation_id, moved, source.id)
    await store.delete_project(organisation_id, source.id)
    return Merged(rows, dropped_days, dropped)

"""One of an organisation's projects folded into another (docs/organisations.md,
decision 28): what becomes of each member's assignment, and the order the rows
and documents go in. Who may ask, and the audit entry, are
`OrganisationService.merge_project`'s.
"""

from datetime import date, datetime
from typing import Any, NamedTuple

from beats.domain.exceptions import NotADayJob, PeriodApproved
from beats.domain.models import (
    CarriedBalance,
    Organisation,
    OrgAssignment,
    OrgProject,
    ProjectKind,
    TimesheetStatus,
)
from beats.domain.organisation_record import merged_carry
from beats.domain.ports import OrganisationRecords, OrganisationStore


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
        # parked on.
        update["contract"] = a.contract
        update["contract_managed"] = a.contract_managed
    return existing.model_copy(update=update)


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
    reopen first. A sheet submitted over the source alone is dropped — its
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
    approved = [
        sheet.month
        for project_id in (source.id, target.id)
        for sheet in await store.list_timesheets(organisation_id, project_id=project_id)
        if sheet.status is TimesheetStatus.APPROVED
    ]
    if approved:
        raise PeriodApproved(min(approved))
    # Ended assignments fold too. The source's rows move to the target
    # whoever wrote them, and the record is built from assignments — so
    # folding only the active ones and deleting the rest takes a former
    # member, and an erased one, out of a record the employer may be
    # bound to keep (#406).
    on_source = await store.list_assignments(
        organisation_id, project_id=source.id, active_only=False
    )
    folded: list[OrgAssignment] = []
    source_kept_for: set[str] = set()
    for a in on_source:
        existing = await store.assignment(organisation_id, target.id, a.user_id)
        if _brings_the_contract(existing, a) and target.kind is not ProjectKind.DAY_JOB:
            raise NotADayJob(
                f"{target.name} is no day job, so the contracts on {source.name} cannot move to it"
            )
        if existing is None:
            folded.append(a.model_copy(update={"project_id": target.id}))
            continue
        kept, other = existing, a
        if _brings_the_contract(existing, a):
            kept, other = a, existing
            source_kept_for.add(a.user_id)
        carried = await merged_carry(records, organisation, kept, other, today)
        folded.append(fold(existing, a, carried))
    # Before the assignments are written, so that a merge made again after a
    # failure still sees whose contract stays.
    dropped_days = await store.drop_days_on_both(
        source.id, target.id, source_kept_for=source_kept_for
    )
    for assignment in folded:
        await store.open_assignment(assignment, keep_personal=False, reopen=False)
    moved = await store.repoint_project_rows(
        source.id, target.id, members={a.user_id for a in on_source if a.active}
    )
    await store.delete_assignments(organisation_id, source.id)
    dropped = await store.delete_unapproved_timesheets(organisation_id, source.id)
    await store.delete_project(organisation_id, source.id)
    return Merged(moved, dropped_days, dropped)

"""What each member is handed back when their organisation is deleted
(docs/organisations.md, decision 29): a copy of every project they hold rows or
a contract on, with the rows on it. Who may delete one, and when, is
`OrganisationService`'s.
"""

from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from typing import NamedTuple

from beats.domain.billing import utc_midnight
from beats.domain.contract_reach import contract_days, counted_elsewhere, of_day_jobs
from beats.domain.contracts import hours_together, running_balance, worked_by_local_day
from beats.domain.exceptions import UnknownHolidayRegion
from beats.domain.holidays import contract_holidays
from beats.domain.models import (
    AdjustmentKind,
    BalanceAdjustment,
    Organisation,
    OrgAssignment,
    OrgProject,
    ProjectKind,
)
from beats.domain.models_contracts import _BALANCE_HOURS_BOUND
from beats.domain.organisation_record import contract_on_record, organisation_zone
from beats.domain.ports import OrganisationStore

_DAY = timedelta(days=1)


async def hand_back_projects(
    store: OrganisationStore, organisation: Organisation, today: date
) -> dict[str, int]:
    """Hand every member their copies, and count the projects and the rows of
    each kind. A hand-back takes the assignment with it, so that a re-run after
    a crash finds neither the rows, which are the copy's by then, nor a
    contract to make a second copy for (#414)."""
    organisation_id = organisation.id or ""
    projects = await store.list_projects(organisation_id)
    await _settle_reaches(store, organisation, projects, today)
    assignments = await store.list_assignments(organisation_id, active_only=False)
    living = [a for a in assignments if not a.user_id.startswith("erased:")]
    by_pair = {(a.project_id, a.user_id): a for a in assignments}
    counts: dict[str, int] = {"projects_handed_back": 0}
    for project in projects:
        assert project.id is not None
        holders = await store.row_owner_ids(project.id)
        holders |= {
            a.user_id for a in living if a.project_id == project.id and a.contract is not None
        }
        for user_id in sorted(holders):
            assignment = by_pair.get((project.id, user_id))
            archived = assignment is None or assignment.ended_at is not None
            new_id = await store.hand_back_project(project, user_id, assignment, archived)
            moved = await store.repoint_member_rows(project.id, user_id, new_id)
            await store.delete_assignment(organisation_id, project.id, user_id)
            counts["projects_handed_back"] += 1
            for key, value in moved.items():
                counts[key] = counts.get(key, 0) + value
    return counts


async def _settle_reaches(
    store: OrganisationStore,
    organisation: Organisation,
    projects: Sequence[OrgProject],
    today: date,
) -> None:
    """Before anything is handed back, write the balance of each contract that
    counted hours on several projects down as a reset (decision 39): the copies
    know nothing of each other, and it would fall by every hour worked on the
    others. Then each counts its own project alone, and that of an assignment
    that has ended is over on its last day, as it was on the record. The resets
    are all written first, so that a run stopped half way still finds whose the
    hours were."""
    assignments = [
        a
        for a in await store.list_assignments(organisation.id or "", active_only=False)
        if not a.user_id.startswith("erased:")
    ]
    counting = of_day_jobs(assignments, {p.id for p in projects if p.kind is ProjectKind.DAY_JOB})
    zone = organisation_zone(organisation)
    ends: list[tuple[OrgAssignment, date | None]] = []
    for holder in (a for a in assignments if a.reach is not None):
        theirs = [a for a in counting if a.user_id == holder.user_id]
        closing = await _closing(store, organisation, holder.project_id, theirs, today)
        if closing is not None and closing.reset is not None:
            await store.write_closing_reset(holder.user_id, closing.reset)
        over = contract_on_record(holder, zone) if closing is not None else None
        ends.append((holder, over.ended_on if over is not None else None))
    for holder, ended_on in ends:
        await store.clear_reach(holder, ended_on)


class _Closing(NamedTuple):
    """The balance of a contract that counted hours on other projects: the
    reset to write it down with, None where a run before this one has."""

    reset: BalanceAdjustment | None


async def _closing(
    store: OrganisationStore,
    organisation: Organisation,
    project_id: str,
    assignments: Sequence[OrgAssignment],
    today: date,
) -> _Closing | None:
    """What the contract on `project_id` comes to over everything it counted,
    of a member's `assignments`. None where the copy has the same balance
    without a reset, and where the holidays of the contract's region are not
    known any more, since then there is no balance on the page either.

    The reset is dated the organisation's yesterday, or the contract's last day
    if that is earlier, so that its final balance has it, and holds everything
    the contract counted before that day with all the hours elsewhere, those
    since included. What was worked on the project itself that day and later is
    counted after it, on the copy. A day back, because the copy is read in the
    member's timezone, where the organisation's today can still be yesterday. A
    reset or a cap made since would take the hours elsewhere away again, so the
    balance then goes in its place."""
    holder = next(a for a in assignments if a.project_id == project_id)
    zone = organisation_zone(organisation)
    contract, days = contract_on_record(holder, zone), contract_days(holder, zone)
    if contract is None or days is None or contract.starts_on > today:
        return None
    rows = await store.rows_of_member(
        holder.user_id,
        project_id,
        {a.project_id for a in assignments if a.project_id != project_id},
        since=utc_midnight(contract.starts_on, zone),
        first=contract.starts_on,
        last=today,
    )
    note = f"Balance when {organisation.name} closed. It includes hours on its other projects."
    others: Mapping[date, float] = worked_by_local_day(
        counted_elsewhere(holder, assignments, rows.elsewhere, zone, zone), zone
    )
    # A run that stopped after writing its reset, dated the day before it: the
    # hours through the day it ran on are in it.
    written = [
        a.date
        for a in rows.adjustments
        if a.kind is AdjustmentKind.RESET and a.entered_by is None and a.note == note
    ]
    if written:
        others = {day: hours for day, hours in others.items() if day > max(written) + _DAY}
    if not others:
        return _Closing(None) if written else None
    on = max(contract.starts_on, min(today - _DAY, contract.ended_on or today))
    on = max(
        [
            on,
            *(
                a.date
                for a in rows.adjustments
                if a.kind is not AdjustmentKind.DELTA and a.date <= max(others)
            ),
        ]
    )
    try:
        holidays = set(contract_holidays(contract, contract.starts_on, on))
    except UnknownHolidayRegion:
        return None
    worked = hours_together(worked_by_local_day(rows.beats, zone), others)
    balance = running_balance(
        contract,
        rows.absences,
        holidays,
        {day: hours for day, hours in worked.items() if day < on},
        [a for a in rows.adjustments if a.date <= on],
        on,
    ).terms.balance
    balance += sum(hours for day, hours in others.items() if day >= on)
    bound = float(_BALANCE_HOURS_BOUND)
    return _Closing(
        BalanceAdjustment(
            project_id=project_id,
            date=on,
            kind=AdjustmentKind.RESET,
            hours=round(min(max(balance, -bound), bound), 2),
            note=note,
        )
    )

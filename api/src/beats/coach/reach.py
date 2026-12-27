"""What an assistant limited to some projects can read and change: the wall
under the tools (docs/mcp.md).

An assistant token may be given a list of projects when it is made. Every
reader such a token gets is built here to answer for those projects and no
others, so a tool or a resource is limited without knowing that it is, and a
count or a total is of the given projects because the query is. Four readers
have no such query and drop the rest before they answer: the project list, the
week's plan, which is one document, the approvals, read by organisation, and
the places projects are worked on, where the nearest of all has to be found.

One figure is made of more than the projects it is asked of: an employer's
contract can count the hours on all of the organisation's projects
(docs/organisations.md, decision 39). Where the token was not given every
project with an hour in it, the contract's week and balance are not told at
all, since the hours on the others would be what is left after a subtraction.
An approved month is judged by what its figures held when they were frozen.

The readers are named one by one, never copied from `build_repos`: a field
added to `CoachRepos` has to be given its limited reader here before a
limited token works at all.

What such a token changes goes through the services the app's own writes do,
built here over the same projects (`build_timer_service`, `build_notes`,
`build_asked_changes`), so a change outside them is refused where it would be
written and not only where it was asked for. Billing is read through the app's
own service too, over what of it is the given projects' (`build_billing`).
"""

from __future__ import annotations

import builtins
from collections.abc import Collection, Iterable
from datetime import date
from functools import partial
from typing import Any
from zoneinfo import ZoneInfo

from bson import ObjectId

from beats.auth.mcp_tokens import live_tokens
from beats.coach.repos import CoachRepos, ProjectPlaces
from beats.domain.assistant_notes import AssistantNotes
from beats.domain.assistant_requests import AskedChanges, AssistantRequests
from beats.domain.billing_service import BillingService
from beats.domain.contract_service import ContractService
from beats.domain.exceptions import ProjectNotFound
from beats.domain.models import Beat, BillingBudgetScope, Project, WeeklyPlan
from beats.domain.ports import BillingReader, ProjectPlaceReader, WeeklyPlanReader
from beats.domain.project_places import PlacedProjects
from beats.domain.services import BeatService, TimerService
from beats.infrastructure.assistant_notes import MongoAssistantNoteRepository
from beats.infrastructure.assistant_requests import MongoAssistantRequestRepository
from beats.infrastructure.billing_repositories import (
    MongoBillableOverrideRepository,
    MongoBillingBudgetRepository,
    MongoClientRepository,
    MongoProjectBillingRepository,
    MongoReportLinkRepository,
)
from beats.infrastructure.contract_repositories import (
    MongoAbsenceRepository,
    MongoAdjustmentRepository,
)
from beats.infrastructure.database import Database
from beats.infrastructure.own_approvals import MongoOwnApprovals
from beats.infrastructure.project_repositories import (
    MongoBeatRepository,
    MongoHoursElsewhere,
    MongoPeriodLocks,
    MongoProjectRepository,
    project_repository_for,
)
from beats.infrastructure.repositories import (
    MongoAssistantChangeRepository,
    MongoWeeklyPlanRepository,
)
from beats.infrastructure.signal_repositories import MongoFlowWindowRepository


class GivenProjects:
    """A project list that holds these projects and can find no other.
    Satisfies `ProjectLister` and `ProjectReader`."""

    def __init__(self, projects: Iterable[Project]):
        self._projects = {p.id: p for p in projects if p.id}

    async def list(self, archived: bool = False) -> builtins.list[Project]:
        return [p for p in self._projects.values() if p.archived is archived]

    async def get_by_id(self, project_id: str) -> Project:
        project = self._projects.get(project_id)
        if project is None:
            raise ProjectNotFound(project_id)
        return project


class GivenPlans:
    """The plans with the budgets of these projects only. A week in which
    none of them was planned has no plan: that there is one, for others, is
    not said."""

    def __init__(self, plans: WeeklyPlanReader, project_ids: Collection[str]):
        self._plans = plans
        self._project_ids = project_ids

    async def get_by_week(self, week_of: date) -> WeeklyPlan | None:
        plan = await self._plans.get_by_week(week_of)
        if plan is None:
            return None
        budgets = [b for b in plan.budgets if b.get("project_id") in self._project_ids]
        return plan.model_copy(update={"budgets": budgets}) if budgets else None


class GivenPlaces:
    """Where the given projects are worked on. A place is looked for among all
    of the person's projects first: a directory of another project inside a
    given one's is not the given one's, and to say so would put the person's
    time on it in the wrong record. It is answered as a place no project
    lists."""

    def __init__(self, places: ProjectPlaceReader, project_ids: Collection[str]):
        self._places = places
        self._project_ids = project_ids

    async def find(self, path: str, repository: str) -> PlacedProjects:
        matched_by, found = await self._places.find(path, repository)
        given = [p for p in found if p.id in self._project_ids]
        return PlacedProjects(matched_by if given else None, given)


class GivenSessions:
    """The sessions a limited token's timer is run over. It has to see that a
    timer runs whatever project it is on, since an account has one; it opens
    and closes one on the given projects only. Satisfies `TimerBeatStore`."""

    def __init__(
        self, every: MongoBeatRepository, on_given: MongoBeatRepository, given: Collection[str]
    ):
        self._every = every
        self._on_given = on_given
        self._given = given

    async def get_active(self) -> Beat | None:
        return await self._every.get_active()

    async def get_last(self) -> Beat:
        return await self._on_given.get_last()

    async def create(self, beat: Beat) -> Beat:
        if beat.project_id not in self._given:
            raise ProjectNotFound()
        return await self._on_given.create(beat)

    async def close(self, beat: Beat, fields: Collection[str]) -> Beat | None:
        return await self._on_given.close(beat, fields)


async def _given(user_id: str, project_ids: Collection[str]) -> builtins.list[Project]:
    """Of the projects a token was given, those the person can open now: one
    they have left with its organisation counts no more, though their sessions
    on it are still theirs. A list of which nothing is left is empty; it is
    never taken for no list at all."""
    person = project_repository_for(Database.get_db(), user_id)
    every = [*await person.list(), *await person.list(archived=True)]
    return [p for p in every if p.id in project_ids]


def _on(project_ids: Collection[str]) -> dict:
    """The condition every query of a session meets."""
    return {"project_id": {"$in": list(project_ids)}}


def _hours_elsewhere(
    user_id: str, person: MongoProjectRepository, project_ids: Collection[str] | None
) -> MongoHoursElsewhere:
    """The hours a contract counts on other projects, read over all of the
    person's projects: a session on one the token was not given is what makes
    the contract's figures untold, and nothing else of it leaves the reader.
    Asked of the list as it was made and not of what the person can still open,
    since they chose a project they have left since."""
    every = MongoBeatRepository(Database.get_db().timeLogs, user_id=user_id)
    return MongoHoursElsewhere(person, every, given=project_ids)


async def build_timer_service(user_id: str, project_ids: Collection[str] | None) -> TimerService:
    """The timer an assistant runs, as the app's routes are given it: for a
    token limited to `project_ids`, one that finds and writes to no other
    project, and knows of a timer outside them only that it runs."""
    db = Database.get_db()
    every = MongoBeatRepository(db.timeLogs, user_id=user_id)
    flow = MongoFlowWindowRepository(db.flow_windows, user_id=user_id)
    projects = project_repository_for(db, user_id)
    locks = MongoPeriodLocks(db, user_id, projects)
    if project_ids is None:
        return TimerService(every, projects, flow, locks)
    given = await _given(user_id, project_ids)
    ids = [p.id for p in given if p.id]
    on_given = MongoBeatRepository(db.timeLogs, user_id=user_id, within=_on(ids))
    return TimerService(GivenSessions(every, on_given, ids), GivenProjects(given), flow, locks)


async def build_notes(user_id: str, project_ids: Collection[str] | None) -> AssistantNotes:
    """Where an assistant leaves its notes: for a token limited to
    `project_ids`, on those and the sessions on them, and one outside them is
    not found. What it reads of the notes there are is how many the account
    took today, its own ones sent before, and nothing else."""
    db = Database.get_db()
    notes = MongoAssistantNoteRepository(db.assistant_notes, user_id=user_id)
    if project_ids is None:
        every = MongoBeatRepository(db.timeLogs, user_id=user_id)
        return AssistantNotes(notes, every, project_repository_for(db, user_id))
    given = await _given(user_id, project_ids)
    on_given = MongoBeatRepository(
        db.timeLogs, user_id=user_id, within=_on([p.id for p in given if p.id])
    )
    return AssistantNotes(notes, on_given, GivenProjects(given))


async def build_asked_changes(user_id: str, project_ids: Collection[str] | None) -> AskedChanges:
    """What checks and writes a change an assistant asked for: the services
    the app's routes are given, which for a token limited to `project_ids` find
    no other project. A week's plan is one document, so it is read and written
    whole; the projects it names are looked for among those given first."""
    db = Database.get_db()
    within = None
    person = projects = project_repository_for(db, user_id)
    if project_ids is not None:
        given = await _given(user_id, project_ids)
        projects, within = GivenProjects(given), _on([p.id for p in given if p.id])
    beats = MongoBeatRepository(db.timeLogs, user_id=user_id, within=within)
    locks = MongoPeriodLocks(db, user_id, person)
    return AskedChanges(
        projects,
        BeatService(
            beats,
            MongoBillableOverrideRepository(db.billable_overrides, user_id=user_id),
            MongoAssistantNoteRepository(db.assistant_notes, user_id=user_id),
            MongoFlowWindowRepository(db.flow_windows, user_id=user_id),
            projects,
            locks,
        ),
        ContractService(
            project_repo=projects,
            beat_repo=beats,
            absence_repo=MongoAbsenceRepository(db.absences, user_id=user_id, within=within),
            adjustment_repo=MongoAdjustmentRepository(
                db.balance_adjustments, user_id=user_id, within=within
            ),
            elsewhere=_hours_elsewhere(user_id, person, project_ids),
            locks=locks,
        ),
        MongoWeeklyPlanRepository(db.weekly_plans, user_id=user_id),
    )


def build_requests(user_id: str) -> AssistantRequests:
    """What a person's assistants ask them for, for the assistant that asks
    and for the person who decides."""
    db = Database.get_db()
    return AssistantRequests(
        MongoAssistantRequestRepository(db.assistant_requests, user_id=user_id),
        partial(live_tokens, db, user_id),
        partial(build_asked_changes, user_id),
        MongoAssistantChangeRepository(db.assistant_changes, user_id=user_id),
    )


async def build_billing(user_id: str, project_ids: Collection[str] | None) -> BillingReader:
    """What an assistant reads of billing: the service behind the app's own
    pages, which for a token limited to `project_ids` finds no other project,
    the clients those are billed to and no other client, and the budgets on
    those projects.

    A client's own budget is found only when every project billed to the
    client is given: what it has spent is theirs all together, so it would
    tell of the others."""
    db = Database.get_db()
    projects = project_repository_for(db, user_id)
    on_them: dict[str, Any] | None = None
    their_clients: dict[str, Any] | None = None
    their_budgets: dict[str, Any] | None = None
    if project_ids is not None:
        given = await _given(user_id, project_ids)
        ids = [p.id for p in given if p.id]
        billed = await MongoProjectBillingRepository(db.project_billing, user_id=user_id).list_all()
        clients = {b.client_id for b in billed if b.project_id in ids}
        in_full = clients - {b.client_id for b in billed if b.project_id not in ids}
        projects, on_them = GivenProjects(given), _on(ids)
        their_clients = {"_id": {"$in": [ObjectId(client_id) for client_id in clients]}}
        their_budgets = {
            "$or": [
                {"scope": BillingBudgetScope.PROJECT.value, "scope_id": {"$in": ids}},
                {"scope": BillingBudgetScope.CLIENT.value, "scope_id": {"$in": list(in_full)}},
            ]
        }
    return BillingService(
        clients=MongoClientRepository(db.clients, user_id=user_id, within=their_clients),
        billings=MongoProjectBillingRepository(db.project_billing, user_id=user_id, within=on_them),
        # Asked only of the sessions read below.
        overrides=MongoBillableOverrideRepository(db.billable_overrides, user_id=user_id),
        projects=projects,
        beats=MongoBeatRepository(db.timeLogs, user_id=user_id, within=on_them),
        budgets=MongoBillingBudgetRepository(
            db.billing_budgets, user_id=user_id, within=their_budgets
        ),
        # The service wants one; nothing a `BillingReader` has reads it.
        links=MongoReportLinkRepository(db.report_links, user_id=user_id),
    )


async def build_limited_repos(
    user_id: str, project_ids: Collection[str], tz: ZoneInfo
) -> CoachRepos:
    """The coach's repositories for a token given `project_ids`, asked in `tz`:
    which day a session is on can decide whether a contract counts it."""
    db = Database.get_db()
    given = await _given(user_id, project_ids)
    ids = [p.id for p in given if p.id]
    on_them = _on(ids)
    projects = GivenProjects(given)
    beats = MongoBeatRepository(db.timeLogs, user_id=user_id, within=on_them)
    contracts = ContractService(
        project_repo=projects,
        beat_repo=beats,
        absence_repo=MongoAbsenceRepository(db.absences, user_id=user_id, within=on_them),
        adjustment_repo=MongoAdjustmentRepository(
            db.balance_adjustments, user_id=user_id, within=on_them
        ),
        elsewhere=_hours_elsewhere(user_id, project_repository_for(db, user_id), project_ids),
    )
    withheld = await contracts.withheld(given, tz)
    return CoachRepos(
        project=projects,
        beat=beats,
        timer=beats,
        # A window belongs to the project whose timer ran when it was taken.
        flow=MongoFlowWindowRepository(
            db.flow_windows, user_id=user_id, within={"active_project_id": {"$in": ids}}
        ),
        contracts=contracts,
        plans=GivenPlans(MongoWeeklyPlanRepository(db.weekly_plans, user_id=user_id), ids),
        approvals=MongoOwnApprovals(db, user_id, given=given, listed=project_ids),
        places=GivenPlaces(ProjectPlaces(project_repository_for(db, user_id)), ids),
        # A note on a session carries the session's project, and follows it.
        notes=MongoAssistantNoteRepository(db.assistant_notes, user_id=user_id, within=on_them),
        withheld=withheld,
        limited=True,
    )

"""What an assistant limited to some projects can read: the wall under the
tools (docs/mcp.md).

An assistant token may be given a list of projects when it is made. Every
reader such a token gets is built here to answer for those projects and no
others, so a tool or a resource is limited without knowing that it is, and a
count or a total is of the given projects because the query is. Three readers
have no such query and drop the rest before they answer: the project list, the
week's plan, which is one document, and the approvals, read by organisation.

The readers are named one by one, never copied from `build_repos`: a field
added to `CoachRepos` has to be given its limited reader here before a
limited token works at all.
"""

from __future__ import annotations

import builtins
from collections.abc import Collection, Iterable
from datetime import date

from beats.coach.repos import CoachRepos
from beats.domain.contract_service import ContractService
from beats.domain.exceptions import ProjectNotFound
from beats.domain.models import Project, WeeklyPlan
from beats.domain.ports import WeeklyPlanReader
from beats.infrastructure.contract_repositories import (
    MongoAbsenceRepository,
    MongoAdjustmentRepository,
)
from beats.infrastructure.database import Database
from beats.infrastructure.own_approvals import MongoOwnApprovals
from beats.infrastructure.project_repositories import (
    MongoBeatRepository,
    project_repository_for,
)
from beats.infrastructure.repositories import MongoWeeklyPlanRepository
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


async def build_limited_repos(user_id: str, project_ids: Collection[str]) -> CoachRepos:
    """The coach's repositories for a token given `project_ids`.

    Of those, only the projects the person can open now count: one they have
    left with its organisation is read no more, though their sessions on it
    are still theirs. A list of which nothing is left reads nothing; it is
    never taken for no list at all."""
    db = Database.get_db()
    person = project_repository_for(db, user_id)
    every = [*await person.list(), *await person.list(archived=True)]
    given = [p for p in every if p.id in project_ids]
    ids = [p.id for p in given if p.id]
    on_them = {"project_id": {"$in": ids}}
    projects = GivenProjects(given)
    beats = MongoBeatRepository(db.timeLogs, user_id=user_id, within=on_them)
    return CoachRepos(
        project=projects,
        beat=beats,
        timer=beats,
        # A window belongs to the project whose timer ran when it was taken.
        flow=MongoFlowWindowRepository(
            db.flow_windows, user_id=user_id, within={"active_project_id": {"$in": ids}}
        ),
        contracts=ContractService(
            project_repo=projects,
            beat_repo=beats,
            absence_repo=MongoAbsenceRepository(db.absences, user_id=user_id, within=on_them),
            adjustment_repo=MongoAdjustmentRepository(
                db.balance_adjustments, user_id=user_id, within=on_them
            ),
        ),
        plans=GivenPlans(MongoWeeklyPlanRepository(db.weekly_plans, user_id=user_id), ids),
        approvals=MongoOwnApprovals(db, user_id, given=given),
        limited=True,
    )

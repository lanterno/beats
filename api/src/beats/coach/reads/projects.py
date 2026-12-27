"""The projects with their weekly goals, and this week against them."""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from beats.coach.contract_section import (
    ContractStanding,
    contract_standings,
    counts_its_days_only,
    section_lines,
)
from beats.coach.reads.base import (
    PROJECT_NAME,
    READ,
    Answer,
    Reading,
    Tool,
    ToolContext,
    named,
    no_project_called,
    page_hours,
    text_argument,
)
from beats.coach.repos import fmt_contract_goal, fmt_hours, fmt_minutes
from beats.coach.views import WEEK_VIEW
from beats.domain.contracts import round_hours
from beats.domain.models import ContractWeek, GoalType, LedgerWeek, Project, ProjectKind

logger = logging.getLogger(__name__)

GoalKind = Literal["target", "cap"]
GOAL_KIND = "A target is hours to reach in the week; a cap is hours not to go over."


class ProjectRef(BaseModel):
    """The project a row is about."""

    project_id: str
    project_name: str


# ── get_projects ─────────────────────────────────────────────────────


class ProjectGoal(ProjectRef):
    """A project and what its week asks for."""

    kind: Literal["day job", "freelance", "side project"] = Field(
        description="Only a day job has a work contract, which may set no goal this week."
    )
    archived: bool
    weekly_goal_hours: float | None = Field(
        description="Null without a goal. A contract's is its plain weekly hours, before "
        "holidays and days off."
    )
    goal_type: GoalKind | None = Field(description=GOAL_KIND)
    goal_set_by: Literal["work contract", "the person"] | None
    contract: str | None = Field(description="The contract's term, where it sets the goal.")


class Projects(Reading):
    """The person's projects, with the goal in force this week."""

    week_of: date = Field(description="The Monday of this week.")
    archived_projects: Literal["listed", "left out"]
    projects: list[ProjectGoal]


_KIND: dict[ProjectKind, Literal["day job", "freelance", "side project"]] = {
    ProjectKind.DAY_JOB: "day job",
    ProjectKind.FREELANCE: "freelance",
    ProjectKind.SIDE_PROJECT: "side project",
}


def _project_goal(project: Project, monday: date) -> ProjectGoal:
    """The goal the project page shows for the week. A governing term of 0
    hours is no goal, and hides the personal one."""
    hours, goal_type = project.effective_goal(monday)
    term = project.goal_term(monday) if hours else None
    return ProjectGoal(
        project_id=project.id or "",
        project_name=project.name,
        kind=_KIND[project.kind],
        archived=project.archived,
        weekly_goal_hours=page_hours(hours) if hours else None,
        goal_type=goal_type.value if hours else None,
        goal_set_by=("work contract" if term else "the person") if hours else None,
        contract=fmt_contract_goal(term) if term else None,
    )


def _project_line(project: ProjectGoal) -> str:
    goal = ""
    if project.weekly_goal_hours is not None:
        # The contract's hours to the hundredth, as the page's term reads
        # (`fmt_hours`).
        goal = (
            f" (goal: {fmt_hours(project.weekly_goal_hours)}h/wk, {project.contract})"
            if project.contract
            else f" (goal: {project.weekly_goal_hours}h/wk {project.goal_type})"
        )
    archived = ", archived" if project.archived else ""
    return f"- {project.project_name}{goal} [{project.kind}{archived}, id {project.project_id}]"


async def _get_projects(ctx: ToolContext, tool_input: dict) -> Answer:
    include_archived = bool(tool_input.get("include_archived"))
    projects = (
        await ctx.every_project()
        if include_archived
        else [p for p in ctx.projects if not p.archived]
    )
    # This week in the request timezone, as the goal line and the day
    # context's contract week are, so the three name the same term.
    data = Projects(
        **ctx.clock,
        week_of=ctx.monday,
        archived_projects="listed" if include_archived else "left out",
        projects=[_project_goal(p, ctx.monday) for p in projects],
    )
    lines = [_project_line(p) for p in data.projects]
    return Answer("\n".join(lines) if lines else "No projects found.", data)


GET_PROJECTS = Tool(
    name="get_projects",
    title="Projects",
    description="List the user's projects with their kind, id, weekly goal and status.",
    input_schema={
        "type": "object",
        "properties": {
            "include_archived": {
                "type": "boolean",
                "description": "Include archived projects. Default false.",
            },
        },
        "required": [],
    },
    output=Projects,
    handler=_get_projects,
    scope=READ,
    by_project=True,
)


# ── get_week ─────────────────────────────────────────────────────────

LeftOutReason = Literal[
    "no hours and no goal this week",
    "its week could not be read just now",
    "its contract figures could not be read just now",
]
NOTHING_THIS_WEEK: LeftOutReason = "no hours and no goal this week"
UNREADABLE: LeftOutReason = "its week could not be read just now"
CONTRACT_UNREADABLE: LeftOutReason = "its contract figures could not be read just now"


class ProjectWeek(ProjectRef):
    """One project's week as the project page sets it."""

    worked_hours: float = Field(description="So far, a running timer included.")
    goal_hours: float | None
    goal_type: GoalKind | None = Field(description=GOAL_KIND)
    goal_set_by: Literal["work contract, after holidays and days off", "the person"] | None
    left_hours: float | None = Field(
        description="Hours to go to the target, 0 once it is met. Null on a cap, and when "
        "the contract's figures could not be read."
    )
    goal_met: bool | None = Field(
        description="Whether the target is met. Null where left_hours is."
    )
    counts_only_the_contracts_days: bool = Field(
        description="The contract starts or ends inside this week: the goal and what is left "
        "are its own days', while worked_hours is the whole week's."
    )


class ContractOfProject(ContractStanding, ProjectRef):
    """A day job's week against its contract, with its overtime balance."""


class LeftOut(ProjectRef):
    """A project these figures do not cover, in whole or in part."""

    reason: LeftOutReason


class Week(Reading):
    """This week, Monday to Sunday, so far."""

    now: datetime
    week_of: date = Field(description="The week's Monday.")
    projects: list[ProjectWeek]
    contracts: list[ContractOfProject] = Field(description="The day jobs' contracts.")
    left_out: list[LeftOut]


def _project_week(
    project: Project, week: LedgerWeek, contract_week: ContractWeek | None
) -> ProjectWeek | None:
    """One project's week as the page sets it: the hours against the goal
    the page uses (on a day job the contract's expectation after holidays
    and days off, else the goal resolved for the Monday), or the hours alone.
    What is left of a contract's week is the page's Remaining, never goal less
    worked: hours logged before the contract began are in `worked` and meet
    nothing it expects. None for a week with neither hours nor a goal."""
    by_contract = week.contract_expected is not None
    goal = week.contract_expected if by_contract else week.effective_goal
    goal_type = GoalType.TARGET if by_contract else week.effective_goal_type
    if not goal or goal <= 0:
        goal = None
        if round_hours(week.worked) <= 0:
            return None
    left = None
    if goal is not None and by_contract:
        left = contract_week.remaining if contract_week is not None else None
    elif goal is not None and goal_type is GoalType.TARGET:
        left = round_hours(goal - week.worked)
    set_by = "work contract, after holidays and days off" if by_contract else "the person"
    return ProjectWeek(
        project_id=project.id or "",
        project_name=project.name,
        worked_hours=round_hours(week.worked),
        goal_hours=page_hours(goal) if goal is not None else None,
        goal_type=goal_type.value if goal is not None else None,
        goal_set_by=set_by if goal is not None else None,
        left_hours=max(0.0, left) if left is not None else None,
        goal_met=left <= 0 if left is not None else None,
        counts_only_the_contracts_days=(
            by_contract
            and project.contract is not None
            and counts_its_days_only(project.contract, week.week_of)
        ),
    )


def _week_line(week: ProjectWeek) -> str:
    start = f"- {week.project_name}: {fmt_minutes(week.worked_hours * 60)}"
    if week.goal_hours is None:
        return f"{start}, no goal"
    goal = f"{fmt_hours(week.goal_hours)}h"
    if week.goal_type == "cap":
        return f"{start} of a {goal} cap"
    origin = "goal" if week.goal_set_by == "the person" else "expected by the contract"
    line = f"{start} of {goal} {origin}"
    if week.left_hours is not None:
        line += ", met" if week.goal_met else f", {fmt_minutes(week.left_hours * 60)} left"
    if week.counts_only_the_contracts_days:
        line += " (the contract counts only its own days this week)"
    return line


async def _get_week(ctx: ToolContext, tool_input: dict) -> Answer:
    # The project page's figures: the ledger's current week for every
    # project, then each day job's contract week as the day context writes
    # it. A project whose read fails is left out, logged, as the nudges do,
    # and said to be.
    wanted = text_argument(tool_input, "project_name")
    projects = [p for p in ctx.projects if p.id and not p.archived]
    if wanted:
        projects = named(projects, wanted)
        if not projects:
            raise no_project_called(ctx, wanted, "active project")
    data = Week(
        **ctx.clock,
        now=ctx.local(ctx.now),
        week_of=ctx.monday,
        projects=[],
        contracts=[],
        left_out=[],
    )
    if not projects:
        return Answer("No projects found.", data)

    def leave_out(project: Project, reason: LeftOutReason) -> None:
        data.left_out.append(
            LeftOut(project_id=project.id or "", project_name=project.name, reason=reason)
        )

    # The contract weeks first: a day job's own line takes what is left of
    # its week from them.
    section: list[str] = []
    weeks: dict[str, ContractWeek] = {}
    day_jobs = [p for p in projects if p.kind is ProjectKind.DAY_JOB and p.contract is not None]
    if day_jobs:
        try:
            weeks = await ctx.repos.contracts.current_weeks(day_jobs, ctx.tz, ctx.today)
            standings = contract_standings(day_jobs, weeks, ctx.today)
        except Exception:
            logger.warning("get_week: contract weeks unreadable", exc_info=True)
            for project in day_jobs:
                leave_out(project, CONTRACT_UNREADABLE)
        else:
            section = section_lines(standings)
            data.contracts = [
                ContractOfProject(
                    project_id=project.id or "",
                    project_name=project.name,
                    **standing.model_dump(),
                )
                for project, standing in standings
            ]

    for project in projects:
        try:
            ledger = await ctx.repos.contracts.ledger(project.id or "", 1, ctx.tz)
        except Exception:
            logger.warning("get_week: ledger unreadable for %s", project.id, exc_info=True)
            leave_out(project, UNREADABLE)
            continue
        week = (
            _project_week(project, ledger.weeks[0], weeks.get(project.id or ""))
            if ledger.weeks
            else None
        )
        if week is None:
            leave_out(project, NOTHING_THIS_WEEK)
        else:
            data.projects.append(week)

    lines = [f"Week of {data.week_of} (Monday to Sunday), as of {data.today}:"]
    lines += [_week_line(week) for week in data.projects]
    if not data.projects:
        lines.append("No hours and no goals this week.")
    lines += [
        f"- {out.project_name}: {out.reason}"
        for out in data.left_out
        if out.reason != NOTHING_THIS_WEEK
    ]
    if section:
        lines += ["", *section]
    return Answer("\n".join(lines), data)


GET_WEEK = Tool(
    name="get_week",
    title="This week",
    description="This week (Monday to Sunday) for each active project: the hours worked "
    "so far, a running timer included, against the week's goal; on a day job, against "
    "what the contract expects after holidays and days off, with the overtime balance "
    "and where it would stand by Sunday.",
    input_schema={
        "type": "object",
        "properties": {"project_name": PROJECT_NAME},
        "required": [],
    },
    output=Week,
    handler=_get_week,
    scope=READ,
    by_project=True,
    view=WEEK_VIEW,
)

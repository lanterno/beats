"""What can be attached to a conversation outside the app, by the person or by
their assistant: the MCP server's resources (docs/mcp.md).

Each is an address for something a tool or a page already answers with, read
by the same function, so an attached ledger and an asked-for one say the same.
An address carries ids and a month, never a name. What a client shows of one
is our own words but for its title, which names the project so that the person
can tell it from the next.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from functools import cached_property

from beats.brand import APP_NAME
from beats.coach.contract_section import absence_words
from beats.coach.reads.base import Tool, ToolContext
from beats.coach.reads.projects import GET_WEEK
from beats.coach.reads.weeks import GET_LEDGER, WEEKS_DEFAULT
from beats.domain.exceptions import (
    MonthOutsideContract,
    NoContract,
    NotADayJob,
    UnknownHolidayRegion,
)
from beats.domain.models import Project, ProjectKind
from beats.domain.timesheet import first_of_month, timesheet_csv, timesheet_range

logger = logging.getLogger(__name__)

SCHEME = APP_NAME.lower()


class ResourceNotFound(Exception):
    """An address that names nothing the person can open: no such kind, a
    project that is not there or is somebody else's, a month that is not one
    or that the contract has no finished day in. Which of them is not said."""


class ResourceUnreadable(Exception):
    """A resource that is there and could not be worked out. Its message is
    written to be shown, as a tool's is when it has no figures to give."""


@dataclass(frozen=True)
class Resource:
    """One kind of resource. `uri` is its address, with a `{part}` for each
    argument `read` takes; without any, there is one of it for each person."""

    name: str
    title: str
    """What a client calls it on screen, before the project's name is known."""
    description: str
    uri: str
    mime_type: str
    read: Callable[..., Awaitable[str]]
    parts: str = ""
    """How to fill in the address, said of the template alone: a listed
    resource's is complete."""

    @cached_property
    def pattern(self) -> re.Pattern[str]:
        return re.compile(re.sub(r"\\\{(\w+)\\\}", r"(?P<\1>[^/?#]+)", re.escape(self.uri)))


@dataclass(frozen=True, slots=True)
class Listed:
    """One resource as it is offered: its address and what to call it."""

    resource: Resource
    uri: str
    title: str

    @property
    def name(self) -> str:
        return self.uri.removeprefix(f"{SCHEME}://")


async def _said(ctx: ToolContext, tool: Tool, tool_input: dict) -> str:
    """The text a tool answers with."""
    answer = await tool.handler(ctx, tool_input)
    if answer.data is None:
        raise ResourceUnreadable(answer.text)
    return answer.text


async def _project(ctx: ToolContext, project_id: str) -> Project:
    """By its id alone, archived or not: `project_name` takes a name too."""
    for project in await ctx.every_project():
        if project.id == project_id:
            return project
    raise ResourceNotFound


async def _read_week(ctx: ToolContext) -> str:
    return await _said(ctx, GET_WEEK, {})


async def _read_ledger(ctx: ToolContext, project_id: str) -> str:
    await _project(ctx, project_id)
    return await _said(ctx, GET_LEDGER, {"project_name": project_id})


async def _read_timesheet(ctx: ToolContext, project_id: str, month: str) -> str:
    """The project page's CSV, but for the absence's type: the tools say "day
    off" whatever it was, and so does this."""
    project = await _project(ctx, project_id)
    try:
        first = first_of_month(month)
    except ValueError:
        raise ResourceNotFound from None
    try:
        sheet = await ctx.repos.contracts.timesheet(project_id, first, ctx.tz)
    except NotADayJob, NoContract, MonthOutsideContract:
        raise ResourceNotFound from None
    except UnknownHolidayRegion:
        # Its message names the country, which is not sent (PRIVACY.md).
        logger.warning("timesheet resource: unknown holiday region for %s", project_id)
        raise ResourceUnreadable(
            f"{project.name}: its month cannot be worked out, because the holidays of its "
            "contract's region are not known."
        ) from None
    return timesheet_csv(sheet, absence_word=absence_words(half_day=False))


WEEK = Resource(
    name="week",
    title="This week",
    description="This week so far, each active project against its goal or contract.",
    uri=f"{SCHEME}://week/current",
    mime_type="text/plain",
    read=_read_week,
)

LEDGER = Resource(
    name="ledger",
    title="Week by week",
    description=f"One project's last {WEEKS_DEFAULT} weeks: the hours against each week's goal "
    "and, on a day job, what moved the overtime balance.",
    uri=f"{SCHEME}://ledger/{{project_id}}",
    mime_type="text/plain",
    read=_read_ledger,
    parts="Any project, archived or not, by the id get_projects gives.",
)

TIMESHEET = Resource(
    name="timesheet",
    title="Timesheet",
    description="One month of a day job as CSV, a row per finished day under the contract: "
    "hours expected and worked, holidays, days off, adjustments and the balance.",
    uri=f"{SCHEME}://timesheet/{{project_id}}/{{month}}",
    mime_type="text/csv",
    read=_read_timesheet,
    parts="Any day job, by the id get_projects gives, and any month of its contract, as YYYY-MM.",
)

RESOURCES: tuple[Resource, ...] = (WEEK, LEDGER, TIMESHEET)

TEMPLATES: tuple[Resource, ...] = tuple(r for r in RESOURCES if r.pattern.groups)
"""The kinds there is one of for each project, or each of its months."""

PROJECTS_LISTED = 20
"""How many projects `list_resources` goes through. A client shows the list in
a menu; the templates reach every other project and month."""


async def list_resources(ctx: ToolContext) -> list[Listed]:
    """What the person would most likely attach: this week, and for each
    active project its ledger, the day jobs' first and each followed by its
    timesheets of this month and the last, where those have a day in them."""
    this_month = ctx.today.replace(day=1)
    last_month = (this_month - timedelta(days=1)).replace(day=1)
    listed = [Listed(WEEK, WEEK.uri, WEEK.title)]
    active = [p for p in ctx.projects if p.id and not p.archived]
    active.sort(key=lambda p: p.kind is not ProjectKind.DAY_JOB)
    for project in active[:PROJECTS_LISTED]:
        uri = LEDGER.uri.format(project_id=project.id)
        listed.append(Listed(LEDGER, uri, f"{project.name}: week by week"))
        if project.kind is not ProjectKind.DAY_JOB or project.contract is None:
            continue
        for month in (this_month, last_month):
            if timesheet_range(project.contract, month, ctx.today) is None:
                continue
            uri = TIMESHEET.uri.format(project_id=project.id, month=f"{month:%Y-%m}")
            listed.append(Listed(TIMESHEET, uri, f"{project.name}: timesheet, {month:%B %Y}"))
    return listed


async def read_resource(ctx: ToolContext, uri: str) -> tuple[Resource, str]:
    """What is at an address, and its kind. ResourceNotFound when nothing the
    person can open is."""
    for resource in RESOURCES:
        if match := resource.pattern.fullmatch(uri):
            return resource, await resource.read(ctx, **match.groupdict())
    raise ResourceNotFound

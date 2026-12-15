"""What can be attached to a conversation outside the app, by the person or by
their assistant: the MCP server's resources (docs/mcp.md).

Each is an address for something a tool or a page already answers with, read
by the same function, so an attached ledger and an asked-for one say the same.
An address carries ids and a month, never a name. What a client shows of one
is our own words but for its title, which names the project so that the person
can tell it from the next.
"""

from __future__ import annotations

from datetime import timedelta

from beats.coach.reads.base import Tool, ToolContext
from beats.coach.reads.projects import GET_WEEK
from beats.coach.reads.weeks import GET_LEDGER, WEEKS_DEFAULT
from beats.coach.timesheets import (
    SCHEME,
    TIMESHEET,
    Listed,
    Resource,
    ResourceNotFound,
    ResourceUnreadable,
    project_at,
    timesheet_listed,
)
from beats.domain.models import ProjectKind


async def _said(ctx: ToolContext, tool: Tool, tool_input: dict) -> str:
    """The text a tool answers with."""
    answer = await tool.answer(ctx, tool_input)
    if answer.data is None:
        raise ResourceUnreadable(answer.text)
    return answer.text


async def _read_week(ctx: ToolContext) -> str:
    return await _said(ctx, GET_WEEK, {})


async def _read_ledger(ctx: ToolContext, project_id: str) -> str:
    await project_at(ctx, project_id)
    return await _said(ctx, GET_LEDGER, {"project_name": project_id})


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
        months = [timesheet_listed(ctx, project, month) for month in (this_month, last_month)]
        listed += [sheet for sheet in months if sheet is not None]
    return listed


async def read_resource(ctx: ToolContext, uri: str) -> tuple[Resource, str]:
    """What is at an address, and its kind. ResourceNotFound when nothing the
    person can open is."""
    for resource in RESOURCES:
        if match := resource.pattern.fullmatch(uri):
            return resource, await resource.read(ctx, **match.groupdict())
    raise ResourceNotFound

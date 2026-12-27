"""The tools Pete calls, and the registry both doors read.

Each tool is one `Tool` (coach/reads/base.py): its name, title, description
and input schema, the async handler that answers it, the shape of its
figures, and the doors that offer it. Pete's chat loop runs them in process
(`tool_schemas("pete")`, `execute_tool`); the MCP server serves the same
registry to outside assistants (docs/mcp.md), so a tool added here is defined
once for both and answers with the same figures. The handlers are in
`coach/reads/`, by what they read. Pete's door offers reads only, and none of
billing: the tools that change something (`coach/writes/`) are for an outside
assistant, and then only for one whose token was given that scope.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from beats.coach.reach import build_limited_repos
from beats.coach.reads.approvals import GET_APPROVALS
from beats.coach.reads.base import (
    Answer,
    BillingSource,
    Door,
    Tool,
    ToolContext,
    ToolInputError,
    ToolRefused,
)
from beats.coach.reads.billing import GET_BILLING, GET_BILLING_BUDGETS
from beats.coach.reads.days_off import GET_DAYS_OFF, GET_VACATION
from beats.coach.reads.focus import GET_FOCUS, GET_FOCUS_NOW
from beats.coach.reads.insights import (
    GET_NUDGES,
    GET_PATTERNS,
    GET_PRODUCTIVITY_SCORE,
)
from beats.coach.reads.notes import GET_NOTES
from beats.coach.reads.places import RESOLVE_PROJECT
from beats.coach.reads.projects import GET_PROJECTS, GET_WEEK
from beats.coach.reads.sessions import GET_BEATS, GET_TODAY, SEARCH_BEATS
from beats.coach.reads.weeks import GET_LEDGER, GET_PLAN
from beats.coach.repos import CoachRepos, build_repos
from beats.coach.writes.base import AssistantWriter
from beats.coach.writes.notes import LEAVE_NOTE
from beats.coach.writes.requests import LOG_SESSION, MARK_DAY_OFF, SET_PLAN_TARGETS
from beats.coach.writes.timer import START_TIMER, STOP_TIMER, SWITCH_TIMER
from beats.domain.models import READ_ONLY

__all__ = [
    "TOOLS",
    "TOOL_SCHEMAS",
    "Answer",
    "Tool",
    "ToolContext",
    "ToolInputError",
    "ToolRefused",
    "answer_tool",
    "execute_tool",
    "tool_context",
    "tool_schemas",
    "tools_for",
]

UTC_TZ = ZoneInfo("UTC")

TOOLS: tuple[Tool, ...] = (
    GET_PROJECTS,
    GET_BEATS,
    GET_PRODUCTIVITY_SCORE,
    GET_PATTERNS,
    SEARCH_BEATS,
    GET_WEEK,
    GET_TODAY,
    GET_NUDGES,
    GET_LEDGER,
    GET_PLAN,
    GET_VACATION,
    GET_DAYS_OFF,
    GET_FOCUS,
    GET_FOCUS_NOW,
    GET_APPROVALS,
    RESOLVE_PROJECT,
    GET_NOTES,
    GET_BILLING,
    GET_BILLING_BUDGETS,
    START_TIMER,
    SWITCH_TIMER,
    STOP_TIMER,
    LEAVE_NOTE,
    LOG_SESSION,
    MARK_DAY_OFF,
    SET_PLAN_TARGETS,
)
"""Every tool, in the order the model is shown them."""

_BY_NAME: dict[str, Tool] = {t.name: t for t in TOOLS}


def _offered(tool: Tool, door: Door, *, limited: bool, scopes: Collection[str]) -> bool:
    return door in tool.doors and tool.scope in scopes and (tool.by_project or not limited)


def tools_for(
    door: Door, *, limited: bool = False, scopes: Collection[str] = READ_ONLY
) -> tuple[Tool, ...]:
    """The tools one door offers, in registry order: the reads, and the
    changes whose scope the caller's token has; to an assistant limited to
    some projects, only those whose figures are a project's own."""
    return tuple(t for t in TOOLS if _offered(t, door, limited=limited, scopes=scopes))


def tool_schemas(door: Door) -> list[dict[str, Any]]:
    """The Anthropic tool definitions for one door."""
    return [t.schema() for t in tools_for(door)]


TOOL_SCHEMAS: list[dict[str, Any]] = tool_schemas("pete")
"""What the chat loop sends as `tools`."""


async def tool_context(
    user_id: str,
    *,
    repos: CoachRepos | None = None,
    projects: list | None = None,
    project_ids: Collection[str] | None = None,
    tz: ZoneInfo = UTC_TZ,
    now: datetime | None = None,
    writer: AssistantWriter | None = None,
    billing: BillingSource | None = None,
    as_written: bool = False,
) -> ToolContext:
    """What one read of the person's data runs in, a tool's or a resource's
    (coach/resources.py): their repositories, projects and clock.

    With ``project_ids``, the repositories answer for those projects only
    (coach/reach.py), whatever was handed in. An empty list is a list: it
    reads nothing."""
    if project_ids is not None:
        repos, projects = await build_limited_repos(user_id, project_ids, tz), None
    if repos is None:
        repos = await build_repos(user_id)
    if projects is None:
        projects = await repos.project.list()
    return ToolContext(
        repos, projects, tz, now or datetime.now(UTC), writer, billing, as_written=as_written
    )


async def answer_tool(
    user_id: str,
    tool_name: str,
    tool_input: dict,
    *,
    repos: CoachRepos | None = None,
    projects: list | None = None,
    project_ids: Collection[str] | None = None,
    tz: ZoneInfo = UTC_TZ,
    door: Door = "pete",
    now: datetime | None = None,
    scopes: Collection[str] = READ_ONLY,
    writer: AssistantWriter | None = None,
    billing: BillingSource | None = None,
) -> Answer:
    """Execute a tool and return its answer as text and as figures.

    ``tz`` is the request's timezone, and every tool reads the user's days
    and weeks in it: `get_projects`' week, the dates `get_beats` takes and
    prints, and the score's and the patterns' weeks and days. ``now`` is
    the instant every tool reads as today, the clock's unless given.

    ``project_ids`` are the projects the caller is limited to, None for
    every one. ``scopes`` are what they may do, reading and no more unless
    said, and ``writer`` what a tool that changes something does it through.
    ``billing`` builds what the billing tools read, over those projects too.

    A tool the door does not offer, or not to this caller, answers as an
    unknown one, so none can be reached by naming it."""
    ctx = await tool_context(
        user_id,
        repos=repos,
        projects=projects,
        project_ids=project_ids,
        tz=tz,
        now=now,
        writer=writer,
        billing=billing,
    )
    tool = _BY_NAME.get(tool_name)
    if tool is None or not _offered(tool, door, limited=ctx.repos.limited, scopes=scopes):
        return Answer(f"Unknown tool: {tool_name}", None)
    return await tool.answer(ctx, tool_input)


async def execute_tool(
    user_id: str,
    tool_name: str,
    tool_input: dict,
    *,
    repos: CoachRepos | None = None,
    projects: list | None = None,
    tz: ZoneInfo = UTC_TZ,
    door: Door = "pete",
    now: datetime | None = None,
) -> str:
    """`answer_tool`'s text alone: what the chat loop gives the LLM."""
    answer = await answer_tool(
        user_id, tool_name, tool_input, repos=repos, projects=projects, tz=tz, door=door, now=now
    )
    return answer.text

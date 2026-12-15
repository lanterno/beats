"""The tools Pete calls, and the registry both doors read.

Each tool is one `Tool` (coach/reads/base.py): its name, title, description
and input schema, the async handler that answers it, the shape of its
figures, and the doors that offer it. Pete's chat loop runs them in process
(`tool_schemas("pete")`, `execute_tool`); the MCP server serves the same
registry to outside assistants (docs/mcp.md), so a tool added here is defined
once for both and answers with the same figures. The handlers are in
`coach/reads/`, by what they read.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from beats.coach.reads.approvals import GET_APPROVALS
from beats.coach.reads.base import Answer, Door, Tool, ToolContext, ToolInputError
from beats.coach.reads.days_off import GET_DAYS_OFF, GET_VACATION
from beats.coach.reads.focus import GET_FOCUS
from beats.coach.reads.insights import (
    GET_NUDGES,
    GET_PATTERNS,
    GET_PRODUCTIVITY_SCORE,
)
from beats.coach.reads.projects import GET_PROJECTS, GET_WEEK
from beats.coach.reads.sessions import GET_BEATS, GET_TODAY, SEARCH_BEATS
from beats.coach.reads.weeks import GET_LEDGER, GET_PLAN
from beats.coach.repos import CoachRepos, build_repos

__all__ = [
    "TOOLS",
    "TOOL_SCHEMAS",
    "Answer",
    "Tool",
    "ToolInputError",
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
    GET_APPROVALS,
)
"""Every tool, in the order the model is shown them."""

_BY_NAME: dict[str, Tool] = {t.name: t for t in TOOLS}


def tools_for(door: Door) -> tuple[Tool, ...]:
    """The tools one door offers, in registry order."""
    return tuple(t for t in TOOLS if door in t.doors)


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
    tz: ZoneInfo = UTC_TZ,
    now: datetime | None = None,
) -> ToolContext:
    """What one read of the person's data runs in, a tool's or a resource's
    (coach/resources.py): their repositories, projects and clock."""
    if repos is None:
        repos = await build_repos(user_id)
    if projects is None:
        projects = await repos.project.list()
    return ToolContext(repos, projects, tz, now or datetime.now(UTC))


async def answer_tool(
    user_id: str,
    tool_name: str,
    tool_input: dict,
    *,
    repos: CoachRepos | None = None,
    projects: list | None = None,
    tz: ZoneInfo = UTC_TZ,
    door: Door = "pete",
    now: datetime | None = None,
) -> Answer:
    """Execute a tool and return its answer as text and as figures.

    ``tz`` is the request's timezone, and every tool reads the user's days
    and weeks in it: `get_projects`' week, the dates `get_beats` takes and
    prints, and the score's and the patterns' weeks and days. ``now`` is
    the instant every tool reads as today, the clock's unless given.

    A tool the door does not offer answers as an unknown one, so neither
    door can reach a tool by naming it."""
    ctx = await tool_context(user_id, repos=repos, projects=projects, tz=tz, now=now)
    tool = _BY_NAME.get(tool_name)
    if tool is None or door not in tool.doors:
        return Answer(f"Unknown tool: {tool_name}", None)
    return await tool.handler(ctx, tool_input)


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

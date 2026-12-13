"""The tools Pete calls, and the registry both doors read.

Each tool is one `Tool`: its name, description and input schema, the async
handler that answers it, and the doors that offer it. Pete's chat loop runs
them in process (`tool_schemas("pete")`, `execute_tool`); the MCP server will
serve the same registry to outside assistants (docs/pete.md, *Pete's tools*), so a tool
added here is defined once for both and answers with the same figures.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from beats.coach.repos import CoachRepos, build_repos, fmt_contract_goal, fmt_hours, fmt_minutes
from beats.domain.intelligence import IntelligenceService
from beats.domain.utils import local_date, local_dt

UTC_TZ = ZoneInfo("UTC")

Door = Literal["pete", "mcp"]
"""Who may call a tool: Pete in the chat loop, or an outside assistant through
the MCP server (docs/pete.md, *Pete's tools*: one set of tools, two doors)."""

BOTH: frozenset[Door] = frozenset({"pete", "mcp"})

Handler = Callable[["_ToolContext", dict], Awaitable[str]]


@dataclass(frozen=True)
class Tool:
    """One tool, defined once: what the model is told, what runs, and which
    doors offer it. Every tool here reads and never writes."""

    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Handler
    doors: frozenset[Door] = BOTH

    def schema(self) -> dict[str, Any]:
        """The Anthropic tool definition the chat loop sends."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


class _ToolContext:
    """Shared state for a single tool execution round."""

    def __init__(self, repos: CoachRepos, projects: list, tz: ZoneInfo) -> None:
        self.repos = repos
        self.projects = projects
        self.tz = tz
        self.project_map = {p.id: p.name for p in projects}

    def _build_intel(self):
        # With the contract reader, as the Inbox's service is built: the
        # pacing and stale-project cards get_patterns returns quote a
        # governed week's adjusted expectation, not the nominal term.
        return IntelligenceService(
            beat_repo=self.repos.beat,
            project_repo=self.repos.project,
            contracts=self.repos.contracts,
        )


async def _handle_get_projects(ctx: _ToolContext, tool_input: dict) -> str:
    include_archived = tool_input.get("include_archived", False)
    filtered = ctx.projects if include_archived else [p for p in ctx.projects if not p.archived]
    # This week in the request timezone, as the goal line and the day
    # context's contract week are, so the three name the same term.
    today = datetime.now(ctx.tz).date()
    monday = today - timedelta(days=today.weekday())
    lines = []
    for p in filtered:
        term = p.goal_term(monday)
        if term is not None:
            # A governing term of 0 hours is no goal, and hides the personal one.
            # The hours to the hundredth, as the page's term reads (`fmt_hours`).
            hours, _ = p.effective_goal(monday)
            goal = f" (goal: {fmt_hours(hours)}h/wk, {fmt_contract_goal(term)})" if hours else ""
        elif p.weekly_goal:
            goal = f" (goal: {p.weekly_goal}h/wk {p.goal_type})"
        else:
            goal = ""
        status = " [archived]" if p.archived else ""
        lines.append(f"- {p.name}{goal}{status}")
    return "\n".join(lines) if lines else "No projects found."


GET_PROJECTS = Tool(
    name="get_projects",
    description="List the user's projects with weekly goals and status.",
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
    handler=_handle_get_projects,
)


async def _handle_get_beats(ctx: _ToolContext, tool_input: dict) -> str:
    # The user's days, as the day context's: a session belongs to the local
    # date it started on and is listed at its local time, so the dates the
    # coach is asked about and the ones it answers with are the user's.
    today = datetime.now(ctx.tz).date()
    start_str = tool_input.get("start_date")
    end_str = tool_input.get("end_date")
    start_d = date.fromisoformat(start_str) if start_str else today - timedelta(days=7)
    end_d = date.fromisoformat(end_str) if end_str else today

    beats = await ctx.repos.beat.list_all_completed()
    filtered = [b for b in beats if start_d <= local_date(b.start, ctx.tz) <= end_d]

    proj_filter = tool_input.get("project_name", "").lower()
    if proj_filter:
        filtered = [
            b for b in filtered if ctx.project_map.get(b.project_id, "").lower() == proj_filter
        ]

    filtered.sort(key=lambda b: b.start)
    lines = []
    for b in filtered[:50]:
        name = ctx.project_map.get(b.project_id, "?")
        dur = fmt_minutes(b.duration.total_seconds() / 60)
        note = f" — {b.note}" if b.note else ""
        start = local_dt(b.start, ctx.tz)
        lines.append(f"{start.date().isoformat()} {start.strftime('%H:%M')} | {name} | {dur}{note}")

    total_h = sum(b.duration.total_seconds() / 3600 for b in filtered)
    summary = f"\n{len(filtered)} sessions, {total_h:.1f}h total."
    return ("\n".join(lines) + summary) if lines else "No sessions found."


GET_BEATS = Tool(
    name="get_beats",
    description="Get work sessions (beats) for a date range. "
    "Returns project name, start/end times, duration, notes, tags.",
    input_schema={
        "type": "object",
        "properties": {
            "start_date": {
                "type": "string",
                "description": "ISO date (YYYY-MM-DD). Defaults to 7 days ago.",
            },
            "end_date": {
                "type": "string",
                "description": "ISO date (YYYY-MM-DD). Defaults to today.",
            },
            "project_name": {
                "type": "string",
                "description": "Filter by project name (case-insensitive).",
            },
        },
        "required": [],
    },
    handler=_handle_get_beats,
)


async def _handle_get_productivity_score(ctx: _ToolContext, _tool_input: dict) -> str:
    intel = ctx._build_intel()
    try:
        score = await intel.compute_productivity_score(tz=ctx.tz)
        c = score["components"]
        return (
            f"Score: {score['score']}/100\n"
            f"  Consistency: {c['consistency']}\n"
            f"  Goals: {c['goals']}\n"
            f"  Quality: {c['quality']}"
        )
    except Exception as exc:  # noqa: BLE001
        return f"Could not compute score: {exc}"


GET_PRODUCTIVITY_SCORE = Tool(
    name="get_productivity_score",
    description="Get the current productivity score (0–100) with component breakdown: "
    "consistency, goal progress, session quality.",
    input_schema={
        "type": "object",
        "properties": {},
        "required": [],
    },
    handler=_handle_get_productivity_score,
)


async def _handle_get_patterns(ctx: _ToolContext, _tool_input: dict) -> str:
    intel = ctx._build_intel()
    try:
        patterns = await intel.detect_patterns(tz=ctx.tz)
        if not patterns:
            return "No patterns detected yet."
        lines = []
        for p in patterns[:10]:
            lines.append(f"**{p.title}** ({p.type})\n  {p.body}")
        return "\n\n".join(lines)
    except Exception as exc:  # noqa: BLE001
        return f"Pattern detection failed: {exc}"


GET_PATTERNS = Tool(
    name="get_patterns",
    description="Get detected productivity patterns: day patterns, peak hours, "
    "stale projects, session trends.",
    input_schema={
        "type": "object",
        "properties": {},
        "required": [],
    },
    handler=_handle_get_patterns,
)


async def _handle_search_beats(ctx: _ToolContext, tool_input: dict) -> str:
    query = tool_input.get("query", "").lower()
    if not query:
        return "No search query provided."
    beats = await ctx.repos.beat.list_all_completed()
    matched = [
        b
        for b in beats
        if (b.note and query in b.note.lower()) or any(query in t.lower() for t in (b.tags or []))
    ]
    matched.sort(key=lambda b: b.start, reverse=True)
    lines = []
    for b in matched[:20]:
        name = ctx.project_map.get(b.project_id, "?")
        dur = fmt_minutes(b.duration.total_seconds() / 60)
        note = f" — {b.note}" if b.note else ""
        lines.append(f"{local_date(b.start, ctx.tz).isoformat()} | {name} | {dur}{note}")
    return "\n".join(lines) if lines else f"No sessions matching '{query}'."


SEARCH_BEATS = Tool(
    name="search_beats",
    description="Search sessions by note text or tags.",
    input_schema={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Text to search in notes and tags.",
            },
        },
        "required": ["query"],
    },
    handler=_handle_search_beats,
)


TOOLS: tuple[Tool, ...] = (
    GET_PROJECTS,
    GET_BEATS,
    GET_PRODUCTIVITY_SCORE,
    GET_PATTERNS,
    SEARCH_BEATS,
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


async def execute_tool(
    user_id: str,
    tool_name: str,
    tool_input: dict,
    *,
    repos: CoachRepos | None = None,
    projects: list | None = None,
    tz: ZoneInfo = UTC_TZ,
    door: Door = "pete",
) -> str:
    """Execute a tool and return the result as a string for the LLM.

    ``tz`` is the request's timezone, and every tool reads the user's days
    and weeks in it: `get_projects`' week, the dates `get_beats` takes and
    prints, and the score's and the patterns' weeks and days.

    A tool the door does not offer answers as an unknown one, so neither
    door can reach a tool by naming it."""
    if repos is None:
        repos = await build_repos(user_id)
    if projects is None:
        projects = await repos.project.list()
    ctx = _ToolContext(repos, projects, tz)

    tool = _BY_NAME.get(tool_name)
    if tool is None or door not in tool.doors:
        return f"Unknown tool: {tool_name}"
    return await tool.handler(ctx, tool_input)

"""The tools Pete calls, and the registry both doors read.

Each tool is one `Tool`: its name, description and input schema, the async
handler that answers it, and the doors that offer it. Pete's chat loop runs
them in process (`tool_schemas("pete")`, `execute_tool`); the MCP server
serves the same registry to outside assistants (docs/mcp.md), so a tool added
here is defined once for both and answers with the same figures.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

from beats.brand import ASSISTANT_NAME
from beats.coach.contract_section import contract_section
from beats.coach.nudges import gather_nudges
from beats.coach.repos import (
    CoachRepos,
    NudgeRepos,
    build_repos,
    fmt_contract_goal,
    fmt_hours,
    fmt_minutes,
)
from beats.domain.contracts import round_hours
from beats.domain.intelligence import IntelligenceService
from beats.domain.models import Beat, GoalType, LedgerWeek, Project, ProjectKind
from beats.domain.utils import local_date, local_dt, normalize_tz

logger = logging.getLogger(__name__)

UTC_TZ = ZoneInfo("UTC")

Door = Literal["pete", "mcp"]
"""Who may call a tool: Pete in the chat loop, or an outside assistant through
the MCP server (docs/pete.md, *Pete's tools*: one set of tools, two doors)."""

BOTH: frozenset[Door] = frozenset({"pete", "mcp"})


class ToolInputError(Exception):
    """An argument a tool cannot read, such as a date that is not
    YYYY-MM-DD. Its message is written for the model and repeats only what
    the model sent, so both doors may show it; any other exception's text
    stays in the log (docs/mcp.md, *The server*)."""


def _parse_date(tool_input: dict, key: str) -> date | None:
    """An optional ISO date argument, or a ToolInputError naming it."""
    value = tool_input.get(key)
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except TypeError, ValueError:
        raise ToolInputError(f"{key} must be a date as YYYY-MM-DD, not {value!r}") from None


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

    def __init__(self, repos: CoachRepos, projects: list, tz: ZoneInfo, now: datetime) -> None:
        self.repos = repos
        self.projects = projects
        self.tz = tz
        self.now = now
        self.project_map = {p.id: p.name for p in projects}

    @property
    def today(self) -> date:
        return self.now.astimezone(self.tz).date()

    def active_projects(self, name: str = "") -> list[Project]:
        """The projects not archived, or only the one with this name
        (case-insensitive) when one is given."""
        wanted = name.lower()
        return [
            p
            for p in self.projects
            if p.id and not p.archived and (not wanted or p.name.lower() == wanted)
        ]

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


BEATS_LISTED = 50
"""Sessions `get_beats` lists in one answer; the total counts them all."""

SEARCH_LISTED = 20
"""Matches `search_beats` lists, newest first."""


def _extras(beat: Beat) -> str:
    """A session's note and tags, as `get_beats` and `search_beats` print them."""
    tags = f" [{', '.join(beat.tags)}]" if beat.tags else ""
    note = f" — {beat.note}" if beat.note else ""
    return tags + note


async def _handle_get_beats(ctx: _ToolContext, tool_input: dict) -> str:
    # The user's days, as the day context's: a session belongs to the local
    # date it started on and is listed at its local time, so the dates the
    # coach is asked about and the ones it answers with are the user's.
    today = datetime.now(ctx.tz).date()
    start_d = _parse_date(tool_input, "start_date") or today - timedelta(days=7)
    end_d = _parse_date(tool_input, "end_date") or today

    beats = await ctx.repos.beat.list_all_completed()
    filtered = [b for b in beats if start_d <= local_date(b.start, ctx.tz) <= end_d]

    proj_filter = tool_input.get("project_name", "").lower()
    if proj_filter:
        filtered = [
            b for b in filtered if ctx.project_map.get(b.project_id, "").lower() == proj_filter
        ]

    filtered.sort(key=lambda b: b.start)
    lines = []
    for b in filtered[:BEATS_LISTED]:
        name = ctx.project_map.get(b.project_id, "?")
        dur = fmt_minutes(b.duration.total_seconds() / 60)
        start = local_dt(b.start, ctx.tz)
        lines.append(
            f"{start.date().isoformat()} {start.strftime('%H:%M')} | {name} | {dur}{_extras(b)}"
        )

    total_h = sum(b.duration.total_seconds() / 3600 for b in filtered)
    summary = f"\n{len(filtered)} sessions, {total_h:.1f}h total."
    if len(filtered) > BEATS_LISTED:
        # Said, so a question about a busy month is not answered from its
        # first week as though that were all of it.
        last = local_date(filtered[BEATS_LISTED - 1].start, ctx.tz).isoformat()
        summary += (
            f" Listed: the first {BEATS_LISTED}, through {last}; "
            "ask from the day after for the rest."
        )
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
    except Exception:
        # The exception's text is for the log, not for a model on either door.
        logger.exception("get_productivity_score failed")
        return "Could not compute the score just now."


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
    except Exception:
        logger.exception("get_patterns failed")
        return "Could not detect patterns just now."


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
    for b in matched[:SEARCH_LISTED]:
        name = ctx.project_map.get(b.project_id, "?")
        dur = fmt_minutes(b.duration.total_seconds() / 60)
        lines.append(f"{local_date(b.start, ctx.tz).isoformat()} | {name} | {dur}{_extras(b)}")
    if not lines:
        return f"No sessions matching '{query}'."
    if len(matched) > SEARCH_LISTED:
        lines.append(f"\n{len(matched)} sessions match; listed: the newest {SEARCH_LISTED}.")
    return "\n".join(lines)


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


def _week_line(name: str, week: LedgerWeek) -> str | None:
    """One project's week as the page sets it: the hours against the goal
    the page uses (on a day job the contract's expectation after holidays
    and days off, else the goal resolved for the Monday), or the hours alone.
    None for a week with neither hours nor a goal."""
    if week.contract_expected is not None:
        goal, goal_type, origin = (
            week.contract_expected,
            GoalType.TARGET,
            "expected by the contract",
        )
    else:
        goal, goal_type, origin = week.effective_goal, week.effective_goal_type, "goal"
    worked = fmt_minutes(week.worked * 60)
    if not goal or goal <= 0:
        return f"- {name}: {worked}, no goal" if round_hours(week.worked) > 0 else None
    if goal_type is GoalType.CAP:
        return f"- {name}: {worked} of a {fmt_hours(goal)}h cap"
    left = round_hours(goal - week.worked)
    rest = f"{fmt_minutes(left * 60)} left" if left > 0 else "met"
    return f"- {name}: {worked} of {fmt_hours(goal)}h {origin}, {rest}"


async def _handle_get_week(ctx: _ToolContext, tool_input: dict) -> str:
    # The project page's figures: the ledger's current week for every
    # project, then each day job's contract week as the day context writes
    # it. A project whose read fails is left out, logged, as the nudges do.
    projects = ctx.active_projects(tool_input.get("project_name", ""))
    if not projects:
        return "No projects found."
    today = ctx.today
    monday = today - timedelta(days=today.weekday())
    lines = [f"Week of {monday.isoformat()} (Monday to Sunday), as of {today.isoformat()}:"]
    for project in projects:
        try:
            ledger = await ctx.repos.contracts.ledger(project.id or "", 1, ctx.tz)
        except Exception:
            logger.warning("get_week: ledger unreadable for %s", project.id, exc_info=True)
            continue
        line = _week_line(project.name, ledger.weeks[0]) if ledger.weeks else None
        if line:
            lines.append(line)
    if len(lines) == 1:
        lines.append("No hours and no goals this week.")

    day_jobs = [p for p in projects if p.kind is ProjectKind.DAY_JOB and p.contract is not None]
    if day_jobs:
        try:
            weeks = await ctx.repos.contracts.current_weeks(day_jobs, ctx.tz, today)
            section = contract_section(day_jobs, weeks, today)
            if section:
                lines += ["", *section]
        except Exception:
            logger.warning("get_week: contract weeks unreadable", exc_info=True)
    return "\n".join(lines)


GET_WEEK = Tool(
    name="get_week",
    description="This week (Monday to Sunday) for each active project: the hours worked "
    "so far, a running timer included, against the week's goal; on a day job, against "
    "what the contract expects after holidays and days off, with the overtime balance "
    "and where it would stand by Sunday.",
    input_schema={
        "type": "object",
        "properties": {
            "project_name": {
                "type": "string",
                "description": "Only this project (case-insensitive).",
            },
        },
        "required": [],
    },
    handler=_handle_get_week,
)


async def _handle_get_today(ctx: _ToolContext, _tool_input: dict) -> str:
    # Today's sessions by the local day each started on, as the ledger
    # buckets them, and the open beat. A running timer counts in today's
    # totals up to now when it started today; one that started yesterday is
    # yesterday's, as on the project page. A timer on a project the person
    # no longer sees is not reported, as the late-timer nudge does.
    today = ctx.today
    beats = [
        b for b in await ctx.repos.beat.list_all_completed() if local_date(b.start, ctx.tz) == today
    ]
    beats.sort(key=lambda b: b.start)
    active = await ctx.repos.timer.get_active()
    if active is not None and active.project_id not in ctx.project_map:
        active = None

    clock = ctx.now.astimezone(ctx.tz).strftime("%H:%M")
    lines = [f"Today, {today.strftime('%A')} {today.isoformat()}, at {clock}:"]
    totals: dict[str, float] = {}
    if active is not None:
        name = ctx.project_map[active.project_id]
        start = local_dt(active.start, ctx.tz)
        running = (ctx.now - normalize_tz(active.start)).total_seconds() / 60
        started = (
            start.strftime("%H:%M") if start.date() == today else start.strftime("%Y-%m-%d %H:%M")
        )
        lines.append(f"Timer running: {name}, since {started} ({fmt_minutes(running)} so far)")
        if start.date() == today:
            totals[name] = running
    else:
        lines.append("No timer running.")

    if beats:
        lines.append("Sessions:")
        for b in beats:
            name = ctx.project_map.get(b.project_id, "?")
            minutes = b.duration.total_seconds() / 60
            totals[name] = totals.get(name, 0.0) + minutes
            note = f" — {b.note}" if b.note else ""
            at = local_dt(b.start, ctx.tz).strftime("%H:%M")
            lines.append(f"- {at} {name}, {fmt_minutes(minutes)}{note}")
    else:
        lines.append("No finished sessions today.")

    if totals:
        per_project = "; ".join(f"{n} {fmt_minutes(m)}" for n, m in totals.items())
        lines.append(f"Totals: {per_project}. In all {fmt_minutes(sum(totals.values()))}.")
    return "\n".join(lines)


GET_TODAY = Tool(
    name="get_today",
    description="Today so far: the running timer if there is one (its project, when it "
    "started, how long it has run), today's finished sessions, and the hours per "
    "project and in all, the running timer up to now.",
    input_schema={
        "type": "object",
        "properties": {},
        "required": [],
    },
    handler=_handle_get_today,
)


async def _handle_get_nudges(ctx: _ToolContext, _tool_input: dict) -> str:
    # The same rules and the same words the devices raise as notifications
    # (coach/nudges.py), read now.
    repos = NudgeRepos(
        project=ctx.repos.project, contracts=ctx.repos.contracts, timer=ctx.repos.timer
    )
    nudges = await gather_nudges(repos, ctx.tz, ctx.now)
    if not nudges:
        return "Nothing to raise right now."
    return "\n".join(f"- [{n.kind}] {n.title}: {n.body}" for n in nudges)


GET_NUDGES = Tool(
    name="get_nudges",
    description=f"What {ASSISTANT_NAME} would raise unasked right now, by fixed rules over "
    "this week's figures: a weekly goal slipping or met, a day job's balance far over or "
    "owed by Sunday, a timer still running late at night. The same nudges the person's "
    "devices show as notifications, in the words they show.",
    input_schema={
        "type": "object",
        "properties": {},
        "required": [],
    },
    handler=_handle_get_nudges,
)


TOOLS: tuple[Tool, ...] = (
    GET_PROJECTS,
    GET_BEATS,
    GET_PRODUCTIVITY_SCORE,
    GET_PATTERNS,
    SEARCH_BEATS,
    GET_WEEK,
    GET_TODAY,
    GET_NUDGES,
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
    now: datetime | None = None,
) -> str:
    """Execute a tool and return the result as a string for the LLM.

    ``tz`` is the request's timezone, and every tool reads the user's days
    and weeks in it: `get_projects`' week, the dates `get_beats` takes and
    prints, and the score's and the patterns' weeks and days. ``now`` is
    the instant `get_week`, `get_today` and `get_nudges` read as today,
    the clock's unless given.

    A tool the door does not offer answers as an unknown one, so neither
    door can reach a tool by naming it."""
    if repos is None:
        repos = await build_repos(user_id)
    if projects is None:
        projects = await repos.project.list()
    ctx = _ToolContext(repos, projects, tz, now or datetime.now(UTC))

    tool = _BY_NAME.get(tool_name)
    if tool is None or door not in tool.doors:
        return f"Unknown tool: {tool_name}"
    return await tool.handler(ctx, tool_input)

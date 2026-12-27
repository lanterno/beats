"""What every tool is made of: its definition, its answer, the context it
runs in, its arguments, and how it prints text somebody wrote.

An answer is built once and given twice: as the text Pete's chat loop sends
the model, and as the figures an outside assistant computes with
(docs/mcp.md, *Two forms of one answer*). Some assistants show their model
the figures and not the text, so each must say everything on its own.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from functools import cached_property
from typing import TYPE_CHECKING, Any, Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from beats.coach.repos import CoachRepos, fmt_hours
from beats.coach.views import View
from beats.domain.intelligence.focus import EARLIEST_SCORABLE_DAY
from beats.domain.models import READ, Project, Scope
from beats.domain.ports import BillingReader
from beats.domain.utils import UNSEEN, local_dt

if TYPE_CHECKING:
    from beats.coach.timesheets import Listed
    from beats.coach.writes.base import AssistantWriter

Door = Literal["pete", "mcp"]
"""Who may call a tool: Pete in the chat loop, or an outside assistant through
the MCP server (docs/pete.md, *Pete's tools*: one set of tools, two doors)."""

BOTH: frozenset[Door] = frozenset({"pete", "mcp"})

ASSISTANTS: frozenset[Door] = frozenset({"mcp"})
"""The door of the tools Pete does not have. He changes nothing: he answers
inside the app, where the person has the timer in front of them. He is never
sent a client, a rate, a budget or an amount (PRIVACY.md), and he runs in no
directory to find the project of."""

BillingSource = Callable[[], Awaitable[BillingReader]]
"""Builds the caller's reader of billing. Called by the tools that read it and
by no other, since a limited token's takes queries to build."""


class ToolRefused(Exception):
    """What a tool was asked to change and did not, or not all of it, in a
    sentence written for the model; the MCP server answers with it as an
    error. Of a project a limited assistant was not given, it says only that
    there is one."""


class ToolInputError(Exception):
    """An argument a tool cannot read, such as a date that is not
    YYYY-MM-DD. Its message is written for the model and repeats only what
    the model sent, or the ids of the projects that answer to it, so both
    doors may show it; any other exception's text stays in the log
    (docs/mcp.md, *The server*)."""


EVERY_PROJECT = "every project"
GIVEN_PROJECTS = "only the projects this assistant was given"

PARTIAL = (
    "This covers only the projects this assistant was given, which may not be all of the "
    "person's work."
)
"""The first line of whatever a tool reads to an assistant limited to some projects."""


class Reading(BaseModel):
    """What every tool's figures say first: whose clock they are read on, and
    whether they are of all the person's work."""

    timezone: str = Field(description="The person's, which every date and time here is in.")
    today: date = Field(description="Today's date there.")
    covers: Literal["every project", "only the projects this assistant was given"] = Field(
        description="When it is only the projects given, every figure, total and empty list "
        "here is of those alone, and there may be other work that is not shown."
    )

    @property
    def on_given(self) -> str:
        """After "no timer running" and its like, which would otherwise say
        something of the projects that are not covered."""
        return "" if self.covers == EVERY_PROJECT else " on the projects this assistant was given"


@dataclass(frozen=True, slots=True)
class ToOpen:
    """A page only the person can act on. `words` say what it is for, and
    `about` is what a client that showed it comes back with."""

    url: str
    words: str
    about: str


@dataclass(frozen=True, slots=True)
class Answer:
    """One answer in its two forms. `data` is None when the tool has no
    figures to give, because it could not work them out. With `to_open`, a
    client that can open a page for the person is asked to, before it is
    answered (`api/mcp_server.py`); the text gives the link to every other.
    `links` are resources to read on from the answer, for a client that can:
    neither the text nor the figures leave anything to them."""

    text: str
    data: Reading | None
    to_open: ToOpen | None = None
    links: tuple[Listed, ...] = ()


Handler = Callable[["ToolContext", dict], Awaitable[Answer]]


@dataclass(frozen=True)
class Tool:
    """One tool, defined once: what the model is told, what runs, what comes
    back, and who is offered it."""

    name: str
    title: str
    """What a client calls it on screen."""
    description: str
    input_schema: dict[str, Any]
    output: type[Reading]
    handler: Handler
    scope: Scope
    """What a token must be allowed for this to be offered to its assistant:
    `read`, or the kind of change it makes. Asked of every tool, so that one
    that changes something cannot pass for a read by leaving it out."""
    by_project: bool
    """Whether every figure it gives is of one project or a sum of such. False
    for one worked out over all the person's work at once, such as the score:
    a token limited to some projects is not offered it, since over those alone
    the figure would be another one under the same name. Asked of every tool,
    so there is no default."""
    doors: frozenset[Door] = BOTH
    view: View | None = None
    """What a client outside the app may draw its figures with."""

    @property
    def reads(self) -> bool:
        """Whether it only reads."""
        return self.scope == READ

    async def answer(self, ctx: ToolContext, tool_input: dict) -> Answer:
        """What the handler answers, saying first that it is partial when it
        is. Every caller comes through here, so no handler has to say it. A
        change is not partial: it was made or it was not."""
        answer = await self.handler(ctx, tool_input)
        if not (ctx.repos.limited and self.reads):
            return answer
        return replace(answer, text=f"{PARTIAL}\n\n{answer.text}")

    def schema(self) -> dict[str, Any]:
        """The Anthropic tool definition the chat loop sends."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }

    @cached_property
    def output_schema(self) -> dict[str, Any]:
        """The JSON Schema every answer's `data` validates against."""
        return self.output.model_json_schema(mode="serialization")


class ToolContext:
    """Shared state for a single tool execution round. The projects carry
    their names as a tool prints them (`one_line`), or with `as_written` as
    they are, for the public API, whose answers no model reads."""

    def __init__(
        self,
        repos: CoachRepos,
        projects: list[Project],
        tz: ZoneInfo,
        now: datetime,
        writer: AssistantWriter | None = None,
        billing: BillingSource | None = None,
        *,
        as_written: bool = False,
    ) -> None:
        self.repos = repos
        self._as_written = as_written
        self.projects = self._named(projects)
        self.tz = tz
        self.now = now.astimezone(UTC)
        self._every_project: list[Project] | None = None
        self._writer = writer
        self._billing = billing

    def _named(self, projects: list[Project]) -> list[Project]:
        return projects if self._as_written else [printable(p) for p in projects]

    @property
    def writer(self) -> AssistantWriter:
        """What this caller may change things through. Only an assistant whose
        token may write is given one, so there is none for Pete or a reader."""
        if self._writer is None:
            raise RuntimeError("a tool that changes something ran for a caller that may not")
        return self._writer

    async def billing(self) -> BillingReader:
        """The person's billing, over the caller's projects. Only an outside
        assistant is given one: it is no field of `CoachRepos`, so nothing of
        Pete's can read it."""
        if self._billing is None:
            raise RuntimeError("a tool that reads billing ran for a caller that may not")
        return await self._billing()

    @property
    def today(self) -> date:
        return self.now.astimezone(self.tz).date()

    @property
    def monday(self) -> date:
        return self.today - timedelta(days=self.today.weekday())

    @property
    def clock(self) -> dict[str, Any]:
        """The fields every `Reading` starts with."""
        covers = GIVEN_PROJECTS if self.repos.limited else EVERY_PROJECT
        return {"timezone": str(self.tz), "today": self.today, "covers": covers}

    def local(self, instant: datetime) -> datetime:
        """An instant on the person's clock, to the second, with its offset."""
        return local_dt(instant, self.tz).replace(microsecond=0)

    async def every_project(self) -> list[Project]:
        """The person's projects, the archived ones after the rest: a session
        keeps its project's name once the project is archived."""
        if self._every_project is None:
            known = {p.id for p in self.projects}
            archived = await self.repos.project.list(archived=True)
            self._every_project = self.projects + self._named(
                [p for p in archived if p.id not in known]
            )
        return self._every_project


def named(projects: list[Project], wanted: str) -> list[Project]:
    """The projects `wanted` names, by name whatever the case or by id."""
    wanted = wanted.lower()
    return [p for p in projects if p.name.lower() == wanted or p.id == wanted]


# ── Arguments ────────────────────────────────────────────────────────


PROJECT_NAME = {
    "type": "string",
    "description": "Only this project: its name (case-insensitive) or its id.",
}


def text_argument(tool_input: dict, key: str) -> str:
    """An optional text argument on one line, empty when it was left out."""
    value = tool_input.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ToolInputError(f"{key} must be text")
    return " ".join(value.split())


def date_argument(tool_input: dict, key: str) -> date | None:
    """An optional ISO date argument, or a ToolInputError naming it."""
    value = tool_input.get(key)
    if not value:
        return None
    try:
        day = date.fromisoformat(value)
    except TypeError, ValueError:
        raise ToolInputError(f"{key} must be a date as YYYY-MM-DD, not {value!r}") from None
    if day.year == date.max.year:
        # Its last day has no day after it to end at.
        raise ToolInputError(f"{key} is too far ahead: {value!r}")
    return day


def day_argument(tool_input: dict, key: str) -> date | None:
    """`date_argument` for a day whose week or peak hours are read from the
    days before it, which the first month `date` can hold has too few of."""
    day = date_argument(tool_input, key)
    if day is not None and day < EARLIEST_SCORABLE_DAY:
        raise ToolInputError(f"{key} is too far back: {tool_input[key]!r}")
    return day


def whole_argument(tool_input: dict, key: str, *, least: int, most: int) -> int | None:
    """An optional whole number from `least` through `most`. One outside them
    is refused: an answer cut to the limit would pass for the whole."""
    value = tool_input.get(key)
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int) or isinstance(value, bool) or not least <= value <= most:
        raise ToolInputError(f"{key} must be a whole number from {least} to {most}, not {value!r}")
    return value


EARLIEST_YEAR, LATEST_YEAR = 1970, 2100


def year_schema(description: str) -> dict[str, Any]:
    return {
        "type": "integer",
        "minimum": EARLIEST_YEAR,
        "maximum": LATEST_YEAR,
        "description": f"{description} Default this year.",
    }


def year_argument(ctx: ToolContext, tool_input: dict) -> int:
    """The calendar year asked about, this one when none is."""
    year = whole_argument(tool_input, "year", least=EARLIEST_YEAR, most=LATEST_YEAR)
    return ctx.today.year if year is None else year


def no_project_called(ctx: ToolContext, wanted: str, kind: str = "project") -> ToolInputError:
    """The same for a name nobody has and for one a limited assistant was not
    given: it does not say that there is such a project."""
    given = " this assistant was given" if ctx.repos.limited else ""
    return ToolInputError(f"No {kind}{given} is called {wanted!r}; get_projects lists them")


async def projects_called(ctx: ToolContext, wanted: str) -> list[Project]:
    """The projects `wanted` names, an archived one only when no active
    project has that name, or a ToolInputError when nothing does."""
    found = named(ctx.projects, wanted) or named(await ctx.every_project(), wanted)
    if not found:
        raise no_project_called(ctx, wanted)
    return found


async def project_argument(ctx: ToolContext, tool_input: dict) -> Project:
    """The one project a tool is asked about. Two of one name are told apart
    by id, which the refusal gives, rather than by guessing."""
    wanted = text_argument(tool_input, "project_name")
    if not wanted:
        raise ToolInputError("project_name is required")
    found = await projects_called(ctx, wanted)
    if len(found) > 1:
        ids = ", ".join(p.id or "" for p in found)
        raise ToolInputError(f"{len(found)} projects are called {wanted!r}; give one id: {ids}")
    return found[0]


# ── Figures and text ─────────────────────────────────────────────────


def whole_minutes(minutes: float) -> int:
    """A minute count rounded as `fmt_minutes` prints it."""
    return int(minutes + 0.5)


def page_hours(hours: float) -> float:
    """Weekly hours at the hundredth the project page prints (`fmt_hours`)."""
    return float(fmt_hours(hours))


NAME_LENGTH = 200
NOTE_LENGTH = 500
"""What one note adds to an answer, so that fifty of them still fit in one an
assistant will take. A note may be 2,000 characters, an imported one longer."""


def one_line(text: str, limit: int = NAME_LENGTH) -> str:
    """Text somebody wrote, as a tool prints it: without what the person could
    not see in it (`UNSEEN`), every line break and run of whitespace a single
    space, so it cannot pass for a line of the tool's own, and cut, saying so,
    at `limit`."""
    line = " ".join(UNSEEN.sub("", text).split())
    if len(line) <= limit:
        return line
    return f"{line[:limit].rstrip()}… [cut, {len(line)} characters in all]"


ENTERED_BY_ORGANISATION = " (entered by your organisation)"
"""Beside a session somebody in the person's organisation entered for them."""


def quoted(text: str) -> str:
    """One line of text in quotation marks, with any of its own escaped."""
    return json.dumps(text, ensure_ascii=False)


def printable(project: Project) -> Project:
    """The project with its name on one line (`one_line`)."""
    name = one_line(project.name)
    return project if name == project.name else project.model_copy(update={"name": name})

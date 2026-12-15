"""Sessions: a range of days, a search, and today with the running timer.

The two lists are read a page at a time (`PagedBeatReader`): the database
picks the sessions and adds up the whole, so a question about one week never
reads the years before it.
"""

from __future__ import annotations

import base64
import hashlib
import re
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from beats.coach.reads.base import (
    ENTERED_BY_ORGANISATION,
    NOTE_LENGTH,
    PROJECT_NAME,
    READ,
    Answer,
    Reading,
    Tool,
    ToolContext,
    ToolInputError,
    date_argument,
    one_line,
    projects_called,
    quoted,
    text_argument,
    whole_minutes,
)
from beats.coach.repos import fmt_minutes
from beats.domain.billing import utc_range
from beats.domain.models import Beat
from beats.domain.ports import BeatPosition, BeatSearch
from beats.domain.utils import local_date, normalize_tz

BEATS_LISTED = 50
"""Sessions `get_beats` lists in one answer; the total counts them all."""

SEARCH_LISTED = 20
"""Matches `search_beats` lists in one answer, newest first."""

TAGS_LISTED = 20
QUERY_LENGTH = 200


class Session(BaseModel):
    """One finished session."""

    project_id: str
    project_name: str | None = Field(description="Null on a project the person can no longer open.")
    start: datetime
    end: datetime
    duration_minutes: int
    note: str | None
    tags: list[str]
    tags_left_out: int = Field(description="Tags past the ones listed, 0 when all are.")
    entered_by_organisation: bool = Field(
        description="Someone in the person's organisation entered this session and its "
        "note for them."
    )

    @classmethod
    def of(cls, ctx: ToolContext, beat: Beat, names: Mapping[str | None, str]) -> Session:
        return cls(
            project_id=beat.project_id,
            project_name=names.get(beat.project_id),
            start=ctx.local(beat.start),
            end=ctx.local(beat.end or ctx.now),
            duration_minutes=whole_minutes(_minutes(beat)),
            note=one_line(beat.note or "", NOTE_LENGTH) or None,
            tags=[one_line(tag) for tag in beat.tags[:TAGS_LISTED]],
            tags_left_out=max(0, len(beat.tags) - TAGS_LISTED),
            entered_by_organisation=beat.entered_by is not None,
        )

    @property
    def name(self) -> str:
        return self.project_name or "?"

    @property
    def extras(self) -> str:
        """Its tags, its note in quotation marks and who entered it, as every
        list prints them."""
        more = f", … {self.tags_left_out} more" if self.tags_left_out else ""
        tags = f" [{', '.join(self.tags)}{more}]" if self.tags else ""
        note = f" — {quoted(self.note)}" if self.note else ""
        entered = ENTERED_BY_ORGANISATION if self.entered_by_organisation else ""
        return tags + note + entered


def _minutes(beat: Beat) -> float:
    return beat.duration.total_seconds() / 60


# ── Pages ────────────────────────────────────────────────────────────

CURSOR = {
    "type": "string",
    "description": "The next_cursor of the previous answer, with the same other "
    "arguments, for the sessions after it.",
}

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MILLISECOND = timedelta(milliseconds=1)
_CURSOR = re.compile(r"(-?\d{1,15})\.([0-9a-f]{24})\.([0-9a-f]{8})")


def _fingerprint(search: BeatSearch) -> str:
    return hashlib.sha256(repr(search).encode()).hexdigest()[:8]


def _cursor_after(last: Beat, search: BeatSearch) -> str:
    """Where the page ended, and which list it was a page of."""
    started = (normalize_tz(last.start) - _EPOCH) // _MILLISECOND
    raw = f"{started}.{last.id}.{_fingerprint(search)}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _position(cursor: str, search: BeatSearch) -> BeatPosition | None:
    """The position a cursor names, None for no cursor. Refused when it is not
    one of ours, or is of another list: its place would mean nothing in this
    one, and the answer would look whole while it was not."""
    if not cursor:
        return None
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
    except ValueError:
        raw = ""
    parts = _CURSOR.fullmatch(raw)
    if parts is None:
        raise ToolInputError(
            "cursor could not be read: send the next_cursor of the last answer as it was given"
        )
    if parts[3] != _fingerprint(search):
        raise ToolInputError(
            "cursor is from a list with other arguments: send the ones it came with, "
            "or leave it out to start again"
        )
    try:
        return BeatPosition(_EPOCH + int(parts[1]) * _MILLISECOND, parts[2])
    except OverflowError:
        raise ToolInputError("cursor could not be read: its date is out of range") from None


async def _names(ctx: ToolContext, beats: Iterable[Beat]) -> dict[str | None, str]:
    """The names these sessions need, by project id. The archived projects
    are read only when one of the sessions is on none of the others."""
    names = {p.id: p.name for p in ctx.projects}
    if all(beat.project_id in names for beat in beats):
        return names
    return {p.id: p.name for p in await ctx.every_project()}


# ── get_beats ────────────────────────────────────────────────────────


class Sessions(Reading):
    """The sessions that started from start_date through end_date."""

    start_date: date
    end_date: date
    project_name: str | None = Field(description="The one project asked for, if one was.")
    order: Literal["oldest first"]
    sessions: list[Session]
    sessions_in_all: int = Field(description="In the whole range, not only the ones listed.")
    hours_in_all: float = Field(description="In the whole range, not only the ones listed.")
    next_cursor: str | None = Field(
        description="More sessions follow: call again with this cursor and the same "
        "arguments. Null at the end of the range."
    )


async def _get_beats(ctx: ToolContext, tool_input: dict) -> Answer:
    # The user's days, as the day context's: a session belongs to the local
    # date it started on and is listed at its local time, so the dates the
    # coach is asked about and the ones it answers with are the user's.
    end = date_argument(tool_input, "end_date") or ctx.today
    start = date_argument(tool_input, "start_date")
    if start is None:
        start = max(end, date.min + timedelta(days=7)) - timedelta(days=7)
    if end < start:
        raise ToolInputError(f"end_date ({end}) is before start_date ({start})")

    wanted = text_argument(tool_input, "project_name")
    # An archived project only when no other has the name, so an old one never
    # adds its hours to a new one's; its id still picks it.
    projects = await projects_called(ctx, wanted) if wanted else []

    since, until = utc_range(start, end, ctx.tz)
    search = BeatSearch(
        since=since,
        until=until,
        project_ids=tuple(sorted(p.id for p in projects if p.id)) if wanted else None,
    )
    after = _position(text_argument(tool_input, "cursor"), search)
    page = await ctx.repos.beat.completed_page(search, after=after, limit=BEATS_LISTED)
    names = await _names(ctx, page.beats)
    data = Sessions(
        **ctx.clock,
        start_date=start,
        end_date=end,
        project_name=projects[0].name if projects else None,
        order="oldest first",
        sessions=[Session.of(ctx, b, names) for b in page.beats],
        sessions_in_all=page.count,
        hours_in_all=round(page.hours, 2),
        next_cursor=_cursor_after(page.beats[-1], search) if page.more else None,
    )
    if not page.count:
        return Answer("No sessions found.", data)

    lines = [
        f"{s.start:%Y-%m-%d %H:%M} | {s.name} | {fmt_minutes(s.duration_minutes)}{s.extras}"
        for s in data.sessions
    ]
    summary = f"{page.count} sessions, {page.hours:.1f}h total."
    if after is not None and not data.sessions:
        summary += " None of them come after this cursor."
    elif data.next_cursor or after is not None:
        # Said, so a question about a busy month is not answered from its
        # first week as though that were all of it.
        which = "first" if after is None else "next"
        summary += (
            f" Listed: the {which} {len(data.sessions)}, through {data.sessions[-1].start:%Y-%m-%d}"
        )
        summary += _the_rest(data.next_cursor)
    return Answer("\n".join([*lines, "", summary]) if lines else summary, data)


def _the_rest(next_cursor: str | None) -> str:
    """How a list that stopped short goes on."""
    if next_cursor is None:
        return ", which is the last of them."
    return f'; for the rest, ask again with the same arguments and cursor "{next_cursor}".'


GET_BEATS = Tool(
    name="get_beats",
    title="Sessions by date",
    description="Get finished work sessions (beats) for a date range, oldest first. "
    "Returns project name, start/end times, duration, notes, tags, and the number of "
    "sessions and hours in the whole range. A timer still running is in get_today.",
    input_schema={
        "type": "object",
        "properties": {
            "start_date": {
                "type": "string",
                "description": "ISO date (YYYY-MM-DD). Defaults to 7 days before end_date.",
            },
            "end_date": {
                "type": "string",
                "description": "ISO date (YYYY-MM-DD). Defaults to today.",
            },
            "project_name": {
                **PROJECT_NAME,
                "description": f"{PROJECT_NAME['description']} An archived project that "
                "shares its name with an active one needs the id.",
            },
            "cursor": CURSOR,
        },
        "required": [],
    },
    output=Sessions,
    handler=_get_beats,
    scope=READ,
    by_project=True,
)


# ── search_beats ─────────────────────────────────────────────────────


class Matches(Reading):
    """The sessions whose note or tags contain the query."""

    query: str
    order: Literal["newest first"]
    sessions: list[Session]
    matches_in_all: int = Field(description="Every match, not only the ones listed.")
    next_cursor: str | None = Field(
        description="More matches follow: call again with this cursor and the same query. "
        "Null at the last of them."
    )


async def _search_beats(ctx: ToolContext, tool_input: dict) -> Answer:
    query = text_argument(tool_input, "query")
    if not query:
        raise ToolInputError("query is empty: send the text to look for in notes and tags")
    if len(query) > QUERY_LENGTH or "\0" in query:
        raise ToolInputError(f"query must be plain text of at most {QUERY_LENGTH} characters")
    search = BeatSearch(text=query, newest_first=True)
    after = _position(text_argument(tool_input, "cursor"), search)
    page = await ctx.repos.beat.completed_page(search, after=after, limit=SEARCH_LISTED)
    names = await _names(ctx, page.beats)
    data = Matches(
        **ctx.clock,
        query=query,
        order="newest first",
        sessions=[Session.of(ctx, b, names) for b in page.beats],
        matches_in_all=page.count,
        next_cursor=_cursor_after(page.beats[-1], search) if page.more else None,
    )
    if not page.count:
        return Answer(f"No sessions matching {quoted(query)}.", data)
    lines = [
        f"{s.start:%Y-%m-%d} | {s.name} | {fmt_minutes(s.duration_minutes)}{s.extras}"
        for s in data.sessions
    ]
    if after is not None and not lines:
        return Answer(f"{page.count} sessions match, none of them after this cursor.", data)
    if data.next_cursor or after is not None:
        which = "newest" if after is None else "next"
        lines.append(
            f"\n{page.count} sessions match; listed: the {which} {len(data.sessions)}"
            + _the_rest(data.next_cursor)
        )
    return Answer("\n".join(lines), data)


SEARCH_BEATS = Tool(
    name="search_beats",
    title="Search sessions",
    description="Search sessions by note text or tags, newest first.",
    input_schema={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Text to search in notes and tags (case-insensitive).",
            },
            "cursor": CURSOR,
        },
        "required": ["query"],
    },
    output=Matches,
    handler=_search_beats,
    scope=READ,
    by_project=True,
)


# ── get_today ────────────────────────────────────────────────────────


class RunningTimer(BaseModel):
    """The session still open."""

    project_id: str
    project_name: str
    started: datetime
    minutes_so_far: int
    counted_today: bool = Field(
        description="False when it started on an earlier day, whose hours it belongs to."
    )

    @classmethod
    def of(cls, ctx: ToolContext, beat: Beat, name: str) -> RunningTimer:
        started = ctx.local(beat.start)
        return cls(
            project_id=beat.project_id,
            project_name=name,
            started=started,
            minutes_so_far=whole_minutes(max(0.0, (ctx.now - started).total_seconds() / 60)),
            counted_today=started.date() == ctx.today,
        )

    @property
    def since(self) -> str:
        """When it started, with the day unless that is today."""
        return f"{self.started:%H:%M}" if self.counted_today else f"{self.started:%Y-%m-%d %H:%M}"


class ProjectToday(BaseModel):
    """One project's time today."""

    project_id: str
    project_name: str | None
    minutes: int


class Today(Reading):
    """Today so far, the running timer up to now."""

    now: datetime
    weekday: str
    running_timer: RunningTimer | None = Field(
        description="Null when no timer is running on a project covered."
    )
    sessions: list[Session] = Field(description="Today's finished sessions, oldest first.")
    by_project: list[ProjectToday] = Field(description="The running timer included.")
    minutes_in_all: int


async def _get_today(ctx: ToolContext, _tool_input: dict) -> Answer:
    # Today's sessions by the local day each started on, as the ledger
    # buckets them, and the open beat. A running timer counts in today's
    # totals up to now when it started today; one that started yesterday is
    # yesterday's, as on the project page. A timer on a project the person
    # no longer sees is not reported, as the late-timer nudge does.
    today = ctx.today
    beats = await _started_on(ctx, today)
    names = await _names(ctx, beats)
    timer = await _running_timer(ctx)

    minutes: dict[str, float] = {}
    if timer is not None and timer.counted_today:
        minutes[timer.project_id] = (ctx.now - timer.started).total_seconds() / 60
    for beat in beats:
        minutes[beat.project_id] = minutes.get(beat.project_id, 0.0) + _minutes(beat)
    data = Today(
        **ctx.clock,
        now=ctx.local(ctx.now),
        weekday=f"{today:%A}",
        running_timer=timer,
        sessions=[Session.of(ctx, b, names) for b in beats],
        by_project=[
            ProjectToday(project_id=pid, project_name=names.get(pid), minutes=whole_minutes(m))
            for pid, m in minutes.items()
        ],
        minutes_in_all=whole_minutes(sum(minutes.values())),
    )
    return Answer("\n".join(_today_lines(data)), data)


async def _started_on(ctx: ToolContext, day: date) -> list[Beat]:
    """The finished beats of one local day. A day either side is read, since
    the range is UTC's days and the local one lies across two of them."""
    beats = await ctx.repos.beat.list_completed_in_range(
        day - timedelta(days=1), day + timedelta(days=1)
    )
    return sorted((b for b in beats if local_date(b.start, ctx.tz) == day), key=lambda b: b.start)


async def _running_timer(ctx: ToolContext) -> RunningTimer | None:
    active = await ctx.repos.timer.get_active()
    name = next((p.name for p in ctx.projects if active and p.id == active.project_id), None)
    if active is None or name is None:
        return None
    return RunningTimer.of(ctx, active, name)


def _today_lines(today: Today) -> Iterable[str]:
    yield f"Today, {today.weekday} {today.today}, at {today.now:%H:%M}:"
    timer = today.running_timer
    if timer is not None:
        yield (
            f"Timer running: {timer.project_name}, since {timer.since}"
            f" ({fmt_minutes(timer.minutes_so_far)} so far)"
        )
    else:
        yield f"No timer running{today.on_given}."
    if today.sessions:
        yield "Sessions:"
        for s in today.sessions:
            yield f"- {s.start:%H:%M} {s.name}, {fmt_minutes(s.duration_minutes)}{s.extras}"
    else:
        yield "No finished sessions today."
    if today.by_project:
        each = "; ".join(
            f"{p.project_name or '?'} {fmt_minutes(p.minutes)}" for p in today.by_project
        )
        yield f"Totals: {each}. In all {fmt_minutes(today.minutes_in_all)}."


GET_TODAY = Tool(
    name="get_today",
    title="Today so far",
    description="Today so far: the running timer if there is one (its project, when it "
    "started, how long it has run), today's finished sessions, and the hours per "
    "project and in all, the running timer up to now.",
    input_schema={
        "type": "object",
        "properties": {},
        "required": [],
    },
    output=Today,
    handler=_get_today,
    scope=READ,
    by_project=True,
)

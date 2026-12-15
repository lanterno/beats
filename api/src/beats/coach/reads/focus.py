"""Focus: the daemon's flow and the sessions' focus scores, a day or a week.

Both are the pages' figures: flow is averaged as the Insights page does
(`flow_figures`), and a session's focus score is the Today feed's. The app,
the repository and the language of a flow window are left out, as is every
window title, which the API never holds."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from beats.coach.reads.base import (
    Answer,
    Reading,
    Tool,
    ToolContext,
    ToolInputError,
    day_argument,
    whole_minutes,
)
from beats.coach.reads.insights import intelligence
from beats.coach.repos import fmt_minutes
from beats.domain.billing import utc_range
from beats.domain.flow import flow_figures
from beats.domain.models import Beat, FlowWindow
from beats.domain.utils import local_date


class Flow(BaseModel):
    """What the desktop daemon measured, out of 100, averaged over every
    reading it sent: one a minute, and one for each distraction."""

    average: int
    peak: int
    peak_at: datetime
    readings: int = Field(description="About one a minute while the daemon ran.")
    distractions: int = Field(
        description="Of those readings, the distractions it noticed, each counted as 0 in "
        "the average."
    )


class FocusParts(BaseModel):
    """What a session's score is the sum of."""

    length: int = Field(description="Out of 40: how long it ran.")
    peak_hours: int = Field(
        description="Out of 30: how near the hours the person works most it began."
    )
    fragmentation: int = Field(
        description="Out of 30: how clear of other sessions close by it was."
    )


class ScoredSession(BaseModel):
    """One finished session and its focus score."""

    project_id: str
    project_name: str | None = Field(description="Null on a project the person can no longer open.")
    start: datetime
    duration_minutes: int
    focus_score: int
    parts: FocusParts


class FocusOfDay(BaseModel):
    """One day's flow and focus."""

    date: date
    flow: Flow | None = Field(description="Null when the daemon sent nothing.")
    sessions: int
    average_focus_score: int | None = Field(description="Null without a finished session.")


class Focus(Reading):
    """Flow and focus over one day, or one week by day."""

    period: Literal["day", "week"]
    first_day: date
    last_day: date
    flow: Flow | None = Field(
        description="Null when the daemon sent nothing for these days, which says nothing of "
        "how focused they were."
    )
    sessions: int = Field(description="Finished sessions, which is what is scored.")
    average_focus_score: int | None = Field(description="Out of 100. Null without a session.")
    scored_sessions: list[ScoredSession] | None = Field(
        description="Each session of the day. Null for a week."
    )
    days: list[FocusOfDay] | None = Field(
        description="Each day of the week through today. Null for a day."
    )


def _out_of_100(value: float) -> int:
    """To the whole number the pages print: `Math.round`, half up."""
    return int(value + 0.5)


def _flow(ctx: ToolContext, windows: Sequence[FlowWindow]) -> Flow | None:
    figures = flow_figures(windows)
    if figures is None:
        return None
    return Flow(
        average=_out_of_100(figures.avg * 100),
        peak=_out_of_100(figures.peak * 100),
        peak_at=ctx.local(figures.peak_at),
        readings=figures.count,
        distractions=figures.distractions,
    )


def _average(scores: Sequence[int]) -> int | None:
    return _out_of_100(sum(scores) / len(scores)) if scores else None


def _flow_text(flow: Flow | None, when: str) -> str:
    if flow is None:
        return (
            f"The desktop daemon sent nothing for {when}, so there is no flow to report: "
            "that is missing data, not a day without focus."
        )
    distractions = (
        f", {flow.distractions} of them distractions that count as 0" if flow.distractions else ""
    )
    return (
        f"Flow: {flow.average}/100 on average over {flow.readings} readings, about one "
        f"a minute{distractions}; peak {flow.peak} at {flow.peak_at:%Y-%m-%d %H:%M}."
    )


def _day_line(day: FocusOfDay) -> str:
    flow = f"flow {day.flow.average}" if day.flow is not None else "nothing from the daemon"
    focus = (
        f"focus score {day.average_focus_score} over {day.sessions} "
        f"session{'' if day.sessions == 1 else 's'}"
        if day.sessions
        else "no finished session"
    )
    return f"- {day.date:%a %Y-%m-%d}: {flow}; {focus}"


async def _get_focus(ctx: ToolContext, tool_input: dict) -> Answer:
    asked_day, asked_week = day_argument(tool_input, "date"), day_argument(tool_input, "week")
    if asked_day is not None and asked_week is not None:
        raise ToolInputError("give a date or a week, not both")
    if asked_week is not None:
        first = asked_week - timedelta(days=asked_week.weekday())
        last, period, when = first + timedelta(days=6), "week", f"the week of {first}"
    else:
        first = last = asked_day or ctx.today
        period, when = "day", f"{first}"

    since, until = utc_range(first, last, ctx.tz)
    # The read takes both ends; a window at the next midnight is the next
    # day's, so the local day decides.
    flows: dict[date, list[FlowWindow]] = {}
    for window in await ctx.repos.flow.list_by_range(since, until):
        day = local_date(window.window_start, ctx.tz)
        if first <= day <= last:
            flows.setdefault(day, []).append(window)
    measured = [window for day in sorted(flows) for window in flows[day]]

    scores = await intelligence(ctx).compute_focus_scores(first, last, ctx.tz)
    beats: dict[str | None, Beat] = {
        beat.id: beat
        for beat in await ctx.repos.beat.list_completed_in_range(
            first - timedelta(days=1), last + timedelta(days=1)
        )
    }
    scored = [(beats[row["beat_id"]], row) for row in scores if row["beat_id"] in beats]
    by_day: dict[date, list[int]] = {}
    for beat, row in scored:
        by_day.setdefault(local_date(beat.start, ctx.tz), []).append(row["score"])

    data = Focus(
        **ctx.clock,
        period=period,
        first_day=first,
        last_day=last,
        flow=_flow(ctx, measured),
        sessions=len(scored),
        average_focus_score=_average([row["score"] for _, row in scored]),
        scored_sessions=None,
        days=None,
    )
    lines = [f"{when[0].upper()}{when[1:]}:", _flow_text(data.flow, when)]
    if data.sessions:
        lines.append(
            f"Focus score of the sessions: {data.average_focus_score}/100 on average over "
            f"{data.sessions}."
        )
    else:
        lines.append("No finished session to score.")
    if period == "week":
        data.days = [
            FocusOfDay(
                date=day,
                flow=_flow(ctx, flows.get(day, [])),
                sessions=len(by_day.get(day, [])),
                average_focus_score=_average(by_day.get(day, [])),
            )
            for day in (first + timedelta(days=offset) for offset in range(7))
            if day <= ctx.today
        ]
        lines += [_day_line(day) for day in data.days]
    else:
        names = {p.id: p.name for p in await ctx.every_project()}
        data.scored_sessions = [
            ScoredSession(
                project_id=beat.project_id,
                project_name=names.get(beat.project_id),
                start=ctx.local(beat.start),
                duration_minutes=whole_minutes(beat.duration.total_seconds() / 60),
                focus_score=row["score"],
                parts=FocusParts.model_validate(row["components"]),
            )
            for beat, row in scored
        ]
        lines += [
            f"- {s.start:%H:%M} {s.project_name or s.project_id}, "
            f"{fmt_minutes(s.duration_minutes)}: {s.focus_score} (length {s.parts.length}/40, "
            f"peak hours {s.parts.peak_hours}/30, unbroken {s.parts.fragmentation}/30)"
            for s in data.scored_sessions
        ]
    return Answer("\n".join(lines), data)


GET_FOCUS = Tool(
    name="get_focus",
    title="Flow and focus",
    description="How focused the work was on one day, or over one week by day: the flow the "
    "desktop daemon measured, and each session's focus score from its length, hour and "
    "breaks. Says so when the daemon sent nothing.",
    input_schema={
        "type": "object",
        "properties": {
            "date": {"type": "string", "description": "One day, YYYY-MM-DD. Default today."},
            "week": {
                "type": "string",
                "description": "Instead of date: any date in the week, YYYY-MM-DD.",
            },
        },
        "required": [],
    },
    output=Focus,
    handler=_get_focus,
)

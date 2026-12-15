"""What the app makes of the figures: the score, the patterns, the nudges.

A pattern and a nudge are sentences by nature, so their figures come as a
type, a title and a body, with the project they are about."""

from __future__ import annotations

import logging

from pydantic import BaseModel, Field

from beats.brand import ASSISTANT_NAME
from beats.coach.nudges import gather_nudges
from beats.coach.reads.base import NOTE_LENGTH, READ, Answer, Reading, Tool, ToolContext, one_line
from beats.coach.repos import NudgeRepos
from beats.domain.intelligence import IntelligenceService

logger = logging.getLogger(__name__)

NO_ARGUMENTS = {"type": "object", "properties": {}, "required": []}

PATTERNS_LISTED = 10


def intelligence(ctx: ToolContext) -> IntelligenceService:
    # With the contract reader, as the Inbox's service is built: the
    # pacing and stale-project cards get_patterns returns quote a
    # governed week's adjusted expectation, not the nominal term.
    return IntelligenceService(
        beat_repo=ctx.repos.beat,
        project_repo=ctx.repos.project,
        contracts=ctx.repos.contracts,
    )


class Remark(BaseModel):
    """One thing the app has to say, in the words it shows."""

    type: str
    title: str
    body: str
    project_id: str | None = Field(description="The project it is about, if it is about one.")
    project_name: str | None

    @classmethod
    def of(
        cls, ctx: ToolContext, kind: str, title: str, body: str, project_id: str | None
    ) -> Remark:
        # A project's name is inside both sentences, so each is kept to one
        # line as the name on its own is.
        return cls(
            type=kind,
            title=one_line(title, NOTE_LENGTH),
            body=one_line(body, NOTE_LENGTH * 2),
            project_id=project_id,
            project_name=next((p.name for p in ctx.projects if p.id == project_id), None)
            if project_id
            else None,
        )


# ── get_productivity_score ───────────────────────────────────────────


class ScoreParts(BaseModel):
    """What the score is made of, each out of `part_out_of`."""

    consistency: int = Field(description="Of the last five weekdays, how many have hours.")
    goals: int = Field(description="This week's progress towards each project's goal.")
    quality: int = Field(description="How long and unbroken the week's sessions are.")


class Score(Reading):
    """The productivity score over the last seven days."""

    score: int
    score_out_of: int
    parts: ScoreParts
    part_out_of: int


async def _get_productivity_score(ctx: ToolContext, _tool_input: dict) -> Answer:
    try:
        score = await intelligence(ctx).compute_productivity_score(tz=ctx.tz)
        parts = ScoreParts.model_validate(score["components"])
        data = Score(
            **ctx.clock, score=score["score"], score_out_of=100, parts=parts, part_out_of=25
        )
    except Exception:
        # The exception's text is for the log, not for a model on either door.
        logger.exception("get_productivity_score failed")
        return Answer("Could not compute the score just now.", None)
    return Answer(
        f"Score: {data.score}/100\n"
        f"  Consistency: {parts.consistency}\n"
        f"  Goals: {parts.goals}\n"
        f"  Quality: {parts.quality}",
        data,
    )


GET_PRODUCTIVITY_SCORE = Tool(
    name="get_productivity_score",
    title="Productivity score",
    description="Get the current productivity score (0–100) with component breakdown: "
    "consistency, goal progress, session quality.",
    input_schema=NO_ARGUMENTS,
    output=Score,
    handler=_get_productivity_score,
    scope=READ,
    by_project=False,
)


# ── get_patterns ─────────────────────────────────────────────────────


class Patterns(Reading):
    """The patterns found in the last sixty days, the most important first."""

    patterns: list[Remark]
    patterns_in_all: int = Field(description="Every one found, not only the ones listed.")


async def _get_patterns(ctx: ToolContext, _tool_input: dict) -> Answer:
    try:
        found = await intelligence(ctx).detect_patterns(tz=ctx.tz)
    except Exception:
        logger.exception("get_patterns failed")
        return Answer("Could not detect patterns just now.", None)
    data = Patterns(
        **ctx.clock,
        patterns=[
            Remark.of(ctx, card.type, card.title, card.body, card.data.get("project_id"))
            for card in found[:PATTERNS_LISTED]
        ],
        patterns_in_all=len(found),
    )
    if not found:
        return Answer("No patterns detected yet.", data)
    paragraphs = [f"**{p.title}** ({p.type})\n  {p.body}" for p in data.patterns]
    if len(found) > PATTERNS_LISTED:
        paragraphs.append(f"{len(found)} patterns found; listed: the first {PATTERNS_LISTED}.")
    return Answer("\n\n".join(paragraphs), data)


GET_PATTERNS = Tool(
    name="get_patterns",
    title="Patterns",
    description="Get detected productivity patterns: day patterns, peak hours, "
    "stale projects, session trends.",
    input_schema=NO_ARGUMENTS,
    output=Patterns,
    handler=_get_patterns,
    scope=READ,
    by_project=False,
)


# ── get_nudges ───────────────────────────────────────────────────────


class Nudges(Reading):
    """What is worth raising right now; often nothing."""

    nudges: list[Remark]


async def _get_nudges(ctx: ToolContext, _tool_input: dict) -> Answer:
    # The same rules and the same words the devices raise as notifications
    # (coach/nudges.py), read now.
    repos = NudgeRepos(
        project=ctx.repos.project, contracts=ctx.repos.contracts, timer=ctx.repos.timer
    )
    nudges = await gather_nudges(repos, ctx.tz, ctx.now)
    data = Nudges(
        **ctx.clock, nudges=[Remark.of(ctx, n.kind, n.title, n.body, n.project_id) for n in nudges]
    )
    if not nudges:
        return Answer("Nothing to raise right now.", data)
    return Answer("\n".join(f"- [{n.type}] {n.title}: {n.body}" for n in data.nudges), data)


GET_NUDGES = Tool(
    name="get_nudges",
    title="Nudges",
    description=f"What {ASSISTANT_NAME} would raise unasked right now, by fixed rules over "
    "this week's figures: a weekly goal slipping or met, a day job's balance far over or "
    "owed by Sunday, a timer still running late at night. The same nudges the person's "
    "devices show as notifications, in the words they show.",
    input_schema=NO_ARGUMENTS,
    output=Nudges,
    handler=_get_nudges,
    scope=READ,
    by_project=False,
)

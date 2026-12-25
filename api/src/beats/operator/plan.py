"""The marketing and sales plan (docs/backoffice.md § The plan): its shape,
its rules, and where it is read from.

One file, `plan.json`, in a private bucket of its own. Claude writes it from the
owner's computer through `scripts/plan.py`, with the owner's sign-in; this
deployment may only read it. The repository is public and the plan is not, so
nothing here is an example of a real one.

Two levels. `parse` is the shape, and what the page needs in order to draw it:
a file that fails it is said to be unreadable, never shown as an empty plan.
`problems` is what makes a plan a good one: `scripts/plan.py` refuses to push a
file that breaks a rule. The page does not run it, since time alone breaks some
(a place read 15 days ago), and a plan is still worth reading then.
"""

import logging
import re
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal, Protocol, Self

import httpx
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError, model_validator

from beats.operator.bucket import Bucket, BucketUnreachable

logger = logging.getLogger(__name__)

OBJECT = "plan.json"
# A plan is a few pages of text. More than this is not one.
MAX_BYTES = 512 * 1024

WAITING_AT_MOST = 3
RUNNING_AT_MOST = 3
PLACE_FRESH_DAYS = 14

Slug = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")]
Line = Annotated[str, Field(min_length=1, max_length=200)]
Text = Annotated[str, Field(min_length=1, max_length=4000)]
Link = Annotated[str, Field(pattern=r"^https://[^\s<>\"]+$", max_length=500)]
Count = Annotated[int, Field(ge=0)]


class _Part(BaseModel):
    # A key nobody reads is a typing error, and one that would be lost silently.
    model_config = ConfigDict(extra="forbid")


class Bet(_Part):
    """What is tried, and what would make us go on or stop."""

    id: Slug
    title: Line
    whom: Line
    # What is counted, in words, and from which day.
    count: Line
    counts_from: date
    # Null until it has been read.
    now: Count | None = None
    go: Count
    between: Line
    # Stop under this many, once `at_least` people have come. Null for a bet
    # that can say yes or not yet, and not no.
    stop: Count | None = None
    at_least: Count | None = None
    come: Count | None = None
    # The first reading. From then on the lines stand (`problems`).
    read_from: date
    decide_on: date
    state: Literal["proposed", "running", "kept", "changed", "stopped"]
    why: Text


class Words(_Part):
    label: Line
    text: Text


class Fact(_Part):
    text: Line
    source: Line | None = None


class Answer(_Part):
    key: Slug
    label: Line
    recommended: bool = False


class Step(_Part):
    """One thing one person does."""

    id: Slug
    bet: Slug | None = None
    title: Line
    why: Text
    holder: Literal["owner", "claude", "other"]
    # Who the other is: a store, a lawyer's office. Never a person's name.
    other: Line | None = None
    minutes: Count | None = None
    # The Monday of its week. Null for one that waits for a sign and no day.
    week: date | None = None
    waits_for: list[Slug] = []
    # Where it stands, where the state alone does not say.
    stands: Line | None = None
    place: Slug | None = None
    link: Link | None = None
    words: list[Words] = []
    facts: list[Fact] = []
    state: Literal["waiting", "ready", "done", "dropped"]
    out_on: date | None = None
    answers: list[Answer] = []

    @property
    def is_open(self) -> bool:
        return self.state in ("waiting", "ready")

    @property
    def waits_for_owner(self) -> bool:
        return self.holder == "owner" and self.state == "ready"


class Place(_Part):
    """Somewhere with rules of its own."""

    id: Slug
    name: Line
    url: Link | None = None
    who_writes: Literal["owner", "claude_drafts", "nobody"]
    rules: list[Line]
    not_before: date | None = None
    read_on: date


class Said(_Part):
    """What we say, approved once."""

    id: Slug
    label: Line
    text: Text
    # The file in the repository that shows it is true.
    proof: Line | None = None


class Plan(_Part):
    format: Literal[1]
    written_at: AwareDatetime
    minutes_a_week: Count
    note: list[Line]
    # One row of figures under the note.
    figures: list[Line] = []
    bets: list[Bet]
    steps: list[Step]
    places: list[Place]
    words: list[Said]

    @model_validator(mode="after")
    def _points_at_what_is_there(self) -> Self:
        for kind, parts in (
            ("bet", self.bets),
            ("step", self.steps),
            ("place", self.places),
            ("words", self.words),
        ):
            twice = [id for id, n in Counter(part.id for part in parts).items() if n > 1]
            if twice:
                raise ValueError(f"{kind} written twice: {', '.join(twice)}")
        bets, steps = {b.id for b in self.bets}, {s.id for s in self.steps}
        places = {p.id for p in self.places}
        for step in self.steps:
            if step.bet is not None and step.bet not in bets:
                raise ValueError(f"step {step.id}: no bet {step.bet}")
            if step.place is not None and step.place not in places:
                raise ValueError(f"step {step.id}: no place {step.place}")
            if missing := set(step.waits_for) - steps:
                raise ValueError(f"step {step.id}: no step {', '.join(sorted(missing))}")
            if step.week is not None and step.week.weekday() != 0:
                raise ValueError(f"step {step.id}: its week is named by its Monday")
        return self


class PlanUnreadable(Exception):
    """The file is there and is not a plan. Its message names the parts at
    fault by their ids and never quotes their words, since it is logged."""


class PlanUnreachable(Exception):
    pass


def parse(text: str) -> Plan:
    if len(text.encode()) > MAX_BYTES:
        raise PlanUnreadable("the file is too long for a plan")
    try:
        return Plan.model_validate_json(text)
    except ValidationError as e:
        parts = [
            f"{'.'.join(map(str, error['loc'])) or 'plan'}: {error['msg']}" for error in e.errors()
        ]
        raise PlanUnreadable("; ".join(parts)) from None


# --- What makes a plan a good one --------------------------------------------

# A host ends in letters: `pnpm@12.30.1` is a version and nobody's address.
_ADDRESS = re.compile(r"[\w.+-]+@((?:[\w-]+\.)+[^\W\d][\w-]+)")
_MARKUP = re.compile(r"</?[a-zA-Z][^>]*>|!\[[^\]]*\]\(")
# Moved after the first reading, any of these would let the figure draw its line.
_STANDS = ("count", "counts_from", "go", "between", "stop", "at_least", "read_from", "decide_on")


def _texts(part: object, at: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(part, str):
        yield at, part
    elif isinstance(part, dict):
        for key, value in part.items():
            yield from _texts(value, f"{at}.{key}" if at else str(key))
    elif isinstance(part, list):
        for i, value in enumerate(part):
            name = value.get("id", i) if isinstance(value, dict) else i
            yield from _texts(value, f"{at}.{name}")


def _of_texts(plan: Plan) -> Iterator[str]:
    """Plan text is a stranger's text on a site that can erase accounts, and
    it holds nobody: an address is the one shape of a person that can be seen."""
    for at, text in _texts(plan.model_dump(mode="json")):
        if any(host.lower() != "lifepete.com" for host in _ADDRESS.findall(text)):
            yield f"{at}: an address outside lifepete.com"
        if _MARKUP.search(text):
            yield f"{at}: markup, and the page shows plain text"


def _of_bets(plan: Plan) -> Iterator[str]:
    running = [bet for bet in plan.bets if bet.state == "running"]
    if len(running) > RUNNING_AT_MOST:
        yield f"{len(running)} bets are running, {RUNNING_AT_MOST} at most"
    for bet in plan.bets:
        if bet.stop is not None and bet.stop > bet.go:
            yield f"bet {bet.id}: stops above where it goes on"
        if (bet.stop is None) != (bet.at_least is None):
            yield f"bet {bet.id}: a line to stop at needs how many must have come, and the reverse"
        if not bet.counts_from <= bet.read_from <= bet.decide_on:
            yield f"bet {bet.id}: counted, then read, then decided"


def _of_steps(plan: Plan, today: date) -> Iterator[str]:
    steps = {step.id: step for step in plan.steps}
    places = {place.id: place for place in plan.places}
    waiting = [step for step in plan.steps if step.waits_for_owner]
    if len(waiting) > WAITING_AT_MOST:
        yield f"{len(waiting)} steps wait for the owner, {WAITING_AT_MOST} at most"

    # What a week behind us left open is this week's.
    monday = today - timedelta(days=today.weekday())
    minutes: Counter[date] = Counter()
    for step in plan.steps:
        if step.holder == "owner" and step.is_open and (step.week or step.state == "ready"):
            week = monday if step.state == "ready" else max(step.week or monday, monday)
            minutes[week] += step.minutes or 0
    for week, asked in sorted(minutes.items()):
        if asked > plan.minutes_a_week:
            yield f"week of {week}: {asked} minutes, {plan.minutes_a_week} at most"

    for step in plan.steps:
        at = f"step {step.id}"
        place = places[step.place] if step.place else None
        if (step.holder == "other") != (step.other is not None):
            yield f"{at}: says who the other is when somebody else holds it, and only then"
        if place and place.who_writes == "owner" and step.words:
            yield f"{at}: {place.name} wants the owner's own words, so facts and no draft"
        if step.answers and not 2 <= len(step.answers) <= 4:
            yield f"{at}: two to four answers"
        if step.answers and sum(answer.recommended for answer in step.answers) != 1:
            yield f"{at}: one answer is recommended"
        if len({answer.key for answer in step.answers}) < len(step.answers):
            yield f"{at}: an answer written twice"
        if step.state != "ready":
            continue
        if step.holder == "owner" and (step.minutes is None or not step.answers):
            yield f"{at}: waits for the owner without its minutes or its answers"
        if open_ := [id for id in step.waits_for if steps[id].is_open]:
            yield f"{at}: ready, and still waits for {', '.join(open_)}"
        if place is None:
            continue
        if place.who_writes == "nobody":
            yield f"{at}: nobody writes at {place.name}"
        if (today - place.read_on).days > PLACE_FRESH_DAYS:
            yield f"{at}: the rules of {place.name} were read on {place.read_on}, read them again"
        if place.not_before and place.not_before > today:
            yield f"{at}: {place.name}, not before {place.not_before}"


def _of_moved_lines(plan: Plan, before: Plan, today: date) -> Iterator[str]:
    now = {bet.id: bet for bet in plan.bets}
    for was in before.bets:
        if was.state == "proposed" or today < was.read_from:
            continue
        bet = now.get(was.id)
        if bet is None:
            yield f"bet {was.id}: read since {was.read_from}, so it is decided and not deleted"
            continue
        moved = [name for name in _STANDS if getattr(bet, name) != getattr(was, name)]
        if moved:
            yield f"bet {was.id}: read since {was.read_from}, so {', '.join(moved)} stands"


def problems(plan: Plan, *, today: date, before: Plan | None = None) -> list[str]:
    """Every rule the plan breaks, or none. `before` is the version it
    replaces, which the lines of a bet are held to."""
    return [
        *_of_texts(plan),
        *_of_bets(plan),
        *_of_steps(plan, today),
        *(_of_moved_lines(plan, before, today) if before else ()),
    ]


# --- Where it is read from ---------------------------------------------------


class PlanStore(Protocol):
    async def read(self) -> Plan | None:
        """The plan, or None when none was ever written. Raises
        `PlanUnreadable` and `PlanUnreachable`."""
        ...


class GcsPlan:
    def __init__(self, bucket: str, *, transport: httpx.AsyncBaseTransport | None = None):
        self._bucket = Bucket(bucket, transport=transport)

    async def read(self) -> Plan | None:
        try:
            found = await self._bucket.read(OBJECT)
        except BucketUnreachable as e:
            logger.warning("plan unreachable: %s", e)
            raise PlanUnreachable from e
        return parse(found[0]) if found else None


class FilePlan:
    """The same file from disk, for local development alone (`OPERATOR_PLAN_FILE`)."""

    def __init__(self, path: Path):
        self._path = path

    async def read(self) -> Plan | None:
        return parse(self._path.read_text("utf-8")) if self._path.exists() else None


def today_utc() -> date:
    return datetime.now(UTC).date()

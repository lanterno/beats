"""What the owner answered to the plan's steps (docs/backoffice.md § The plan).

One object, `answers.json`, in a bucket of its own: this deployment writes it,
through `plan.answer` and the runner, and may only read the plan. It holds a
step's id, the key of the answer, a hash of the step as it was answered and the
day, never a word of the plan. `scripts/plan.py pull` hands it to Claude, who
acts on it and changes the step.

An answer counts for the step it was given to and for no other wording of it: a
step that changed since is asked again. "later" is the one key with a meaning
here, *Not this week*: it holds until the week is over.
"""

import hashlib
import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any, Protocol

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from beats.domain.exceptions import DomainException
from beats.operator.bucket import Bucket, BucketUnreachable, GenerationMoved
from beats.operator.plan import Plan, PlanStore, PlanUnreachable, PlanUnreadable, Slug, Step

logger = logging.getLogger(__name__)

OBJECT = "answers.json"
LATER = "later"
# Two presses at once, on a phone and a desk: the second reads again.
TRIES = 3


class Given(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: Slug
    seen: str
    given_at: AwareDatetime


class Answers(BaseModel):
    given: dict[Slug, Given] = {}


class Asked(BaseModel):
    """A step that waits for the owner, as the page needs it."""

    step: str
    # What a press sends back, so that it answers what was on the screen.
    seen: str
    # The key of the answer that counts today, or null.
    answer: str | None


class PlanAnswersUnavailable(DomainException):
    status_code = 409
    code = "PLAN_ANSWERS_UNAVAILABLE"
    message = "This deployment has no place to keep an answer to the plan"


class PlanAnswersUnreachable(DomainException):
    status_code = 503
    code = "PLAN_ANSWERS_UNREACHABLE"
    message = "Cloud Storage did not answer for the plan; no answer was kept"


class PlanMoved(DomainException):
    status_code = 409
    code = "PLAN_MOVED"
    message = "The plan changed since this page was opened. Read the step again, then answer"


def hash_of(step: Step) -> str:
    return hashlib.sha256(step.model_dump_json().encode()).hexdigest()[:16]


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def counts(step: Step, given: Given | None, today: date) -> bool:
    if given is None or given.seen != hash_of(step):
        return False
    if given.key != LATER:
        return True
    return _monday(given.given_at.astimezone(UTC).date()) == _monday(today)


def asked(plan: Plan, answers: Answers, today: date) -> list[Asked]:
    found = []
    for step in plan.steps:
        if not step.waits_for_owner:
            continue
        given = answers.given.get(step.id)
        key = given.key if given and counts(step, given, today) else None
        found.append(Asked(step=step.id, seen=hash_of(step), answer=key))
    return found


class PlanAnswers(Protocol):
    async def read(self) -> tuple[Answers, int]:
        """The answers and the version they are, 0 where none was ever kept."""
        ...

    async def write(self, answers: Answers, over: int) -> None:
        """Raises `GenerationMoved` when `over` is no longer the newest."""
        ...


class GcsPlanAnswers:
    def __init__(self, bucket: str):
        self._bucket = Bucket(bucket)

    async def read(self) -> tuple[Answers, int]:
        try:
            found = await self._bucket.read(OBJECT)
            return (Answers.model_validate_json(found[0]), found[1]) if found else (Answers(), 0)
        except (BucketUnreachable, ValidationError) as e:
            # One that cannot be read is not written over either.
            logger.warning("plan answers unreadable: %s", type(e).__name__)
            raise PlanAnswersUnreachable from e

    async def write(self, answers: Answers, over: int) -> None:
        try:
            await self._bucket.write(
                OBJECT,
                answers.model_dump_json(),
                content_type="application/json",
                cache_control="no-store",
                if_generation_match=over,
            )
        except BucketUnreachable as e:
            logger.warning("plan answers unreachable on write: %s", e)
            raise PlanAnswersUnreachable from e


class AnswerPlanStepArgs(BaseModel):
    step: Slug
    # Null takes the answer back.
    answer: Slug | None
    seen: str = Field(max_length=64)


class AnswerPlanStep:
    """Acts where it stands, without a review: it touches nobody, reaches
    nothing outside, and another press undoes it."""

    name = "plan.answer"
    subject_kind = "plan"
    window: timedelta | None = None
    args_model: type[BaseModel] = AnswerPlanStepArgs

    def subject_id(self, args: AnswerPlanStepArgs) -> str:
        return args.step

    async def confirmation(self, ctx: Any, args: AnswerPlanStepArgs) -> str | None:
        return None

    async def on_queued(self, ctx: Any, args: AnswerPlanStepArgs) -> None:
        return None

    async def describe(self, ctx: Any, args: AnswerPlanStepArgs) -> dict[str, Any]:
        step = await self._step(ctx.plan, args)
        given, _ = await self._store(ctx).read()
        kept = given.given.get(step.id)
        today = datetime.now(UTC).date()
        return {"answer": kept.key if kept and counts(step, kept, today) else None}

    async def execute(self, ctx: Any, args: AnswerPlanStepArgs) -> dict[str, Any]:
        step = await self._step(ctx.plan, args)
        store = self._store(ctx)
        for _ in range(TRIES):
            answers, version = await store.read()
            answers.given.pop(step.id, None)
            if args.answer is not None:
                answers.given[step.id] = Given(
                    key=args.answer, seen=args.seen, given_at=datetime.now(UTC)
                )
            try:
                await store.write(answers, version)
            except GenerationMoved:
                continue
            return {"answer": args.answer}
        raise PlanAnswersUnreachable

    @staticmethod
    def _store(ctx: Any) -> PlanAnswers:
        if ctx.plan_answers is None:
            raise PlanAnswersUnavailable
        return ctx.plan_answers

    @staticmethod
    async def _step(store: PlanStore | None, args: AnswerPlanStepArgs) -> Step:
        """The step as it is now, if it is still the one that was answered."""
        if store is None:
            raise PlanAnswersUnavailable
        try:
            plan = await store.read()
        except (PlanUnreadable, PlanUnreachable) as e:
            raise PlanAnswersUnreachable from e
        step = next((s for s in plan.steps if s.id == args.step), None) if plan else None
        if step is None or not step.waits_for_owner or hash_of(step) != args.seen:
            raise PlanMoved
        if args.answer is not None and args.answer not in {a.key for a in step.answers}:
            raise PlanMoved
        return step

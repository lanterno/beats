"""Coach API router — briefs, nudges, chat, usage, and memory."""

from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from beats.api.dependencies import CurrentUserId, TimezoneDep
from beats.brand import ASSISTANT_NAME
from beats.coach import gateway
from beats.coach.brief import generate_brief, get_brief, list_briefs
from beats.coach.chat import handle_chat_turn
from beats.coach.feedback import BriefRating, set_brief_feedback
from beats.coach.memory import MemoryStore
from beats.coach.memory_rewrite import rewrite_coach_memory
from beats.coach.nudges import NudgeKind, PeteMood, gather_nudges
from beats.coach.repos import (
    COACH_CONVERSATIONS_COLLECTION,
    COACH_MEMORY_COLLECTION,
    DAILY_BRIEFS_COLLECTION,
    REVIEW_ANSWERS_COLLECTION,
    build_nudge_repos,
)
from beats.coach.usage import BudgetExceeded, UsageTracker, budget_message
from beats.domain.exceptions import CoachNotConfigured
from beats.infrastructure.database import Database
from beats.platform_controls import CoachPaused

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/coach", tags=["coach"])


# ── Schemas ──────────────────────────────────────────────────────────


class BriefResponse(BaseModel):
    date: str
    body: str
    model: str | None = None
    cost_usd: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cache_read: int | None = None
    created_at: datetime | None = None
    feedback: BriefRating | None = None


class BriefFeedbackRequest(BaseModel):
    # None clears a rating given earlier.
    rating: BriefRating | None = None


class GenerateBriefRequest(BaseModel):
    date: str | None = None


class UsageDayResponse(BaseModel):
    date: str
    cost_usd: float
    input_tokens: int
    output_tokens: int
    cache_read: int
    cache_creation: int
    calls: int


class UsageSummaryResponse(BaseModel):
    days: list[UsageDayResponse]
    month_total_usd: float
    budget_usd: float


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None


class CoachStatusResponse(BaseModel):
    """Whether this deployment can run the coach at all. False when no
    ANTHROPIC_API_KEY is configured: every route that would call the model
    then answers 503 COACH_NOT_CONFIGURED, and a client reading this first
    leaves the coach out rather than offer it and fail."""

    configured: bool


class NudgeResponse(BaseModel):
    """One thing Pete would say right now (coach/nudges.py). A device raises
    it once per `key`, which is new exactly when the nudge is."""

    key: str
    kind: NudgeKind
    mood: PeteMood
    title: str
    body: str
    project_id: str | None = None


class MemoryResponse(BaseModel):
    content: str | None = None
    updated_at: datetime | None = None


# ── Briefs ───────────────────────────────────────────────────────────


@router.get("/status", response_model=CoachStatusResponse)
async def coach_status(user_id: CurrentUserId) -> CoachStatusResponse:
    """Whether the coach is set up on this server."""
    return CoachStatusResponse(configured=gateway.configured())


@router.get("/brief/today", response_model=BriefResponse | None)
async def get_today_brief(user_id: CurrentUserId, tz: TimezoneDep):
    """Get today's brief if it exists."""
    doc = await get_brief(user_id, tz=tz)
    if not doc:
        return None
    return BriefResponse(**doc)


@router.get("/brief/history", response_model=list[BriefResponse])
async def get_brief_history(
    user_id: CurrentUserId,
    limit: int = Query(default=14, ge=1, le=60),
):
    """List recent briefs, newest first."""
    docs = await list_briefs(user_id, limit=limit)
    return [BriefResponse(**d) for d in docs]


@router.put("/brief/{brief_date}/feedback", response_model=BriefResponse)
async def put_brief_feedback(
    brief_date: str,
    request: BriefFeedbackRequest,
    user_id: CurrentUserId,
):
    """Rate a brief helpful or not useful, or clear the rating. Recent
    ratings go into the coach's context for the briefs after it."""
    try:
        day = date.fromisoformat(brief_date)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_DATE", "message": f"Invalid date: {brief_date}"},
        ) from exc
    doc = await set_brief_feedback(user_id, day, request.rating)
    if doc is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "BRIEF_NOT_FOUND", "message": f"No brief for {brief_date}"},
        )
    return BriefResponse(**doc)


@router.post("/brief/generate", response_model=BriefResponse)
async def trigger_brief_generation(
    user_id: CurrentUserId,
    tz: TimezoneDep,
    request: GenerateBriefRequest | None = None,
):
    """Generate (or regenerate) a daily brief. Defaults to today (in tz)."""
    target = None
    if request and request.date:
        try:
            target = date.fromisoformat(request.date)
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail={"code": "INVALID_DATE", "message": f"Invalid date: {request.date}"},
            ) from exc

    try:
        doc = await generate_brief(user_id, target_date=target, tz=tz)
    except CoachNotConfigured, CoachPaused:
        raise
    except BudgetExceeded as exc:
        # Distinct from the generic RATE_LIMITED — clients should surface
        # "monthly LLM budget reached", not "slow down your requests".
        raise HTTPException(
            status_code=429,
            detail={"code": "BUDGET_EXCEEDED", "message": budget_message(exc.spent, exc.limit)},
        ) from exc
    except Exception as exc:
        logger.exception("Brief generation failed for user=%s", user_id)
        raise HTTPException(
            status_code=502,
            detail=f"{ASSISTANT_NAME} couldn't write the brief just now — try again in a moment.",
        ) from exc

    return BriefResponse(**doc)


# ── Nudges ───────────────────────────────────────────────────────────


def nudge_clock() -> datetime:
    """The instant the nudges are decided at; a test pins it."""
    return datetime.now(UTC)


@router.get("/nudges", response_model=list[NudgeResponse])
async def get_nudges(user_id: CurrentUserId, tz: TimezoneDep) -> list[NudgeResponse]:
    """What Pete would tell the person right now, by rules over the project
    page's figures and never a model call: a goal slipping or met, a day
    job's balance far over or owed by Sunday, a timer running late. ``tz``
    names today and the week. A paired device polls it."""
    now = nudge_clock()
    repos = build_nudge_repos(user_id, now=lambda zone: now.astimezone(zone))
    return [
        NudgeResponse(
            key=n.key,
            kind=n.kind,
            mood=n.mood,
            title=n.title,
            body=n.body,
            project_id=n.project_id,
        )
        for n in await gather_nudges(repos, tz, now)
    ]


# ── Chat ─────────────────────────────────────────────────────────────


@router.post("/chat")
async def coach_chat(
    user_id: CurrentUserId,
    request: ChatRequest,
    tz: TimezoneDep,
):
    """Streaming chat with tool use. Returns SSE. ``tz`` names the user's
    today and each day job's contract week in the coach's context."""
    event_stream = handle_chat_turn(
        user_id=user_id,
        message=request.message,
        conversation_id=request.conversation_id,
        tz=tz,
    )

    async def sse_generator():
        try:
            async for event in event_stream:
                yield f"data: {json.dumps(event)}\n\n"
        except CoachNotConfigured as exc:
            error = {"type": "error", "error": exc.message, "code": 503}
            yield f"data: {json.dumps(error)}\n\n"
        except BudgetExceeded as exc:
            # Built from the figures, never str(exc): an exception's text is
            # not something to hand a client.
            message = budget_message(exc.spent, exc.limit)
            error = {"type": "error", "error": message, "code": 429}
            yield f"data: {json.dumps(error)}\n\n"
        except CoachPaused as exc:
            # The status has gone once the stream began; the refusal rides
            # as an event, with its fixed sentence and its status as code.
            error = {"type": "error", "error": exc.message, "code": exc.status_code}
            yield f"data: {json.dumps(error)}\n\n"
        except Exception:
            logger.exception("Chat stream failed for user=%s", user_id)
            error = {
                "type": "error",
                "error": f"{ASSISTANT_NAME} is temporarily unavailable.",
                "code": 502,
            }
            yield f"data: {json.dumps(error)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        sse_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ── Chat history ─────────────────────────────────────────────────────


@router.get("/chat/history")
async def get_chat_history(
    user_id: CurrentUserId,
    conversation_id: Annotated[str | None, Query()] = None,
    limit: int = Query(default=50, ge=1, le=200),
):
    """Get chat message history for a conversation."""
    db = Database.get_db()
    query: dict = {"user_id": user_id}
    if conversation_id:
        query["conversation_id"] = conversation_id

    cursor = (
        db[COACH_CONVERSATIONS_COLLECTION]
        .find(query, {"_id": 0})
        .sort("created_at", -1)
        .limit(limit)
    )
    messages = await cursor.to_list(limit)
    messages.reverse()
    return messages


# ── Usage ────────────────────────────────────────────────────────────


@router.get("/usage", response_model=UsageSummaryResponse)
async def get_usage(
    user_id: CurrentUserId,
    days: int = Query(default=30, ge=1, le=90),
):
    """Usage breakdown for the cost dashboard."""
    tracker = UsageTracker(user_id)
    daily = await tracker.usage_summary(days=days)
    month_total = await tracker.month_spend()

    return UsageSummaryResponse(
        days=[
            UsageDayResponse(
                date=d["_id"],
                cost_usd=d["cost_usd"],
                input_tokens=d["input_tokens"],
                output_tokens=d["output_tokens"],
                cache_read=d["cache_read"],
                cache_creation=d["cache_creation"],
                calls=d["calls"],
            )
            for d in daily
        ],
        month_total_usd=month_total,
        # The account's own ceiling when the operator set one, else the
        # global setting — the same figure enforce_budget refuses on, so the
        # SPA's usage bar and the refusal agree.
        budget_usd=await tracker.budget_usd(),
    )


# ── Memory ───────────────────────────────────────────────────────────


@router.get("/memory", response_model=MemoryResponse)
async def get_memory(user_id: CurrentUserId):
    """Get the current coach memory for this user."""
    db = Database.get_db()
    store = MemoryStore(db, user_id)
    content = await store.read()
    doc = await db[COACH_MEMORY_COLLECTION].find_one({"user_id": user_id})
    return MemoryResponse(
        content=content,
        updated_at=doc.get("updated_at") if doc else None,
    )


@router.delete("/memory")
async def delete_memory(user_id: CurrentUserId):
    """Delete the coach memory for this user."""
    db = Database.get_db()
    await db[COACH_MEMORY_COLLECTION].delete_one({"user_id": user_id})
    return {"status": "ok"}


@router.delete("/data")
async def delete_all_coach_data(user_id: CurrentUserId):
    """Delete ALL coach data for this user: memory, briefs,
    conversations, and usage logs. Irreversible. The current month's
    usage, which the monthly budget is counted from, goes when the
    month is over."""
    db = Database.get_db()
    for col_name in [
        COACH_MEMORY_COLLECTION,
        DAILY_BRIEFS_COLLECTION,
        COACH_CONVERSATIONS_COLLECTION,
        REVIEW_ANSWERS_COLLECTION,
    ]:
        await db[col_name].delete_many({"user_id": user_id})
    await UsageTracker(user_id).forget()
    return {"status": "ok", "deleted": "all coach data but this month's usage"}


@router.post("/memory/rewrite", response_model=MemoryResponse)
async def rewrite_memory(user_id: CurrentUserId, tz: TimezoneDep):
    """Trigger the coach to rewrite its memory from the last 7 days."""
    try:
        content = await rewrite_coach_memory(user_id, tz=tz)
    except CoachNotConfigured, CoachPaused:
        raise
    except BudgetExceeded as exc:
        # Match the brief branch: explicit BUDGET_EXCEEDED
        # code so clients can render "monthly LLM budget reached"
        # rather than the generic RATE_LIMITED that the bare-string
        # detail used to map to.
        raise HTTPException(
            status_code=429,
            detail={"code": "BUDGET_EXCEEDED", "message": budget_message(exc.spent, exc.limit)},
        ) from exc
    except Exception as exc:
        logger.exception("Memory rewrite failed for user=%s", user_id)
        raise HTTPException(status_code=502, detail="Memory rewrite failed.") from exc

    return MemoryResponse(content=content)

"""Intelligence API router — productivity scoring, patterns, digests, and suggestions."""

from collections.abc import Collection
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import AfterValidator

from beats.api.dependencies import (
    InsightsRepoDep,
    IntelligenceServiceDep,
    MondayDate,
    TimezoneDep,
    WeeklyDigestRepoDep,
)
from beats.api.schemas import (
    FocusScoreResponse,
    InboxItemResponse,
    InboxResponse,
    InsightCardResponse,
    PatternsResponse,
    ProductivityScoreResponse,
    ProjectHealthResponse,
    ScoreHistoryItem,
    SuggestionResponse,
    WeeklyDigestResponse,
)
from beats.domain.intelligence.focus import EARLIEST_SCORABLE_DAY
from beats.domain.intelligence.planning import EARLIEST_PLANNABLE_DAY, LATEST_PLANNABLE_DAY
from beats.domain.models import UserInsights

router = APIRouter(prefix="/api/intelligence", tags=["intelligence"])


def _within_focus_reach(day: date | None) -> date | None:
    """A week's scores read a month of history before it, and its digest no
    more than that; a `week_of` whose history would start before the calendar
    does is a 422, not an overflow."""
    if day is not None and day < EARLIEST_SCORABLE_DAY:
        msg = "week_of is too close to the start of the calendar"
        raise ValueError(msg)
    return day


def _plannable(day: date | None) -> date | None:
    if day is not None and not EARLIEST_PLANNABLE_DAY <= day <= LATEST_PLANNABLE_DAY:
        msg = f"date must be from {EARLIEST_PLANNABLE_DAY} to {LATEST_PLANNABLE_DAY}"
        raise ValueError(msg)
    return day


@router.get("/score", response_model=ProductivityScoreResponse)
async def get_productivity_score(
    service: IntelligenceServiceDep,
    tz: TimezoneDep,
) -> ProductivityScoreResponse:
    """Get current productivity score (0-100) with component breakdown."""
    result = await service.compute_productivity_score(tz=tz)
    return ProductivityScoreResponse(**result)


@router.get("/score/history", response_model=list[ScoreHistoryItem])
async def get_score_history(
    service: IntelligenceServiceDep,
    tz: TimezoneDep,
    weeks: int = Query(default=8, ge=1, le=52),
) -> list[ScoreHistoryItem]:
    """Get weekly productivity score history for sparkline."""
    history = await service.compute_productivity_score_history(weeks=weeks, tz=tz)
    return [ScoreHistoryItem(**item) for item in history]


@router.get("/digests", response_model=list[WeeklyDigestResponse])
async def list_digests(
    digest_repo: WeeklyDigestRepoDep,
    limit: int = Query(default=12, ge=1, le=52),
) -> list[WeeklyDigestResponse]:
    """List recent weekly digests."""
    digests = await digest_repo.list_recent(limit=limit)
    return [WeeklyDigestResponse.model_validate(d, from_attributes=True) for d in digests]


@router.get("/digests/{week_of}", response_model=WeeklyDigestResponse)
async def get_digest(
    digest_repo: WeeklyDigestRepoDep,
    week_of: date,
) -> WeeklyDigestResponse:
    """Get a specific weekly digest by its Monday date."""
    digest = await digest_repo.get_by_week(week_of)
    if not digest:
        raise HTTPException(status_code=404, detail="Digest not found for this week")
    return WeeklyDigestResponse.model_validate(digest, from_attributes=True)


@router.post("/digests/generate", response_model=WeeklyDigestResponse)
async def generate_digest(
    service: IntelligenceServiceDep,
    digest_repo: WeeklyDigestRepoDep,
    tz: TimezoneDep,
    week_of: Annotated[MondayDate, AfterValidator(_within_focus_reach), Query()] = None,
) -> WeeklyDigestResponse:
    """Generate (or regenerate) a weekly digest. Defaults to last completed week.

    Digests are keyed by their Monday, so any other day is a 422: one generated
    for a Tuesday would be stored under a week no reader asks for.
    """
    if week_of is None:
        today = datetime.now(tz).date()
        # Last completed week's Monday
        week_of = today - timedelta(days=today.weekday() + 7)

    digest = await service.generate_weekly_digest(week_of, tz=tz)
    await digest_repo.upsert(digest)
    return WeeklyDigestResponse.model_validate(digest, from_attributes=True)


def _pattern_dismissed(insight_id: str, dismissed: Collection[str]) -> bool:
    """A pattern is dismissed under either of its two ids: the bare one the
    Insights page's cards post to `/patterns/{id}/dismiss`, or the inbox id
    `pattern:<id>` the dashboard's Inbox posts to `/inbox/{id}/dismiss`."""
    return insight_id in dismissed or f"pattern:{insight_id}" in dismissed


@router.get("/patterns", response_model=PatternsResponse)
async def get_patterns(
    insights_repo: InsightsRepoDep,
) -> PatternsResponse:
    """Get cached pattern detection results."""
    user_insights = await insights_repo.get()
    if not user_insights:
        return PatternsResponse(insights=[], generated_at=datetime.now(UTC))
    return PatternsResponse(
        insights=[
            InsightCardResponse(**i.model_dump())
            for i in user_insights.insights
            if not _pattern_dismissed(i.id, user_insights.dismissed_ids)
        ],
        generated_at=user_insights.generated_at,
    )


@router.post("/patterns/refresh", response_model=PatternsResponse)
async def refresh_patterns(
    service: IntelligenceServiceDep,
    insights_repo: InsightsRepoDep,
    tz: TimezoneDep,
) -> PatternsResponse:
    """Refresh pattern detection — recomputes all insights."""
    insights = await service.detect_patterns(tz=tz)
    user_insights = await insights_repo.get()
    dismissed = user_insights.dismissed_ids if user_insights else []

    new_insights = UserInsights(insights=insights, dismissed_ids=dismissed)
    await insights_repo.upsert(new_insights)

    return PatternsResponse(
        insights=[
            InsightCardResponse(**i.model_dump())
            for i in insights
            if not _pattern_dismissed(i.id, dismissed)
        ],
        generated_at=new_insights.generated_at,
    )


@router.post("/patterns/{insight_id}/dismiss", status_code=204)
async def dismiss_pattern(
    insights_repo: InsightsRepoDep,
    insight_id: str,
) -> Response:
    """Dismiss a pattern insight card."""
    await insights_repo.dismiss_insight(insight_id)
    return Response(status_code=204)


@router.post("/inbox/{item_id:path}/dismiss", status_code=204)
async def dismiss_inbox_item(
    insights_repo: InsightsRepoDep,
    item_id: str,
) -> Response:
    """Dismiss any inbox item by its full inbox id (e.g.
    ``suggestion:<project>:<date>`` or ``project_health:<project>``).

    Persists the id so the item stays gone across reloads and devices —
    replacing the UI's per-day localStorage workaround. A pattern dismissed
    here by its ``pattern:<id>`` form is gone from ``/patterns`` too.
    """
    await insights_repo.dismiss_insight(item_id)
    return Response(status_code=204)


@router.get("/suggestions", response_model=list[SuggestionResponse])
async def get_suggestions(
    service: IntelligenceServiceDep,
    tz: TimezoneDep,
    target_date: Annotated[date | None, AfterValidator(_plannable), Query(alias="date")] = None,
) -> list[SuggestionResponse]:
    """Get smart daily plan suggestions for a date (defaults to today)."""
    d = target_date or datetime.now(tz).date()
    results = await service.suggest_daily_plan(d, tz=tz)
    return [SuggestionResponse(**r) for r in results]


@router.get("/focus-scores", response_model=list[FocusScoreResponse])
async def get_focus_scores(
    service: IntelligenceServiceDep,
    tz: TimezoneDep,
    week_of: Annotated[
        MondayDate,
        AfterValidator(_within_focus_reach),
        Query(
            description="Monday of the week to score, Monday to Sunday in `tz`. "
            "Defaults to today alone."
        ),
    ] = None,
) -> list[FocusScoreResponse]:
    """Focus quality scores for every session today, or in the week of `week_of`.

    Each day is scored as it would be alone, against its own 30-day peak
    hours, so a session scores the same whichever way it is asked for. Rows
    are ordered by local day, then by start."""
    if week_of is not None:
        start, end = week_of, week_of + timedelta(days=6)
    else:
        start = end = datetime.now(tz).date()
    results = await service.compute_focus_scores(start, end, tz=tz)
    return [FocusScoreResponse(**r) for r in results]


@router.get("/project-health", response_model=list[ProjectHealthResponse])
async def get_project_health(
    service: IntelligenceServiceDep,
    tz: TimezoneDep,
) -> list[ProjectHealthResponse]:
    """Get health metrics for each active project."""
    results = await service.get_project_health(tz=tz)
    return [ProjectHealthResponse(**r) for r in results]


def _pattern_severity(priority: int) -> str:
    if priority <= 1:
        return "high"
    if priority == 2:
        return "medium"
    return "low"


@router.get("/inbox", response_model=InboxResponse)
async def get_inbox(
    service: IntelligenceServiceDep,
    insights_repo: InsightsRepoDep,
    tz: TimezoneDep,
    limit_suggestions: int = Query(default=3, ge=0, le=10),
) -> InboxResponse:
    """Aggregated Inbox: patterns, top suggestions for today, and project-health alerts.

    A read-model over existing intelligence outputs — no new computation, just a
    normalized view so the dashboard can surface everything in one place. Pattern
    dismiss state is honored via the existing insights repo.
    """

    items: list[InboxItemResponse] = []

    # Dismissals are a single flat set shared across all inbox kinds. Patterns
    # are skipped under either of their ids below; the post-filter before the
    # sort drops any other item whose inbox id was dismissed — which is how
    # suggestion and project_health dismissals take effect.
    user_insights = await insights_repo.get()
    dismissed = set(user_insights.dismissed_ids) if user_insights else set()

    # Patterns (honor dismissed)
    if user_insights:
        for insight in user_insights.insights:
            if _pattern_dismissed(insight.id, dismissed):
                continue
            items.append(
                InboxItemResponse(
                    id=f"pattern:{insight.id}",
                    kind="pattern",
                    severity=_pattern_severity(insight.priority),
                    title=insight.title,
                    body=insight.body,
                    data=insight.model_dump().get("data", {}),
                )
            )

    # Daily suggestions (top N by suggested_minutes)
    today = datetime.now(tz).date()
    suggestions = await service.suggest_daily_plan(today, tz=tz)
    suggestions_sorted = sorted(
        suggestions, key=lambda s: s.get("suggested_minutes", 0), reverse=True
    )
    for suggestion in suggestions_sorted[:limit_suggestions]:
        project_id = suggestion.get("project_id", "")
        project_name = suggestion.get("project_name", "")
        minutes = suggestion.get("suggested_minutes", 0)
        items.append(
            InboxItemResponse(
                id=f"suggestion:{project_id}:{today.isoformat()}",
                kind="suggestion",
                severity="low",
                title=f"Plan {minutes} min on {project_name}",
                body=suggestion.get("reasoning", ""),
                cta_label="Open project",
                cta_href=f"/project/{project_id}",
                data={"project_id": project_id, "suggested_minutes": minutes},
            )
        )

    # Project health alerts
    health = await service.get_project_health(tz=tz)
    for entry in health:
        alert = entry.get("alert")
        if not alert:
            continue
        project_id = entry.get("project_id", "")
        items.append(
            InboxItemResponse(
                id=f"project_health:{project_id}",
                kind="project_health",
                severity="medium",
                title=f"{entry.get('project_name', 'Project')} needs attention",
                body=alert,
                cta_label="Open project",
                cta_href=f"/project/{project_id}",
                data={
                    "project_id": project_id,
                    "days_since_last": entry.get("days_since_last"),
                },
            )
        )

    # Drop any item whose inbox id was dismissed: suggestion and
    # project_health dismissals (patterns were filtered above).
    items = [it for it in items if it.id not in dismissed]

    # Order: high → medium → low, preserving within-group order
    severity_rank = {"high": 0, "medium": 1, "low": 2}
    items.sort(key=lambda it: severity_rank.get(it.severity, 3))

    return InboxResponse(items=items, generated_at=datetime.now(UTC))

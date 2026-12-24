"""LLM usage tracking and per-user budget enforcement.

Each Anthropic call logs a row to the `llm_usage` Mongo collection. The
`enforce_budget` method sums the current month's spend and raises if the
ceiling is exceeded.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from bson import ObjectId

from beats import platform_controls
from beats.auth import account_access
from beats.brand import ASSISTANT_NAME
from beats.coach.repos import LLM_USAGE_COLLECTION
from beats.infrastructure.database import Database
from beats.settings import settings

if TYPE_CHECKING:
    from beats.coach.gateway import GatewayResponse

logger = logging.getLogger(__name__)


def _month(now: datetime) -> tuple[datetime, datetime]:
    """The month the budget is counted over at `now`: where it starts, in UTC,
    and where the next one does, which is when the budget renews."""
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return start, (start + timedelta(days=32)).replace(day=1)


def budget_message(spent: float, limit: float) -> str:
    """What a client is told when the month's budget is spent."""
    return (
        f"{ASSISTANT_NAME} has used up this month's budget: ${spent:.2f} / ${limit:.2f}. "
        "It renews on the 1st."
    )


class BudgetExceeded(Exception):
    def __init__(self, spent: float, limit: float) -> None:
        self.spent = spent
        self.limit = limit
        super().__init__(budget_message(spent, limit))


class UsageTracker:
    def __init__(self, user_id: str) -> None:
        self._user_id = user_id
        self._col = Database.get_db()[LLM_USAGE_COLLECTION]

    async def record(
        self,
        *,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cache_creation: int,
        cache_read: int,
        cost_usd: float,
        purpose: str,
    ) -> ObjectId:
        stored = await self._col.insert_one(
            {
                "user_id": self._user_id,
                "model": model,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cache_creation_input_tokens": cache_creation,
                "cache_read_input_tokens": cache_read,
                "cost_usd": cost_usd,
                "purpose": purpose,
                "ts": datetime.now(UTC),
            }
        )
        return stored.inserted_id

    async def correct(self, row: ObjectId, usage: GatewayResponse) -> None:
        """Put a row written before its call right, now that the answer is in."""
        await self._col.update_one(
            {"_id": row},
            {
                "$set": {
                    "model": usage.model,
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "cache_creation_input_tokens": usage.cache_creation_input_tokens,
                    "cache_read_input_tokens": usage.cache_read_input_tokens,
                    "cost_usd": usage.cost_usd,
                }
            },
        )

    async def drop(self, row: ObjectId) -> None:
        """Take back the row of a call that failed."""
        await self._col.delete_one({"_id": row})

    async def forget(self) -> None:
        """Delete the person's rows, this month's not yet: the budget is summed
        from them, so they stay until it renews and then go by the TTL on
        `expires_at`."""
        start, renews = _month(datetime.now(UTC))
        await self._col.delete_many({"user_id": self._user_id, "ts": {"$lt": start}})
        await self._col.update_many(
            {"user_id": self._user_id, "ts": {"$gte": start, "$lt": renews}},
            {"$set": {"expires_at": renews}},
        )

    async def month_spend(self) -> float:
        month_start, _ = _month(datetime.now(UTC))
        pipeline = [
            {"$match": {"user_id": self._user_id, "ts": {"$gte": month_start}}},
            {"$group": {"_id": None, "total": {"$sum": "$cost_usd"}}},
        ]
        cursor = await self._col.aggregate(pipeline)
        result = await cursor.to_list(1)
        if result:
            return float(result[0]["total"])
        return 0.0

    async def budget_usd(self) -> float:
        """The account's own ceiling when one is set (`account_limits`,
        docs/account-controls.md § Per-account limits), else the global setting. Read
        through the cached account lookup by user id — the coach gateway has
        no `request.state` — so it costs a Mongo read only on a cache miss.
        The same figure draws the SPA's usage bar (`GET /api/coach/usage`)."""
        access = await account_access.resolve(Database.get_db(), self._user_id)
        if access.coach_monthly_budget_usd is not None:
            return access.coach_monthly_budget_usd
        return settings.coach_monthly_budget_usd

    async def enforce_budget(self) -> None:
        """Refuses when the coach is paused for everyone (`CoachPaused`,
        docs/backoffice.md § Controls), when everybody's month together has
        reached the operator's ceiling (`CoachMonthSpent`, which holds for an
        account without a limit too) or when this account's month is spent
        (`BudgetExceeded`). All are checked here because the gateway calls
        this before every model call, inside the chat stream too."""
        await platform_controls.refuse_if_coach_paused(Database.get_db())
        await platform_controls.refuse_if_coach_month_spent(Database.get_db())
        limit = await self.budget_usd()
        if limit <= 0:
            return
        spent = await self.month_spend()
        if spent >= limit:
            logger.info(
                "Budget exceeded for user=%s: $%.2f / $%.2f",
                self._user_id,
                spent,
                limit,
            )
            raise BudgetExceeded(spent, limit)

    async def usage_summary(self, days: int = 30) -> list[dict]:
        """Daily usage breakdown for the cost dashboard."""
        since = datetime.now(UTC) - timedelta(days=days)
        pipeline = [
            {"$match": {"user_id": self._user_id, "ts": {"$gte": since}}},
            {
                "$group": {
                    "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$ts"}},
                    "cost_usd": {"$sum": "$cost_usd"},
                    "input_tokens": {"$sum": "$input_tokens"},
                    "output_tokens": {"$sum": "$output_tokens"},
                    "cache_read": {"$sum": "$cache_read_input_tokens"},
                    "cache_creation": {"$sum": "$cache_creation_input_tokens"},
                    "calls": {"$sum": 1},
                }
            },
            {"$sort": {"_id": 1}},
        ]
        cursor = await self._col.aggregate(pipeline)
        return await cursor.to_list(100)

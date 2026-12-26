"""Persistence for what the ambient daemon and the companion record.

Split out of `repositories.py` at the size ceiling (CLAUDE.md § Conventions):
flow windows, signal summaries, the coach's pending suggestions and the
day's biometrics.
"""

from datetime import UTC, date, datetime
from typing import Any, Protocol

from beats.domain.models import (
    BiometricDay,
    FlowWindow,
    PendingSuggestion,
    SignalSummary,
)
from beats.domain.utils import normalize_tz
from beats.infrastructure.repositories import (
    MongoStore,
)


def _utc_text(instant: datetime) -> str:
    """An instant as these collections store one: text, in UTC, as the daemon
    sends it. A bound with another offset would compare as other text."""
    return normalize_tz(instant).astimezone(UTC).isoformat()


class FlowWindowRepository(Protocol):
    async def create(self, window: FlowWindow) -> FlowWindow: ...
    async def list_by_range(
        self,
        start: datetime,
        end: datetime,
        project_id: str | None = None,
        editor_repo: str | None = None,
        editor_language: str | None = None,
        bundle_id: str | None = None,
        dominant_category: str | None = None,
    ) -> list[FlowWindow]: ...
    async def delete_all(self) -> int: ...


class MongoFlowWindowRepository(MongoStore[FlowWindow], FlowWindowRepository):
    model = FlowWindow

    async def create(self, window: FlowWindow) -> FlowWindow:
        return await self._insert(window)

    async def list_by_range(
        self,
        start: datetime,
        end: datetime,
        project_id: str | None = None,
        editor_repo: str | None = None,
        editor_language: str | None = None,
        bundle_id: str | None = None,
        dominant_category: str | None = None,
    ) -> list[FlowWindow]:
        """Windows that started in [start, end], narrowed by any filter given.

        Filters are AND-composed and all optional. project_id matches windows
        captured while a timer was running on that project; editor_repo and
        editor_language match what the editor heartbeat reported; bundle_id
        matches the dominant frontmost app; dominant_category matches the
        rolled-up category, e.g. "drift" for the daemon shield's distractions.
        """
        extra: dict[str, Any] = {"window_start": {"$gte": _utc_text(start), "$lte": _utc_text(end)}}
        for field, value in (
            ("active_project_id", project_id),
            ("editor_repo", editor_repo),
            ("editor_language", editor_language),
            ("dominant_bundle_id", bundle_id),
            ("dominant_category", dominant_category),
        ):
            if value is not None:
                extra[field] = value
        return await self._find_many(extra, sort=("window_start", 1))

    async def delete_all(self) -> int:
        return await self._delete_all()


class PendingSuggestionRepository(Protocol):
    async def create(self, suggestion: PendingSuggestion) -> PendingSuggestion: ...
    async def list_recent(self, since: datetime, limit: int = 20) -> list[PendingSuggestion]: ...
    async def delete_all(self) -> int: ...


class MongoPendingSuggestionRepository(MongoStore[PendingSuggestion], PendingSuggestionRepository):
    model = PendingSuggestion

    async def create(self, suggestion: PendingSuggestion) -> PendingSuggestion:
        return await self._insert(suggestion)

    async def list_recent(self, since: datetime, limit: int = 20) -> list[PendingSuggestion]:
        return await self._find_many(
            {"suggested_at": {"$gte": _utc_text(since)}},
            sort=("suggested_at", -1),
            limit=limit,
        )

    async def delete_all(self) -> int:
        return await self._delete_all()


class SignalSummaryRepository(Protocol):
    async def upsert(self, summary: SignalSummary) -> SignalSummary: ...
    async def list_by_range(self, start: datetime, end: datetime) -> list[SignalSummary]: ...
    async def delete_all(self) -> int: ...


class MongoSignalSummaryRepository(MongoStore[SignalSummary], SignalSummaryRepository):
    model = SignalSummary

    async def upsert(self, summary: SignalSummary) -> SignalSummary:
        # Filter on the serialized hour, not summary.hour: the two render
        # differently ("...T14:00:00Z" vs "...T14:00:00+00:00") and a mismatch
        # would insert a duplicate rather than update in place.
        data = self._dump(summary)
        return await self._upsert(summary, {"device_id": data["device_id"], "hour": data["hour"]})

    async def list_by_range(self, start: datetime, end: datetime) -> list[SignalSummary]:
        return await self._find_many(
            {"hour": {"$gte": _utc_text(start), "$lte": _utc_text(end)}},
            sort=("hour", 1),
        )

    async def delete_all(self) -> int:
        return await self._delete_all()


class BiometricDayRepository(Protocol):
    async def upsert(self, day: BiometricDay) -> BiometricDay: ...
    async def list_by_range(self, start: date, end: date) -> list[BiometricDay]: ...
    async def replace(self, day: BiometricDay) -> None: ...
    async def list_all(self) -> list[BiometricDay]: ...
    async def delete_day(self, day: date, source: str) -> bool: ...
    async def delete_source(self, source: str) -> int: ...
    async def has_source(self, source: str) -> bool: ...
    async def delete_all(self) -> int: ...


class MongoBiometricDayRepository(MongoStore[BiometricDay], BiometricDayRepository):
    model = BiometricDay

    async def upsert(self, day: BiometricDay) -> BiometricDay:
        data = self._dump(day)
        return await self._upsert(day, {"date": data["date"], "source": data["source"]})

    async def list_by_range(self, start: date, end: date) -> list[BiometricDay]:
        return await self._find_many(
            {"date": {"$gte": start.isoformat(), "$lte": end.isoformat()}},
            sort=("date", 1),
        )

    async def replace(self, day: BiometricDay) -> None:
        """The whole day in place of what is stored: a figure it lacks goes, which
        `upsert` would keep."""
        data = self._dump(day)
        data.pop("_id", None)
        key = self._q({"date": data["date"], "source": data["source"]})
        await self.collection.replace_one(key, data, upsert=True)

    async def list_all(self) -> list[BiometricDay]:
        return await self._find_many(sort=("date", 1))

    async def delete_day(self, day: date, source: str) -> bool:
        return await self._delete_one({"date": day.isoformat(), "source": source})

    async def has_source(self, source: str) -> bool:
        return await self._find_one({"source": source}) is not None

    async def delete_source(self, source: str) -> int:
        return (await self.collection.delete_many(self._q({"source": source}))).deleted_count

    async def delete_all(self) -> int:
        return await self._delete_all()

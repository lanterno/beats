"""`heard_of`: how many people named each place in a week, and nothing else.

A document is a week and a place with a number. No row says who tapped or when, which is
what PRIVACY.md promises, so nothing here can be read back for an account, exported with
one or erased with one. Kept `KEPT`, by the TTL on `expires_at`. The back office reads them
(`operator_usage.heard_of`), and this module, the public API's, imports nothing of it.
"""

from datetime import UTC, date, datetime, timedelta

from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.heard_of import Place

KEPT = timedelta(days=400)


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


async def count(db: AsyncDatabase, place: Place, now: datetime) -> None:
    week = _monday(now.astimezone(UTC).date())
    ends = datetime(week.year, week.month, week.day, tzinfo=UTC) + KEPT
    await db.heard_of.update_one(
        {"_id": f"{week.isoformat()}:{place.value}"},
        {
            "$inc": {"people": 1},
            "$setOnInsert": {"week": week.isoformat(), "place": place.value, "expires_at": ends},
        },
        upsert=True,
    )

"""A number per week and answer, and nothing else: no row says who gave it or when, so
nothing here can be read back for an account, exported with one or erased with one.

`heard_of` counts the places people named, `sheet_presses` the links pressed on the month
sheet. Kept `KEPT`, by the TTL on `expires_at`. The back office reads both
(`operator_usage`), and this module, the public API's, imports nothing of it.
"""

from datetime import UTC, date, datetime, timedelta

from pymongo.asynchronous.collection import AsyncCollection

KEPT = timedelta(days=400)


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


async def add_one(
    counts: AsyncCollection, figure: str, answer: dict[str, str], now: datetime
) -> None:
    """One more of `answer` in the week `now` is in, under `figure`."""
    week = _monday(now.astimezone(UTC).date())
    ends = datetime(week.year, week.month, week.day, tzinfo=UTC) + KEPT
    await counts.update_one(
        {"_id": ":".join([week.isoformat(), *answer.values()])},
        {
            "$inc": {figure: 1},
            "$setOnInsert": {"week": week.isoformat(), **answer, "expires_at": ends},
        },
        upsert=True,
    )

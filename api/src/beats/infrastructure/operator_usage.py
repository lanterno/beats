"""Who uses the platform and how much is logged — the pipelines behind the
back office's People and Hours pages (docs/backoffice.md § The pages).

Carved out of `operator_reads.py` at the size ceiling; `MongoOperatorReads`
delegates here. The same line holds: every figure is the left-hand column —
an address, dates, states and counts per account; hours, sessions and
accounts per UTC day, week or month across everyone — and the wall test in
`test_operator.py` reads both pages with a sentinel planted on the right.

A pipeline per request, as everywhere in the control plane: `users` and
`projects` are small, and the hours read `timeLogs` whole, for each figure, by
no index (200,000 sessions take about two seconds, 2026-12-22).
"""

from collections import Counter
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta

from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.ways_in import WayKind
from beats.operator.reads import (
    HOURS_MAX_PERIODS,
    AccountRow,
    AccountsReport,
    DayFigure,
    HeardOf,
    HoursBucket,
    HoursReport,
    HoursUnit,
    OnlyDoor,
    SheetPresses,
)

# How `$dateTrunc` names a bucket: the first day of it. A week starts on
# Monday, as the app's weeks do.
_BUCKET = {
    "day": {"unit": "day"},
    "week": {"unit": "week", "startOfWeek": "monday"},
    "month": {"unit": "month"},
}


def _as_datetime(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def _as_date(value: object) -> date | None:
    dt = _as_datetime(value)
    return dt.date() if dt is not None else None


def bucket_start(day: date, unit: HoursUnit) -> date:
    """The first day of the bucket `day` is in: the day itself, its Monday,
    or the first of its month."""
    if unit == "week":
        return day - timedelta(days=day.weekday())
    if unit == "month":
        return day.replace(day=1)
    return day


def periods_back(day: date, unit: HoursUnit, periods: int) -> date:
    """The first day of the bucket `periods - 1` buckets before the one
    `day` is in, so a read of `periods` buckets ends on today's."""
    start = bucket_start(day, unit)
    if unit == "day":
        return start - timedelta(days=periods - 1)
    if unit == "week":
        return start - timedelta(weeks=periods - 1)
    months = start.year * 12 + start.month - 1 - (periods - 1)
    return date(months // 12, months % 12 + 1, 1)


async def _counts_by_user(db: AsyncDatabase, collection: str) -> dict[str, int]:
    pipeline = [
        {"$match": {"user_id": {"$type": "string"}}},
        {"$group": {"_id": "$user_id", "n": {"$sum": 1}}},
    ]
    cursor = await db[collection].aggregate(pipeline)
    return {d["_id"]: int(d["n"]) async for d in cursor}


def _doors(user: dict, has_passkey: bool) -> set[tuple[WayKind, str | None]]:
    """What opens this account. A way in whose seven days are over counts until the app
    next reads the account."""
    doors: set[tuple[WayKind, str | None]] = {
        ("provider", one["provider"]) for one in user.get("identities") or []
    }
    if has_passkey:
        doors.add(("passkey", None))
    if any(one.get("signs_in_since") for one in user.get("emails") or []):
        doors.add(("address", None))
    return doors


def finished(user: dict, *, opens: bool, holds: bool) -> bool:
    """Whether somebody finished signing up: a way in, any sign that somebody
    was once signed in, or anything in it. A start used to leave a row before
    its passkey was made, and those are still there. The rule is the app's own
    (`was_abandoned`, api/routers/auth.py), which looks at no project or
    session because it asks about one address and not to count people."""
    used = user.get("last_seen_on") or user.get("sso_provisioned") or user.get("suspended_at")
    return bool(opens or user.get("emails") or used or holds)


async def has_finished(db: AsyncDatabase, user: dict) -> bool:
    """`finished`, of one account."""
    if finished(user, opens=bool(user.get("identities")), holds=False):
        return True
    theirs = {"user_id": str(user["_id"])}
    for collection in (db.credentials, db.projects, db.timeLogs):
        if await collection.find_one(theirs, projection=["_id"]) is not None:
            return True
    return False


async def _everyone(
    db: AsyncDatabase,
) -> tuple[list[AccountRow], Counter[tuple[WayKind, str | None]]]:
    """A row for each document in `users`, and how many open through one door
    alone, by which.

    `created_at` is an ISO string on rows the repository wrote and a BSON
    date on older ones, so whoever sorts or counts by it does so on these
    rather than in a pipeline that would choke on the mixture. `users` is
    small at this platform's scale."""
    projects = await _counts_by_user(db, "projects")
    sessions = await _counts_by_user(db, "timeLogs")
    with_passkey = set(await db.credentials.distinct("user_id"))
    only: Counter[tuple[WayKind, str | None]] = Counter()
    rows: list[AccountRow] = []
    shown = ["email", "created_at", "last_seen_on", "suspended_at", "sso_provisioned"]
    addresses = ["emails.proved_at", "emails.signs_in_since"]
    cursor = db.users.find({}, projection=[*shown, "identities.provider", *addresses])
    async for doc in cursor:
        uid = str(doc["_id"])
        doors = _doors(doc, uid in with_passkey)
        if len(doors) == 1:
            only.update(doors)
        rows.append(
            AccountRow(
                id=uid,
                email=doc.get("email", ""),
                created_at=_as_datetime(doc.get("created_at")),
                last_seen_on=_as_date(doc.get("last_seen_on")),
                suspended=doc.get("suspended_at") is not None,
                projects=projects.get(uid, 0),
                sessions=sessions.get(uid, 0),
                finished=finished(doc, opens=bool(doors), holds=uid in projects or uid in sessions),
            )
        )
    return rows, only


async def signups_per_day(db: AsyncDatabase, since: datetime) -> list[DayFigure]:
    """How many made an account on each UTC day, the days nobody did left out."""
    rows, _ = await _everyone(db)
    days = Counter(
        r.created_at.date().isoformat()
        for r in rows
        if r.finished and r.created_at and r.created_at >= since
    )
    return [DayFigure(day=day, value=float(n)) for day, n in sorted(days.items())]


async def accounts(db: AsyncDatabase, limit: int) -> AccountsReport:
    """Every account, newest first, with its project and session counts, and
    the sign-ups nobody finished among them, marked and in no count."""
    now = datetime.now(UTC)
    today = now.date()
    rows, only = await _everyone(db)
    rows.sort(key=lambda r: r.created_at or datetime.min.replace(tzinfo=UTC), reverse=True)
    people = [r for r in rows if r.finished]
    month_ago = now - timedelta(days=30)
    return AccountsReport(
        total=len(people),
        unfinished=len(rows) - len(people),
        created_last_30d=sum(1 for r in people if r.created_at and r.created_at >= month_ago),
        seen_last_7d=sum(
            1 for r in people if r.last_seen_on and r.last_seen_on >= today - timedelta(days=7)
        ),
        seen_last_30d=sum(
            1 for r in people if r.last_seen_on and r.last_seen_on >= today - timedelta(days=30)
        ),
        suspended=sum(1 for r in people if r.suspended),
        only_door=[
            OnlyDoor(kind=kind, provider=provider, accounts=n)
            for (kind, provider), n in only.most_common()
        ],
        rows=rows[:limit],
    )


# Finished sessions with BSON dates on both ends: a running timer is not yet
# hours, and a row stored otherwise would stop `$dateTrunc`.
_FINISHED = {"start": {"$type": "date"}, "end": {"$type": "date"}}
_HOURS = {"$divide": [{"$subtract": ["$end", "$start"]}, 3_600_000]}


def _people(ids: Iterable[str]) -> int:
    """How many of them are accounts. What an erased member logged for an
    organisation stays on its record under an id that is no account's, one for
    each organisation (infrastructure/erasure.py): hours, and nobody's."""
    return sum(1 for uid in ids if not str(uid).startswith("erased:"))


def _midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=UTC)


async def _totals(db: AsyncDatabase, match: dict) -> tuple[float, int, int]:
    pipeline = [
        {"$match": {**_FINISHED, **match}},
        {
            "$group": {
                "_id": None,
                "hours": {"$sum": _HOURS},
                "sessions": {"$sum": 1},
                "accounts": {"$addToSet": "$user_id"},
            }
        },
    ]
    cursor = await db.timeLogs.aggregate(pipeline)
    async for d in cursor:
        return round(float(d["hours"]), 2), int(d["sessions"]), _people(d["accounts"])
    return 0.0, 0, 0


async def hours(db: AsyncDatabase, unit: HoursUnit, periods: int) -> HoursReport:
    """Hours logged all told and in `periods` buckets of `unit` ending on
    today's, UTC, by the day each session started on."""
    periods = max(1, min(periods, HOURS_MAX_PERIODS[unit]))
    today = datetime.now(UTC).date()
    since = periods_back(today, unit, periods)

    def from_day(day: date) -> dict:
        # Up to today's end: a session can be dated ahead.
        return {"start": {"$gte": _midnight(day), "$lt": _midnight(today + timedelta(days=1))}}

    total_hours, total_sessions, accounts_ever = await _totals(db, {})
    this_month_hours, _, _ = await _totals(db, from_day(bucket_start(today, "month")))
    # The 30 whole days a chart of 30 days draws, so that the two agree.
    recent_hours, _, accounts_recent = await _totals(db, from_day(periods_back(today, "day", 30)))

    pipeline = [
        {"$match": {**_FINISHED, **from_day(since)}},
        {
            "$group": {
                "_id": {"$dateTrunc": {"date": "$start", **_BUCKET[unit]}},
                "hours": {"$sum": _HOURS},
                "sessions": {"$sum": 1},
                "accounts": {"$addToSet": "$user_id"},
            }
        },
        {"$sort": {"_id": 1}},
    ]
    cursor = await db.timeLogs.aggregate(pipeline)
    buckets = [
        HoursBucket(
            period=d["_id"].date().isoformat(),
            # The page adds these up and rounds what it shows itself.
            hours=round(float(d["hours"]), 6),
            sessions=int(d["sessions"]),
            accounts=_people(d["accounts"]),
        )
        async for d in cursor
    ]
    return HoursReport(
        unit=unit,
        periods=periods,
        since=since.isoformat(),
        total_hours=total_hours,
        total_sessions=total_sessions,
        accounts_ever=accounts_ever,
        accounts_last_30d=accounts_recent,
        hours_last_30d=recent_hours,
        this_month_hours=this_month_hours,
        buckets=buckets,
    )


async def heard_of(db: AsyncDatabase) -> list[HeardOf]:
    """Newest week first, and in a week the place most people named."""
    cursor = db.heard_of.find({}).sort([("week", -1), ("people", -1), ("place", 1)])
    return [
        HeardOf(week=doc["week"], place=doc["place"], people=int(doc["people"]))
        async for doc in cursor
    ]


async def sheet_presses(db: AsyncDatabase) -> list[SheetPresses]:
    """Newest week first, and in a week the link pressed most."""
    cursor = db.sheet_presses.find({}).sort(
        [("week", -1), ("presses", -1), ("link", 1), ("language", 1)]
    )
    return [
        SheetPresses(
            week=doc["week"],
            link=doc["link"],
            language=doc["language"],
            presses=int(doc["presses"]),
        )
        async for doc in cursor
    ]

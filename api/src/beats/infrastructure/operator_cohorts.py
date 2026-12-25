"""Who came and who stayed — the figures of the back office's Results page
(docs/backoffice.md § The pages).

A person here is an account somebody finished signing up for that is not the
owner's own and never was in an organisation: whoever joined one was asked to,
and their entries are their employer's record. What counts is a finished session
they logged themselves, begun after the account was made, since the browser
extension brings in weeks of older time. `last_seen_on` is no use: a paired
daemon keeps it fresh with nobody there.

Days are UTC's, as everywhere in the control plane, and a session's is the one
it started on. Worked out for each request, from `timeLogs` whole, as the hours
are (operator_usage.py); nothing is kept.
"""

from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping, Set
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import get_args

from pymongo.asynchronous.database import AsyncDatabase

from beats.domain.models import DeviceApp
from beats.infrastructure.operator_usage import FINISHED, everyone
from beats.operator.reads import (
    GROUP_FLOOR,
    AppPaired,
    GrowthReport,
    Regulars,
    SignupGroup,
    Window,
)

_GROUPS_SHOWN = 26
_RECENT_DAYS = 28


@dataclass(frozen=True)
class Person:
    """The day they signed up, and the days they logged time on."""

    came: date
    days: frozenset[date]

    def between(self, first: int, last: int) -> int:
        """On how many days, from so many after they came through so many."""
        return sum(1 for day in self.days if first <= (day - self.came).days <= last)


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def is_regular(person: Person, today: date) -> bool:
    """Logged time in three different weeks, the last within 14 days."""
    if len({monday(day) for day in person.days}) < 3:
        return False
    return max(person.days) > today - timedelta(days=14)


def regulars(people: Collection[Person], today: date, *, floor: int = 0) -> Regulars:
    enough = len(people) >= floor
    return Regulars(
        people=len(people),
        regulars=sum(1 for one in people if is_regular(one, today)) if enough else None,
    )


def _group(since: date, until: date, people: list[Person], today: date) -> SignupGroup:
    def window(first: int, last: int, days: int) -> Window:
        closes = until + timedelta(days=last + 1)
        came = sum(1 for one in people if one.between(first, last) >= days)
        return Window(people=came if today >= closes else None, closes=closes.isoformat())

    return SignupGroup(
        since=since.isoformat(),
        until=until.isoformat(),
        people=len(people),
        logged=sum(1 for one in people if one.days),
        second_day=window(0, 6, 2),
        second_week=window(7, 13, 1),
        fifth_week=window(28, 34, 1),
    )


def signup_groups(
    people: Iterable[Person], today: date
) -> tuple[list[SignupGroup], int, date | None]:
    """The weeks people signed up in, oldest first, each joined to the next
    until it holds five; then how many came after the last group, and the Monday
    they are counted from. Joined forwards from the oldest, so that a new
    sign-up changes no group that is already there."""
    by_week: dict[date, list[Person]] = defaultdict(list)
    for one in people:
        by_week[monday(one.came)].append(one)
    groups: list[SignupGroup] = []
    held: list[Person] = []
    since: date | None = None
    for week in sorted(by_week):
        since = since or week
        held += by_week[week]
        if len(held) >= GROUP_FLOOR:
            groups.append(_group(since, week + timedelta(days=6), held, today))
            held, since = [], None
    return groups, len(held), since


async def _days_logged(
    db: AsyncDatabase, made: Mapping[str, datetime], today: date
) -> dict[str, set[date]]:
    """The days each of them logged time on, since they had an account."""
    tomorrow = datetime(today.year, today.month, today.day, tzinfo=UTC) + timedelta(days=1)
    day = {"$dateTrunc": {"date": "$start", "unit": "day"}}
    pipeline = [
        {"$match": {**FINISHED, "entered_by": None, "start": {"$type": "date", "$lt": tomorrow}}},
        {
            "$group": {
                "_id": {"user": "$user_id", "day": day},
                # The day somebody signed up on holds what they brought along,
                # and perhaps a session begun since.
                "last": {"$max": "$start"},
            }
        },
    ]
    days: dict[str, set[date]] = defaultdict(set)
    cursor = await db.timeLogs.aggregate(pipeline)
    async for doc in cursor:
        user = doc["_id"].get("user")
        since = made.get(user)
        if since is not None and doc["last"].replace(tzinfo=UTC) >= since:
            days[user].add(doc["_id"]["day"].date())
    return days


async def _kinds(db: AsyncDatabase, users: Collection[str]) -> dict[str, int]:
    """How many of them have a project of each kind that is not archived."""
    counts: Counter[str] = Counter()
    for kind in ("day_job", "freelance"):
        having = await db.projects.distinct(
            "user_id", {"user_id": {"$in": list(users)}, "kind": kind, "archived": {"$ne": True}}
        )
        counts[kind] = len(having)
    return counts


async def _apps(db: AsyncDatabase, users: Set[str]) -> list[AppPaired]:
    """How many of them ever paired each app, the most first."""
    paired = []
    for app in get_args(DeviceApp):
        having = users & set(await db.device_registrations.distinct("user_id", {"app": app}))
        if len(having) >= GROUP_FLOOR:
            paired.append(AppPaired(app=app, accounts=len(having)))
    return sorted(paired, key=lambda one: -one.accounts)


def _shown(count: int) -> int | None:
    return count if count >= GROUP_FLOOR else None


async def growth(db: AsyncDatabase, own: Collection[str], since: date | None) -> GrowthReport:
    today = datetime.now(UTC).date()
    rows, _ = await everyone(db)
    members = set(await db.org_members.distinct("user_id"))
    finished = {row.id: row.created_at for row in rows if row.finished}
    mine = finished.keys() & set(own)
    asked = (finished.keys() & members) - mine
    made = {uid: at for uid, at in finished.items() if at and uid not in mine and uid not in asked}
    logged = await _days_logged(db, made, today)
    people = {uid: Person(at.date(), frozenset(logged.get(uid, ()))) for uid, at in made.items()}

    groups, waiting, waiting_since = signup_groups(people.values(), today)
    recent = today - timedelta(days=_RECENT_DAYS)
    active = {uid for uid, one in people.items() if any(day > recent for day in one.days)}
    kinds = await _kinds(db, active)
    lately = [one for one in people.values() if since and one.came >= since]
    return GrowthReport(
        own_left_out=len(mine),
        members_left_out=len(asked),
        everybody=regulars(people.values(), today),
        since=since.isoformat() if since else None,
        since_then=regulars(lately, today, floor=GROUP_FLOOR) if since else None,
        groups=groups[-_GROUPS_SHOWN:][::-1],
        waiting=waiting,
        waiting_since=waiting_since.isoformat() if waiting_since else None,
        day_jobs=_shown(kinds["day_job"]),
        freelancers=_shown(kinds["freelance"]),
        apps=await _apps(db, made.keys()),
    )

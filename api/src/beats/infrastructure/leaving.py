"""Marking a way into an account as leaving, before it is removed.

A passkey or a linked identity may go only if something else still signs in, and
two can be removed at the same moment, in two collections and on two instances.
So each removal first marks what it is after, then counts what is not marked,
and only then deletes: of any two, the later to mark sees the earlier's. It is
never deleted first and put back, because what is free for an instant can be
taken, or lost with the process.

A marked one signs in as before. A mark names its removal, since two may be after
the same one, and the one that gives up must not clear the other's. It lapses,
for a removal that died halfway. A removal therefore deletes only while its own
mark is well within that time.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

MARK_LASTS = timedelta(seconds=60)
DELETE_WITHIN = timedelta(seconds=30)


def new_mark(removal: str) -> dict[str, Any]:
    """What is added to the `leaving` list of the one being removed."""
    return {"mark": removal, "at": datetime.now(UTC)}


def is_held(item: dict[str, Any]) -> bool:
    """Whether a removal is after this one now."""
    lapsed = datetime.now(UTC) - MARK_LASTS
    return any(mark["at"].replace(tzinfo=UTC) > lapsed for mark in item.get("leaving", []))


def may_still_act(marks: str, removal: str) -> dict[str, Any]:
    """An aggregation expression: whether this removal may still act on the
    `leaving` list at the path `marks`. By the server's clock as the write is
    made, since one that was held up on its way must not go by when it was
    sent."""
    held = {
        "$and": [
            {"$eq": ["$$held.mark", removal]},
            {"$gt": ["$$held.at", {"$subtract": ["$$NOW", _milliseconds(DELETE_WITHIN)]}]},
        ]
    }
    return any_of(marks, "held", held)


def any_of(items: str, name: str, holds: dict[str, Any]) -> dict[str, Any]:
    """An aggregation expression: whether `holds` is true of any of `items`,
    each of them `$$name` in it."""
    each = {"input": {"$ifNull": [items, []]}, "as": name, "in": holds}
    return {"$anyElementTrue": [{"$map": each}]}


def _milliseconds(span: timedelta) -> int:
    return span // timedelta(milliseconds=1)

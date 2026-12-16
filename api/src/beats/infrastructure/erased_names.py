"""Where an organisation still names somebody whose account is gone: the invitations to
their addresses, which go, and the audit log, whose lines stay and stop naming them
(docs/organisations.md, decision 3). For erasure, and for the startup pass over the
accounts erased before it did this. Apart from `erasure.py` because that imports the
operator's reads, which the public server never does.
"""

from collections.abc import Iterable
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase


async def forget_invited(
    db: AsyncDatabase,
    addresses: Iterable[str],
    *,
    organisation_id: str | None = None,
    before: str | None = None,
) -> tuple[int, int]:
    """Delete the invitations to these that nobody took, and take the address out of the
    log's line on each invitation to them, taken or not. How many of either."""
    named = {"$in": sorted(addresses)}
    scope: dict[str, Any] = {"organisation_id": organisation_id} if organisation_id else {}
    until = {"$lt": before} if before else {"$exists": True}
    lines = await db.org_audit.update_many(
        {**scope, "event": "member.invited", "at": until, "details.email": named},
        {"$unset": {"details.email": ""}},
    )
    invitations = await db.org_invites.delete_many(
        {**scope, "email": named, "accepted_at": None, "created_at": until}
    )
    return invitations.deleted_count, lines.modified_count


async def unname_in_audit(db: AsyncDatabase, user_id: str) -> int:
    """What no tombstone fits becomes the literal `erased`: the lines on their asking to
    join an organisation that never let them in, so has no membership of theirs."""
    changed = 0
    for key in ("actor_user_id", "subject_user_id"):
        result = await db.org_audit.update_many({key: user_id}, {"$set": {key: "erased"}})
        changed += result.modified_count
    return changed

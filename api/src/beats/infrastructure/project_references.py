"""Where a person names a project outside their own rows on it: the budgets
of a weekly plan, the project a flow window was recorded against, the list an
assistant token is limited to, and what an assistant changed and wrote.

Carved out of `organisations.py`, whose merge and hand-back move these when a
project's document gives way to another: left behind, each names a project
that is about to be deleted.
"""

from collections.abc import Collection
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase


async def repoint_plans_and_windows(
    db: AsyncDatabase, source_id: str, target_id: str, *, user_id: str | None = None
) -> dict[str, int]:
    """Everybody's, or one member's when `user_id` is given; how many moved."""
    whose: dict[str, Any] = {} if user_id is None else {"user_id": user_id}
    plans = await db.weekly_plans.update_many(
        {**whose, "budgets.project_id": source_id},
        {"$set": {"budgets.$[b].project_id": target_id}},
        array_filters=[{"b.project_id": source_id}],
    )
    windows = await db.flow_windows.update_many(
        {**whose, "active_project_id": source_id}, {"$set": {"active_project_id": target_id}}
    )
    return {"plan_budgets": plans.modified_count, "flow_windows": windows.modified_count}


async def repoint_assistant_tokens(
    db: AsyncDatabase, source_id: str, target_id: str, *, user_ids: Collection[str]
) -> None:
    """These people's assistant tokens limited to the source project read the
    target from now on (docs/mcp.md). Theirs are the tokens that still read
    the source: moved for anyone else, one that had stopped reading it would
    start on the target. Counted nowhere: a merge's audit entry is the
    organisation's to read, and whether a member uses an assistant is not.

    Added before removed, so a token is never left with neither; and a token
    that had both keeps the target once."""
    theirs = {"user_id": {"$in": list(user_ids)}, "project_ids": source_id}
    await db.mcp_tokens.update_many(theirs, {"$addToSet": {"project_ids": target_id}})
    await db.mcp_tokens.update_many(theirs, {"$pull": {"project_ids": source_id}})


async def repoint_assistant_records(
    db: AsyncDatabase, source_id: str, target_id: str, *, user_id: str | None = None
) -> None:
    """What assistants changed on the source reads as changed on the target,
    where the sessions now are, and the notes they left there are on it:
    everybody's, or one member's. Counted nowhere, as the tokens are not."""
    whose: dict[str, Any] = {} if user_id is None else {"user_id": user_id}
    for field in ("project_id", "from_project_id"):
        await db.assistant_changes.update_many(
            {**whose, field: source_id}, {"$set": {field: target_id}}
        )
    await db.assistant_notes.update_many(
        {**whose, "project_id": source_id}, {"$set": {"project_id": target_id}}
    )

"""The authenticator app of an account, and the sign-ins that wait for its code
(`beats/auth/second_factor.py`).

What each step decides by is one write, so that of two requests at once only one uses
a code, or ends a ticket.
"""

from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from beats.domain.second_factor import AuthenticatorApp, WaitingSignIn
from beats.domain.ways_in import Going
from beats.infrastructure.ways_in import read_going, stored_going


class MongoSecondFactors:
    def __init__(self, db: AsyncDatabase) -> None:
        self._apps = db.second_factors
        self._tickets = db.second_factor_tickets
        self._users = db.users

    async def read(self, user_id: str) -> AuthenticatorApp | None:
        doc = await self._apps.find_one({"user_id": user_id})
        return _app(doc) if doc else None

    async def add(
        self, user_id: str, secret: str, step: int, recovery: list[str], at: datetime
    ) -> bool:
        """False where the account has one."""
        doc = {
            "user_id": user_id,
            # As text, which keeps the microseconds a BSON date drops.
            "added_at": at.isoformat(),
            "secret": secret,
            "last_step": step,
            "recovery": recovery,
        }
        try:
            await self._apps.insert_one(doc)
        except DuplicateKeyError:
            return False
        return True

    # On the account and in no model, so that nothing writes it back from an earlier read.
    async def allow_none_until(self, user_id: str, until: datetime) -> None:
        await self._users.update_one(
            {"_id": ObjectId(user_id)}, {"$set": {"no_second_factor_until": until.isoformat()}}
        )

    async def none_until(self, user_id: str) -> datetime:
        """Until when none may be turned on: long past, where nothing says."""
        found = {"_id": ObjectId(user_id)}
        doc = await self._users.find_one(found, {"no_second_factor_until": 1}) or {}
        until = doc.get("no_second_factor_until")
        return datetime.fromisoformat(until) if until else datetime.min.replace(tzinfo=UTC)

    async def use_step(self, app: AuthenticatorApp, step: int) -> bool:
        """Whether this was the first to use that step's code or a later one's. Its
        removal is called off in the same write: whoever has the app wants it."""
        result = await self._apps.update_one(
            {**_the(app), "last_step": {"$lt": step}},
            {"$set": {"last_step": step}, "$unset": {"going": ""}},
        )
        return result.modified_count > 0

    async def use_recovery(self, app: AuthenticatorApp, hashed: str) -> bool:
        """Whether this was the one that used it."""
        result = await self._apps.update_one(
            {**_the(app), "recovery": hashed}, {"$pull": {"recovery": hashed}}
        )
        return result.modified_count > 0

    async def replace_recovery(self, app: AuthenticatorApp, recovery: list[str]) -> bool:
        result = await self._apps.update_one(_the(app), {"$set": {"recovery": recovery}})
        return result.matched_count > 0

    async def set_going(self, app: AuthenticatorApp, going: Going | None) -> bool:
        """Only over the removal `app` was read with, where it had one, and only if no
        code was used since: that calls it off, or is to keep it from being asked for."""
        change = {"$set": {"going": stored_going(going)}} if going else {"$unset": {"going": ""}}
        result = await self._apps.update_one(
            {**_the(app), **_waiting(app.going), "last_step": app.last_step}, change
        )
        return result.matched_count > 0

    async def remove(self, app: AuthenticatorApp, due: Going | None = None) -> bool:
        """Whether this was the call that removed it; with `due`, only while that
        removal still waits."""
        return (await self._apps.delete_one({**_the(app), **_waiting(due)})).deleted_count > 0

    async def add_ticket(self, waiting: WaitingSignIn, expires_at: datetime) -> None:
        # Native datetimes but for `came_by`, which is compared to the microsecond:
        # the TTL index acts on dates only.
        await self._tickets.insert_one(
            {
                "_id": waiting.ticket_hash,
                "user_id": waiting.user_id,
                "came_by": waiting.came_by.isoformat(),
                "made_at": waiting.made_at,
                "tries_left": waiting.tries_left,
                "expires_at": expires_at,
            }
        )

    async def spend_try(self, ticket_hash: str, now: datetime) -> WaitingSignIn | None:
        """The sign-in with a try taken off it. None where there is none, or no try."""
        doc = await self._tickets.find_one_and_update(
            {"_id": ticket_hash, "tries_left": {"$gt": 0}, "expires_at": {"$gt": now}},
            {"$inc": {"tries_left": -1}},
            return_document=ReturnDocument.AFTER,
        )
        if doc is None:
            return None
        return WaitingSignIn(
            ticket_hash=doc["_id"],
            user_id=doc["user_id"],
            came_by=datetime.fromisoformat(doc["came_by"]),
            made_at=doc["made_at"].replace(tzinfo=UTC),
            tries_left=doc["tries_left"],
        )

    async def remove_ticket(self, waiting: WaitingSignIn) -> bool:
        """Whether this was the call that removed it."""
        return (await self._tickets.delete_one({"_id": waiting.ticket_hash})).deleted_count > 0


def _the(app: AuthenticatorApp) -> dict[str, Any]:
    return {"_id": ObjectId(app.id)}


def _waiting(going: Going | None) -> dict[str, Any]:
    return {"going.at": going.at.isoformat()} if going else {}


def _app(doc: dict[str, Any]) -> AuthenticatorApp:
    return AuthenticatorApp(
        id=str(doc["_id"]),
        user_id=doc["user_id"],
        added_at=datetime.fromisoformat(doc["added_at"]),
        secret=doc["secret"],
        last_step=doc["last_step"],
        recovery=tuple(doc["recovery"]),
        going=read_going(doc),
        new_until=datetime.fromisoformat(doc["new_until"]) if doc.get("new_until") else None,
    )
